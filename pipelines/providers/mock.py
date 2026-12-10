"""Mock providers.

Purpose: let the whole pipeline run, be reviewed and be demoed with zero API
keys and zero spend. Output is deliberately watermarked so nobody mistakes a
mock artifact for a real deliverable.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pipelines.providers.base import ASPECTS, CopyResult, GeneratedImage

MOCK_MODEL = "mock-1"


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return cleaned or "item"


class MockImageProvider:
    name = "mock"
    model = MOCK_MODEL

    def generate(
        self,
        *,
        prompt: str,
        product_images: list[str],
        aspect: str,
        out_dir: Path,
        label: str,
    ) -> GeneratedImage:
        ratio, width, height = ASPECTS.get(aspect, ASPECTS["portrait"])
        out_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]
        target = out_dir / f"{_slug(label)}-{digest}.svg"

        body_lines = [
            f"MOCK / {label}",
            f"{ratio}  {width}x{height}",
            f"refs: {len(product_images)}",
            "Replace with a real provider to get pixels.",
        ]
        wrapped = "".join(
            f'<text x="50%" y="{height / 2 + i * 44}" text-anchor="middle" '
            f'font-family="monospace" font-size="28" fill="#334">{line}</text>'
            for i, line in enumerate(body_lines)
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
            f'<rect width="{width}" height="{height}" fill="#eef1f5"/>'
            f'<rect x="24" y="24" width="{width - 48}" height="{height - 48}" '
            f'fill="none" stroke="#c3ccd8" stroke-width="4" stroke-dasharray="16 12"/>'
            f"{wrapped}"
            f'<text x="50%" y="{height - 60}" text-anchor="middle" font-family="monospace" '
            f'font-size="20" fill="#8a94a6">{prompt[:96]}</text>'
            f"</svg>"
        )
        target.write_text(svg, encoding="utf-8")
        return GeneratedImage(
            path=target,
            provider=self.name,
            model=self.model,
            prompt=prompt,
            meta={"aspect": aspect, "width": width, "height": height},
        )


PLATFORM_TITLES = {
    "facebook": "{name} — personalized just for you",
    "instagram": "{name}, engraved and packed by hand",
    "tiktok": "POV: your award arrives engraved",
}

PLATFORM_BODIES = {
    "facebook": (
        "[MOCK] {name} is made from {material}. {description}\n\n"
        "Every piece is engraved to order, so the gift carries the detail that mass-produced "
        "awards cannot. Message us with your text and occasion and we will confirm a proof "
        "before production."
    ),
    "instagram": (
        "[MOCK] {name}\n{material} · hand-engraved to order\n\n"
        "A quiet keepsake for the moment that mattered. Save this for when you need a gift "
        "that does not look like everyone else's."
    ),
    "tiktok": (
        "[MOCK] The engraving is the whole point.\n{name} in {material} — "
        "send us the text, we cut it, then we pack it."
    ),
}

PLATFORM_HASHTAGS = {
    "facebook": "#PersonalizedGifts #CorporateAwards #EngravedCrystal",
    "instagram": "#CrystalGift #Engraved #GiftIdeas #PersonalizedGift #Keepsake",
    "tiktok": "#giftideas #engraved #smallbusiness #packingorders #fyp",
}


class MockCopyProvider:
    name = "mock"
    model = MOCK_MODEL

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
        facts = _parse_facts(product_facts)
        name = facts.get("Product name", "this piece")
        material = facts.get("Material") or "solid crystal"
        description = facts.get("Description") or "A personalized keepsake, made to order."

        template_vars = {"name": name, "material": material, "description": description}
        title = PLATFORM_TITLES.get(platform, "{name}").format(**template_vars)
        body = PLATFORM_BODIES.get(platform, "{name}").format(**template_vars)
        hashtags = PLATFORM_HASHTAGS.get(platform, "")

        prompt = (
            f"[mock copy] platform={platform}\n"
            f"--- product facts ---\n{product_facts}\n"
            f"--- brand rules ---\n{brand_rules}\n"
            f"--- style rules ---\n{style_rules}\n"
            f"--- platform spec ---\n{platform_spec}\n"
        )
        return CopyResult(
            title=title,
            body=body,
            hashtags=hashtags,
            provider=self.name,
            model=self.model,
            prompt=prompt,
        )


def _parse_facts(block: str) -> dict[str, str]:
    facts: dict[str, str] = {}
    for line in block.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        facts[key.strip()] = value.strip()
    return facts
