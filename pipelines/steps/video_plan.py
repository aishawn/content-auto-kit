"""Shot planning (EDL) — the part that decides whether a video is watchable.

Replaces the old "cap every clip at 5s, then shuffle and loop to fill time"
behaviour with three hard rules:

1. shots keep manifest order (no random),
2. each shot is 2.5-3.5s (pacing), never longer than the source clip,
3. a shot is never reused inside one video; if footage is short we fail loudly
   instead of silently repeating frames.

Planning is pure Python so it can be verified with no ffmpeg and no GPU.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from pipelines.config import KitError, Settings
from pipelines.manifest import SkuManifest, resolve_asset

MIN_SHOT_SECONDS = 2.5
MAX_SHOT_SECONDS = 3.5
MIN_TOTAL_SECONDS = 15.0
MAX_TOTAL_SECONDS = 30.0
SHORTEST_USABLE_CLIP = 1.0


@dataclass
class Shot:
    index: int
    asset_path: str
    role: str
    start: float
    duration: float
    caption: str = ""
    probed_duration: float | None = None

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "asset": self.asset_path,
            "role": self.role,
            "start": round(self.start, 3),
            "duration": round(self.duration, 3),
            "caption": self.caption,
            "probed_duration": self.probed_duration,
        }


@dataclass
class Edl:
    index: int
    total_seconds: float
    shots: list[Shot]
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "version": 1,
            "video": self.index,
            "total_seconds": round(self.total_seconds, 3),
            "shot_count": len(self.shots),
            "shots": [shot.as_dict() for shot in self.shots],
            "warnings": self.warnings,
        }


def resolve_ffprobe(ffmpeg_path: str) -> str | None:
    """Locate ffprobe next to the configured ffmpeg, else on PATH."""
    candidate = Path(ffmpeg_path)
    if candidate.is_file():
        sibling = candidate.with_name("ffprobe" + candidate.suffix)
        if sibling.is_file():
            return str(sibling)
    return shutil.which("ffprobe")


def probe_duration(path: Path, ffprobe: str | None) -> float | None:
    if not ffprobe or not path.is_file():
        return None
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, check=False, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        value = float((result.stdout or "0").strip())
    except ValueError:
        return None
    return value if value > 0 else None


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def plan_videos(
    manifest: SkuManifest,
    settings: Settings,
    run_id: str,
    *,
    persist: bool = True,
) -> list[Edl]:
    ffprobe = resolve_ffprobe(settings.ffmpeg_path)
    shot_target = _clamp(manifest.shot_seconds, MIN_SHOT_SECONDS, MAX_SHOT_SECONDS)
    total_target = _clamp(manifest.target_video_seconds, MIN_TOTAL_SECONDS, MAX_TOTAL_SECONDS)
    shots_needed = max(1, math.ceil(round(total_target / shot_target, 6)))

    footage = [asset for asset in manifest.assets if asset.role in ("footage", "product-shot")]
    if not footage:
        raise KitError("Manifest has no assets with role 'footage' or 'product-shot'")

    probed: list[tuple[Path, float | None]] = []
    for asset in footage:
        path = resolve_asset(manifest, asset)
        probed.append((path, probe_duration(path, ffprobe)))

    usable = [
        (asset, path, duration)
        for asset, (path, duration) in zip(footage, probed)
        if duration is None or duration >= SHORTEST_USABLE_CLIP
    ]

    if len(usable) < shots_needed:
        raise KitError(
            f"Not enough footage for a {total_target:g}s video: need {shots_needed} distinct "
            f"shots at {shot_target:g}s each, only {len(usable)} usable clip(s) available.\n"
            f"Fix by doing one of: add more footage to the manifest, lower "
            f"'target_video_seconds' (min {MIN_TOTAL_SECONDS:g}s), or raise 'shot_seconds' "
            f"(max {MAX_SHOT_SECONDS:g}s). Repeating shots is intentionally not allowed."
        )

    warnings: list[str] = []
    if ffprobe is None:
        warnings.append(
            "ffprobe not found: shot lengths are assumed, not measured. "
            "Install ffmpeg to get exact trims."
        )

    edls: list[Edl] = []
    for video_index in range(max(1, manifest.video_count)):
        shots: list[Shot] = []
        remaining = total_target
        for slot in range(shots_needed):
            asset, path, duration = usable[(video_index * shots_needed + slot) % len(usable)]
            wanted = min(shot_target, remaining)
            if duration is not None:
                wanted = min(wanted, duration)
            # Spread the remaining time so the last shot is not a 0.3s stub.
            if total_target - sum(shot.duration for shot in shots) - wanted < 0:
                wanted = max(SHORTEST_USABLE_CLIP, total_target - sum(shot.duration for shot in shots))
            shots.append(
                Shot(
                    index=slot,
                    asset_path=str(path),
                    role=asset.role,
                    start=0.0 if not duration else max(0.0, min(duration - wanted, duration * 0.15)),
                    duration=round(wanted, 3),
                    caption=asset.caption,
                    probed_duration=duration,
                )
            )
            remaining = total_target - sum(shot.duration for shot in shots)
            if remaining <= 0:
                break

        edl = Edl(index=video_index + 1, total_seconds=sum(s.duration for s in shots), shots=shots, warnings=list(warnings))
        if edl.total_seconds < MIN_TOTAL_SECONDS:
            raise KitError(
                f"Video {edl.index} planned at {edl.total_seconds:g}s, below the {MIN_TOTAL_SECONDS:g}s "
                f"minimum. Add footage or raise 'target_video_seconds'."
            )
        edls.append(edl)

    if persist:
        out_dir = settings.assets_dir / manifest.client / manifest.sku / run_id / "video"
        out_dir.mkdir(parents=True, exist_ok=True)
        for edl in edls:
            (out_dir / f"edl-v{edl.index}.json").write_text(
                json.dumps(edl.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
            )

    return edls
