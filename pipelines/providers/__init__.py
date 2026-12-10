"""Provider factory. `auto` picks the paid path only when credentials exist."""

from __future__ import annotations

from pipelines.config import KitError, Settings
from pipelines.providers.advidai import AdvidaiImageProvider
from pipelines.providers.base import ASPECTS, CopyProvider, CopyResult, GeneratedImage, ImageProvider
from pipelines.providers.llm import LlmCopyProvider
from pipelines.providers.mock import MOCK_MODEL, MockCopyProvider, MockImageProvider

__all__ = [
    "ASPECTS",
    "CopyProvider",
    "CopyResult",
    "GeneratedImage",
    "ImageProvider",
    "MOCK_MODEL",
    "build_copy_provider",
    "build_image_provider",
    "resolve_mode",
]


def resolve_mode(settings: Settings, requested: str | None) -> str:
    mode = (requested or settings.provider_mode or "mock").lower()
    if mode != "auto":
        return mode
    return "configured" if (settings.has_advidai and settings.has_llm) else "mock"


def build_image_provider(settings: Settings, mode: str | None = None) -> ImageProvider:
    resolved = resolve_mode(settings, mode)
    if resolved in ("configured", "advidai"):
        if not settings.has_advidai:
            raise KitError(
                "ADVIDAI_HOST / ADVIDAI_API_KEY not set. Use --mode mock or fill .env first."
            )
        return AdvidaiImageProvider(settings.advidai_host, settings.advidai_api_key)
    if resolved == "mock":
        return MockImageProvider()
    raise KitError(f"Unknown image provider mode: {resolved}")


def build_copy_provider(settings: Settings, mode: str | None = None) -> CopyProvider:
    resolved = resolve_mode(settings, mode)
    if resolved in ("configured", "llm"):
        if not settings.has_llm:
            raise KitError("LLM_BASE_URL / LLM_API_KEY not set. Use --mode mock or fill .env first.")
        return LlmCopyProvider(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    if resolved == "mock":
        return MockCopyProvider()
    raise KitError(f"Unknown copy provider mode: {resolved}")
