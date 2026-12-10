"""OpenAI-compatible chat adapter for copywriting.

Any vendor exposing `/chat/completions` works (DeepSeek, OpenAI, OpenRouter,
a self-hosted vLLM on RunPod). The kit only needs JSON back, so the prompt
enforces a strict object and parsing fails loudly instead of silently shipping
half-empty copy.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from pipelines.config import KitError
from pipelines.providers.base import CopyResult

SYSTEM_PROMPT = (
    "You are a senior social media copywriter for a premium manufacturer selling to "
    "US/EU customers. You write copy that a human can publish without rewriting.\n"
    "Rules:\n"
    "- Only use facts given in the product facts. Never invent materials, sizes, prices or claims.\n"
    "- No superlatives that cannot be proven ('best', 'world-class', 'guaranteed').\n"
    "- Respect the platform spec (length, hashtag count, tone).\n"
    "- Reply with a single JSON object and nothing else."
)


class LlmCopyProvider:
    name = "llm"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(
        self,
        *,
        platform: str,
        product_facts: str,
        brand_rules: str,
        style_rules: str,
        platform_spec: str,
        out_dir: Path,
        label: str,
    ) -> CopyResult:
        user_prompt = (
            f"Platform: {platform}\n\n"
            f"## Product facts\n{product_facts}\n\n"
            f"## Brand rules\n{brand_rules}\n\n"
            f"## Style rules\n{style_rules}\n\n"
            f"## Platform spec\n{platform_spec}\n\n"
            'Return JSON: {"title": string, "body": string, "hashtags": string}\n'
            "hashtags must be space-separated tags starting with #."
        )

        payload = {
            "model": self.model,
            "temperature": 0.7,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:400]
            raise KitError(f"LLM request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise KitError(f"Cannot reach LLM at {self.base_url}: {exc.reason}") from exc

        content = self._extract_content(body)
        parsed = self._parse_json(content, platform)

        return CopyResult(
            title=str(parsed.get("title", "")).strip(),
            body=str(parsed.get("body", "")).strip(),
            hashtags=str(parsed.get("hashtags", "")).strip(),
            provider=self.name,
            model=self.model,
            prompt=user_prompt,
        )

    @staticmethod
    def _extract_content(body: dict[str, Any]) -> str:
        try:
            return body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise KitError(f"Unexpected LLM response shape: {str(body)[:300]}") from exc

    @staticmethod
    def _parse_json(content: str, platform: str) -> dict:
        text = content.strip()
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{") :] if "{" in text else text
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            raise KitError(f"LLM did not return JSON for {platform}: {content[:200]}")
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise KitError(f"Invalid JSON from LLM for {platform}: {exc}") from exc
        if not isinstance(parsed, dict) or not parsed.get("body"):
            raise KitError(f"LLM JSON for {platform} missing 'body'")
        return parsed
