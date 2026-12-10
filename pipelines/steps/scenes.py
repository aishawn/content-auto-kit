"""Scene image generation.

Three fixed presets per SKU. The prompt is assembled from client markdown plus a
hard product-fidelity clause, because "looks premium" is worthless if the
product changed shape.
"""

from __future__ import annotations

from pathlib import Path

from pipelines.client_context import ClientContext
from pipelines.config import SCENE_PRESETS, Settings
from pipelines.manifest import SkuManifest
from pipelines.providers.base import ImageProvider
from pipelines.store import KIND_IMAGE, STATUS_DRAFT, ContentItem

SCENE_ORDER = ("hero", "lifestyle", "detail")
SCENE_ASPECT = {"hero": "portrait", "lifestyle": "portrait", "detail": "square"}

FIDELITY_CLAUSE = (
    "Hard constraints: reproduce the product exactly as shown in the reference image — "
    "same shape, proportions, material, facets, engraving and reflections. "
    "Do not redesign, recolor, embellish, or add/remove product details. "
    "Do not render any text, logo, monogram, watermark or face. "
    "Photorealistic commercial photography, no illustration, no 3D render look."
)


def build_scene_prompt(preset: str, manifest: SkuManifest, context: ClientContext) -> str:
    scene = SCENE_PRESETS[preset]
    product = manifest.product
    return (
        f"Scene: {scene}\n\n"
        f"Product: {product.fact_block()}\n\n"
        f"{FIDELITY_CLAUSE}\n\n"
        f"Brand direction:\n{context.brand}\n"
    )


def generate_scene_items(
    manifest: SkuManifest,
    context: ClientContext,
    provider: ImageProvider,
    settings: Settings,
    run_id: str,
) -> list[ContentItem]:
    out_dir = settings.assets_dir / manifest.client / manifest.sku / run_id / "images"
    reference_urls = [url for url in manifest.product.images if url.startswith(("http://", "https://"))]

    items: list[ContentItem] = []
    for preset in SCENE_ORDER:
        prompt = build_scene_prompt(preset, manifest, context)
        label = f"{manifest.sku}-{preset}"
        generated = provider.generate(
            prompt=prompt,
            product_images=reference_urls,
            aspect=SCENE_ASPECT[preset],
            out_dir=out_dir,
            label=label,
        )
        items.append(
            ContentItem(
                client=manifest.client,
                sku=manifest.sku,
                product=manifest.product.name,
                platform="shared",
                kind=KIND_IMAGE,
                title=f"{manifest.product.name} — {preset}",
                body="",
                media_path=str(generated.path),
                source_asset=", ".join(reference_urls),
                prompt=prompt,
                provider=generated.provider,
                model=generated.model,
                status=STATUS_DRAFT,
                run_id=run_id,
            )
        )
    return items


def image_out_dir(manifest: SkuManifest, settings: Settings, run_id: str) -> Path:
    return settings.assets_dir / manifest.client / manifest.sku / run_id / "images"
