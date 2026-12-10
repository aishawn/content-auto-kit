"""Provider interfaces.

The kit never talks to a model vendor directly. Each provider is a thin adapter
so switching from mock to a paid API never touches pipeline logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

# Aspect presets chosen for the three target platforms, not for aesthetics:
# 4:5 is the tallest safe Instagram feed ratio, 9:16 is required by Reels/TikTok.
ASPECTS = {
    "portrait": ("4:5", 1024, 1280),
    "vertical": ("9:16", 1080, 1920),
    "square": ("1:1", 1024, 1024),
}


@dataclass
class GeneratedImage:
    path: Path
    provider: str
    model: str
    prompt: str
    meta: dict = field(default_factory=dict)


@dataclass
class CopyResult:
    title: str
    body: str
    hashtags: str
    provider: str
    model: str
    prompt: str


class ImageProvider(Protocol):
    name: str
    model: str

    def generate(
        self,
        *,
        prompt: str,
        product_images: list[str],
        aspect: str,
        out_dir: Path,
        label: str,
    ) -> GeneratedImage: ...


class CopyProvider(Protocol):
    name: str
    model: str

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
    ) -> CopyResult: ...
