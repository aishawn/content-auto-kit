"""ffmpeg rendering for a planned EDL.

Kept deliberately dumb: cut, normalise, grade, concat, optional burned captions.
No timeline editor, no transition library, no render farm - that is what the
reused tools are for if the client ever needs them.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from pipelines.config import KitError, Settings
from pipelines.steps.video_plan import Edl

if TYPE_CHECKING:
    from pipelines.services.backend_media import Voiceover

OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920
OUTPUT_FPS = 30
# Gentle, reversible grade: lift contrast a little, keep saturation honest.
COLOR_GRADE = "eq=contrast=1.06:saturation=1.05:brightness=0.01,unsharp=5:5:0.6:5:5:0.0"


def resolve_ffmpeg(settings: Settings) -> str:
    candidate = Path(settings.ffmpeg_path)
    if candidate.is_file():
        return str(candidate)
    found = shutil.which(settings.ffmpeg_path)
    if found:
        return found
    raise KitError(
        "ffmpeg not found. Install it, then re-run:\n"
        "  winget install --id Gyan.FFmpeg -e\n"
        "  (or) scoop install ffmpeg\n"
        "Then verify: ffmpeg -version\n"
        "Planning still works without ffmpeg (see the generated edl-v*.json)."
    )


def _run(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-6:]
        raise KitError("ffmpeg failed:\n" + "\n".join(tail))


def _shot_command(shot_path: Path, shot, out_path: Path, ffmpeg: str) -> list[str]:
    filters = (
        f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={OUTPUT_WIDTH}:{OUTPUT_HEIGHT},fps={OUTPUT_FPS},{COLOR_GRADE},format=yuv420p"
    )
    return [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{shot.start:.3f}", "-t", f"{shot.duration:.3f}",
        "-i", shot.asset_path,
        "-an", "-vf", filters,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        str(out_path),
    ]


def build_srt(edl: Edl) -> str:
    """Evenly timed captions from shot text. Placeholder for real alignment."""
    lines: list[str] = []
    cursor = 0.0
    stamp = 1
    for shot in edl.shots:
        text = (shot.caption or "").strip()
        if text:
            lines.append(f"{stamp}\n{_ts(cursor)} --> {_ts(cursor + shot.duration)}\n{text}\n")
            stamp += 1
        cursor += shot.duration
    return "\n".join(lines)


def _ts(seconds: float) -> str:
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    whole = int(secs)
    millis = int(round((secs - whole) * 1000))
    return f"{int(hours):02d}:{int(minutes):02d}:{whole:02d},{millis:03d}"


def render_edl(
    edl: Edl,
    *,
    output_path: Path,
    settings: Settings,
    burn_captions: bool = True,
    voiceover: "Voiceover | None" = None,
) -> Path:
    ffmpeg = resolve_ffmpeg(settings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    work = output_path.parent / f"work-v{edl.index}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)

    shot_files: list[Path] = []
    for shot in edl.shots:
        shot_out = work / f"shot-{shot.index:02d}.mp4"
        _run(_shot_command(shot_out, shot, shot_out, ffmpeg))
        shot_files.append(shot_out)

    concat_list = work / "concat.txt"
    concat_list.write_text(
        "".join(f"file '{path.as_posix()}'\n" for path in shot_files), encoding="utf-8"
    )
    combined = work / "combined.mp4"
    _run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
          "-f", "concat", "-safe", "0", "-i", str(concat_list),
          "-c", "copy", str(combined)])

    # Caption source: real TTS-aligned cues win over shot text, because the audio
    # and the on-screen line then match word for word.
    srt_text = ""
    if voiceover is not None and voiceover.srt_text.strip():
        srt_text = voiceover.srt_text
    elif burn_captions:
        srt_text = build_srt(edl)

    video_for_mux = combined
    if srt_text:
        srt_path = work / "captions.srt"
        srt_path.write_text(srt_text, encoding="utf-8")
        escaped = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
        style = (
            "FontName=Noto Sans,FontSize=22,PrimaryColour=&HFFFFFF,"
            "OutlineColour=&H000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=180"
        )
        burned = work / "combined-subtitled.mp4"
        _run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
              "-i", str(combined),
              "-vf", f"subtitles='{escaped}':force_style='{style}'",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
              "-an", str(burned)])
        video_for_mux = burned

    audio_path = getattr(voiceover, "audio_path", None) if voiceover is not None else None
    if audio_path and Path(audio_path).is_file():
        _run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
              "-i", str(video_for_mux),
              "-i", str(audio_path),
              "-map", "0:v:0", "-map", "1:a:0",
              "-shortest",
              "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
              str(output_path)])
    else:
        shutil.copyfile(video_for_mux, output_path)

    shutil.rmtree(work, ignore_errors=True)
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise KitError(f"Render produced no output: {output_path}")
    return output_path
