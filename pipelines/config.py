"""Runtime configuration for content-auto-kit.

Design goal: keep this file boring. Everything is stdlib, everything is
overridable by environment variable, and nothing is required for mock mode.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
VAR_DIR = KIT_ROOT / "var"
CLIENTS_DIR = KIT_ROOT / "clients"
SKILLS_DIR = KIT_ROOT / "skills"

DEFAULT_PLATFORMS = ("facebook", "instagram", "tiktok")

SCENE_PRESETS = {
    "hero": "premium studio product hero shot, single hero subject centered, soft gradient backdrop, "
            "controlled rim light, glossy reflections, generous negative space at top for headline",
    "lifestyle": "real home interior in a modern Western apartment, product styled on a console table "
                 "next to a window, warm afternoon daylight, shallow depth of field, natural props only",
    "detail": "macro detail shot of the product surface and engraving, raking light to reveal texture, "
              "clean neutral background, no clutter",
}


class KitError(RuntimeError):
    """Expected, user-actionable failure. CLI prints the message without a traceback."""


def load_env_file(path: Path | None = None) -> dict[str, str]:
    """Parse a .env file (KEY=VALUE, # comments). Missing file yields {}."""
    target = path or (KIT_ROOT / ".env")
    values: dict[str, str] = {}
    if not target.is_file():
        return values
    for raw in target.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Settings:
    var_dir: Path
    db_path: Path
    assets_dir: Path
    exports_dir: Path
    provider_mode: str
    advidai_host: str
    advidai_api_key: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    ffmpeg_path: str
    backend_media_base_url: str

    @property
    def has_advidai(self) -> bool:
        return bool(self.advidai_host and self.advidai_api_key)

    @property
    def has_llm(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key)

    @property
    def has_backend_media(self) -> bool:
        return bool(self.backend_media_base_url)


def settings() -> Settings:
    env_file = load_env_file()

    def get(key: str, default: str = "") -> str:
        return os.environ.get(key) or env_file.get(key) or default

    var_dir = Path(get("CONTENT_KIT_VAR", str(VAR_DIR)))
    return Settings(
        var_dir=var_dir,
        db_path=Path(get("CONTENT_KIT_DB", str(var_dir / "content.db"))),
        assets_dir=Path(get("CONTENT_KIT_ASSETS", str(var_dir / "assets"))),
        exports_dir=Path(get("CONTENT_KIT_EXPORTS", str(var_dir / "exports"))),
        provider_mode=get("CONTENT_KIT_PROVIDER", "mock").lower(),
        advidai_host=get("ADVIDAI_HOST"),
        advidai_api_key=get("ADVIDAI_API_KEY"),
        llm_base_url=get("LLM_BASE_URL"),
        llm_api_key=get("LLM_API_KEY"),
        llm_model=get("LLM_MODEL", "deepseek-chat"),
        ffmpeg_path=get("FFMPEG_PATH", "ffmpeg"),
        backend_media_base_url=get("BACKEND_MEDIA_BASE_URL"),
    )


def ensure_dirs(s: Settings) -> None:
    for path in (s.var_dir, s.assets_dir, s.exports_dir):
        path.mkdir(parents=True, exist_ok=True)
