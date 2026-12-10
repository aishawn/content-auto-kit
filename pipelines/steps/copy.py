"""Per-platform English copy.

Platform specs are data, not prompt vibes. Each one encodes the constraint that
actually gets a post rejected or scrolled past.
"""

from __future__ import annotations

from pipelines.client_context import ClientContext
from pipelines.manifest import SkuManifest
from pipelines.providers.base import CopyProvider
from pipelines.store import KIND_COPY, STATUS_DRAFT, ContentItem

PLATFORM_SPECS: dict[str, str] = {
    "facebook": (
        "Primary text: 2-4 sentences, 320-600 characters. First sentence must name the occasion "
        "or the recipient, not the product. Max 1 emoji. End with a concrete next step "
        "('Message us your text' style). Hashtags: exactly 3, broad + niche. "
        "Title: under 70 characters, no ALL CAPS."
    ),
    "instagram": (
        "First line is the hook and must work truncated at ~125 characters. "
        "Then 3-5 short lines separated by blank lines; line breaks matter more than length. "
        "No link in body (link goes in bio). Hashtags: 5-8, mix of #giftideas-scale and specific. "
        "Title: under 60 characters."
    ),
    "tiktok": (
        "On-screen hook: under 40 characters, spoken-word register, no hashtags inside the hook. "
        "Caption: 1-2 short conversational lines, under 150 characters total. "
        "Hashtags: 3-5, include one broad discovery tag. Title: the on-screen hook itself."
    ),
}


def build_copy_prompt(platform: str, manifest: SkuManifest, context: ClientContext) -> tuple[str, str, str]:
    spec = PLATFORM_SPECS.get(platform)
    if spec is None:
        raise ValueError(f"Unsupported platform: {platform}")
    return manifest.product.fact_block(), context.combined(), context.style


def generate_copy_items(
    manifest: SkuManifest,
    context: ClientContext,
    provider: CopyProvider,
    settings,
    run_id: str,
) -> list[ContentItem]:
    out_dir = settings.assets_dir / manifest.client / manifest.sku / run_id / "copy"
    items: list[ContentItem] = []

    for platform in manifest.platforms:
        facts, brand_rules, style_rules = build_copy_prompt(platform, manifest, context)
        spec = PLATFORM_SPECS.get(platform, "Standard social post.")
        result = provider.generate(
            platform=platform,
            product_facts=facts,
            brand_rules=brand_rules,
            style_rules=style_rules,
            platform_spec=spec,
            out_dir=out_dir,
            label=f"{manifest.sku}-{platform}",
        )
        items.append(
            ContentItem(
                client=manifest.client,
                sku=manifest.sku,
                product=manifest.product.name,
                platform=platform,
                kind=KIND_COPY,
                title=result.title,
                body=result.body,
                hashtags=result.hashtags,
                media_path="",
                source_asset="",
                prompt=result.prompt,
                provider=result.provider,
                model=result.model,
                status=STATUS_DRAFT,
                run_id=run_id,
            )
        )
    return items
