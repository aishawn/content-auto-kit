"""SKU manifest loading and validation.

A manifest is the single input for one client SKU. Everything else in the kit
is derived from it, which is what makes a run reproducible.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pipelines.config import KitError


@dataclass
class Asset:
    path: str
    role: str = "footage"  # footage | product-shot | reference
    caption: str = ""
    sort_order: int = 0

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "role": self.role,
            "caption": self.caption,
            "sort_order": self.sort_order,
        }


@dataclass
class Product:
    name: str
    category: str = ""
    material: str = ""
    description: str = ""
    features: list[str] = field(default_factory=list)
    price: str = ""
    currency: str = "USD"
    customization: str = ""
    target_audience: str = ""
    images: list[str] = field(default_factory=list)
    videos: list[str] = field(default_factory=list)
    sensitive_marks: list[str] = field(default_factory=list)

    def fact_block(self) -> str:
        lines = [f"Product name: {self.name}"]
        for label, value in (
            ("Category", self.category),
            ("Material", self.material),
            ("Description", self.description),
            ("Customization", self.customization),
            ("Target audience", self.target_audience),
            ("Price", f"{self.price} {self.currency}".strip()),
        ):
            if value:
                lines.append(f"{label}: {value}")
        if self.features:
            lines.append("Key features: " + "; ".join(self.features))
        return "\n".join(lines)


@dataclass
class SkuManifest:
    client: str
    sku: str
    product: Product
    assets: list[Asset]
    platforms: list[str]
    target_video_seconds: float = 24.0
    shot_seconds: float = 3.0
    video_count: int = 3
    voiceover_text: str = ""
    voiceover_voice: str = ""
    voiceover_language: str = "en"
    source_path: Path | None = None
    base_dir: Path | None = None

    @property
    def label(self) -> str:
        return f"{self.client}/{self.sku}"


REQUIRED_KEYS = ("client", "sku", "product", "assets")


def load_manifest(path: str | Path) -> SkuManifest:
    manifest_path = Path(path).expanduser().resolve()
    if not manifest_path.is_file():
        raise KitError(f"Manifest not found: {manifest_path}")

    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise KitError(f"Manifest is not valid JSON: {manifest_path} ({exc})") from exc

    if not isinstance(raw, dict):
        raise KitError("Manifest root must be a JSON object")

    missing = [key for key in REQUIRED_KEYS if not raw.get(key)]
    if missing:
        raise KitError(f"Manifest missing required keys: {', '.join(missing)}")

    base_dir = manifest_path.parent
    product_raw = raw["product"]
    if not isinstance(product_raw, dict) or not product_raw.get("name"):
        raise KitError("Manifest product must be an object with a name")

    product = Product(
        name=str(product_raw.get("name", "")).strip(),
        category=str(product_raw.get("category", "")),
        material=str(product_raw.get("material", "")),
        description=str(product_raw.get("description", "")),
        features=[str(item) for item in product_raw.get("features", []) or []],
        price=str(product_raw.get("price", "")),
        currency=str(product_raw.get("currency", "USD")),
        customization=str(product_raw.get("customization", "")),
        target_audience=str(product_raw.get("target_audience", "")),
        images=[str(item) for item in product_raw.get("images", []) or []],
        videos=[str(item) for item in product_raw.get("videos", []) or []],
        sensitive_marks=[str(item) for item in product_raw.get("sensitive_marks", []) or []],
    )

    assets: list[Asset] = []
    for index, item in enumerate(raw.get("assets") or []):
        if isinstance(item, str):
            assets.append(Asset(path=item, sort_order=index))
            continue
        if not isinstance(item, dict) or not item.get("path"):
            raise KitError(f"assets[{index}] must be a path string or an object with a path")
        assets.append(
            Asset(
                path=str(item["path"]),
                role=str(item.get("role", "footage")),
                caption=str(item.get("caption", "")),
                sort_order=int(item.get("sort_order", index)),
            )
        )
    assets.sort(key=lambda item: item.sort_order)

    platforms = [str(item).lower() for item in raw.get("platforms") or ["facebook", "instagram", "tiktok"]]

    return SkuManifest(
        client=str(raw["client"]),
        sku=str(raw["sku"]),
        product=product,
        assets=assets,
        platforms=platforms,
        target_video_seconds=float(raw.get("target_video_seconds", 24)),
        shot_seconds=float(raw.get("shot_seconds", 3)),
        video_count=int(raw.get("video_count", 3)),
        voiceover_text=str(raw.get("voiceover_text", "")).strip(),
        voiceover_voice=str(raw.get("voiceover_voice", "")).strip(),
        voiceover_language=str(raw.get("voiceover_language", "en")).strip() or "en",
        source_path=manifest_path,
        base_dir=base_dir,
    )


def resolve_asset(manifest: SkuManifest, asset: Asset) -> Path:
    candidate = Path(asset.path)
    if candidate.is_absolute():
        return candidate
    assert manifest.base_dir is not None
    return (manifest.base_dir / candidate).resolve()


def missing_assets(manifest: SkuManifest) -> list[str]:
    return [str(resolve_asset(manifest, asset)) for asset in manifest.assets if not resolve_asset(manifest, asset).is_file()]
