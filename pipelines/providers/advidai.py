"""Adapter for the existing AdVidAI instance.

This is the "reuse what you already built" path: the kit does not reimplement
image generation, it calls the capability endpoint that AdVidAI already exposes
(`/api/actions/ai.image.generate_and_wait`).

Known limitation, intentionally documented rather than hidden: `imageInput`
must be publicly reachable URLs, so product source images have to live in the
object store (R2/S3) before this mode can use them as references.
"""

from __future__ import annotations

import json
import mimetypes
import urllib.error
import urllib.request
from pathlib import Path

from pipelines.config import KitError
from pipelines.providers.base import ASPECTS, GeneratedImage

CAPABILITY_ID = "ai.image.generate_and_wait"


class AdvidaiImageProvider:
    name = "advidai"
    model = "advidai-default"

    def __init__(self, host: str, api_key: str, timeout: int = 240) -> None:
        self.host = host.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def generate(
        self,
        *,
        prompt: str,
        product_images: list[str],
        aspect: str,
        out_dir: Path,
        label: str,
    ) -> GeneratedImage:
        ratio = ASPECTS.get(aspect, ASPECTS["portrait"])[0]
        payload = {
            "prompt": prompt,
            "scene": "image-to-image" if product_images else "text-to-image",
            "aspectRatio": ratio,
            "resolution": "2k",
        }
        if product_images:
            payload["imageInput"] = product_images

        request = urllib.request.Request(
            f"{self.host}/api/actions/{CAPABILITY_ID}",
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
            raise KitError(f"AdVidAI image request failed ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise KitError(f"Cannot reach AdVidAI at {self.host}: {exc.reason}") from exc

        if not body.get("ok"):
            error = body.get("error") or {}
            raise KitError(f"AdVidAI returned an error: {error.get('message') or body}")

        data = body.get("data") or {}
        image_url = data.get("url") or data.get("imageUrl")
        if not image_url:
            raise KitError(f"AdVidAI response has no image URL: {data}")

        out_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(image_url.split("?")[0]).suffix or ".png"
        target = out_dir / f"{label}{suffix}"
        self._download(image_url, target)

        return GeneratedImage(
            path=target,
            provider=self.name,
            model=str(data.get("model") or self.model),
            prompt=prompt,
            meta={"aspect": aspect, "sourceUrl": image_url},
        )

    def _download(self, url: str, target: Path) -> None:
        request = urllib.request.Request(url, headers={"User-Agent": "content-auto-kit/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                target.write_bytes(response.read())
        except urllib.error.URLError as exc:
            raise KitError(f"Generated image could not be downloaded: {exc}") from exc


def guess_mime(path: Path) -> str:
    return mimetypes.guess_type(str(path))[0] or "application/octet-stream"
