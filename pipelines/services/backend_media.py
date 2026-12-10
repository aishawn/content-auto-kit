"""Adapters over services that already exist in the AdVidAI repo.

The rule here is **call, don't copy**. `backend_media` already owns TTS, subtitle
timing, ASR and frame analysis; re-implementing any of that in the kit would be
duplicated maintenance for zero gain.

What the kit deliberately does *not* delegate is the cut itself: backend_media's
compose path caps every clip at 5s and loops/shuffles to fill time, which is
exactly the behaviour we replaced. So we reuse its audio and captions, and keep
our own ordered EDL render.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from pipelines.config import KitError

TTS_PATH = "/api/media/tts"
SUBTITLES_PATH = "/api/media/subtitles"


@dataclass
class Voiceover:
    audio_path: Path | None
    srt_text: str
    duration: float
    voice: str
    provider: str


def _request(url: str, *, payload: dict | None = None, timeout: int = 180) -> dict:
    if payload is None:
        request = urllib.request.Request(url, method="GET")
    else:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        raise KitError(f"backend_media {url} failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise KitError(
            f"Cannot reach backend_media at {url}: {exc.reason}. "
            "Start it (uvicorn app:app) or unset BACKEND_MEDIA_BASE_URL to use captions only."
        ) from exc
    except json.JSONDecodeError as exc:
        raise KitError(f"backend_media returned non-JSON: {exc}") from exc


def build_srt_from_cues(cues: list[dict]) -> str:
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        start = _stamp(float(cue.get("start", 0)))
        end = _stamp(float(cue.get("end", 0)))
        text = str(cue.get("text", "")).strip()
        if not text:
            continue
        blocks.append(f"{index}\n{start} --> {end}\n{text}\n")
    return "\n".join(blocks)


def _stamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class BackendMediaClient:
    name = "backend_media"

    def __init__(self, base_url: str, timeout: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health(self) -> bool:
        try:
            _request(f"{self.base_url}/health", timeout=8)
            return True
        except KitError:
            return False

    def tts(
        self,
        text: str,
        *,
        voice: str | None = None,
        language: str = "en",
        out_dir: Path,
    ) -> Voiceover:
        """Synthesize voiceover and return audio + timed SRT.

        uploadTarget=base64 avoids requiring object storage just to get audio back,
        which keeps this usable on a laptop with no R2/S3 configured.
        """
        payload = {
            "text": text,
            "language": language,
            "uploadTarget": "base64",
        }
        if voice:
            payload["voice"] = voice

        data = _request(f"{self.base_url}{TTS_PATH}", payload=payload, timeout=self.timeout)

        srt_text = str(data.get("srt") or "")
        if not srt_text and data.get("srtCues"):
            srt_text = build_srt_from_cues(data["srtCues"])

        out_dir.mkdir(parents=True, exist_ok=True)
        audio_path: Path | None = None

        encoded = data.get("contentBase64") or ""
        if encoded:
            suffix = ".mp3" if "mpeg" in str(data.get("mimeType", "")) else ".bin"
            audio_path = out_dir / f"voiceover{suffix}"
            audio_path.write_bytes(base64.b64decode(encoded))
        elif data.get("audioUrl"):
            audio_path = out_dir / "voiceover.mp3"
            self._download(str(data["audioUrl"]), audio_path)

        return Voiceover(
            audio_path=audio_path,
            srt_text=srt_text,
            duration=float(data.get("duration") or 0.0),
            voice=str(data.get("voice") or voice or ""),
            provider=str(data.get("provider") or self.name),
        )

    def subtitles(self, text: str, *, language: str = "en") -> str:
        """Timed captions without audio, when you want on-screen text only."""
        data = _request(
            f"{self.base_url}{SUBTITLES_PATH}",
            payload={"text": text, "language": language},
            timeout=self.timeout,
        )
        srt_text = str(data.get("srt") or "")
        if not srt_text and data.get("segments"):
            srt_text = build_srt_from_cues(data["segments"])
        return srt_text

    def _download(self, url: str, target: Path) -> None:
        request = urllib.request.Request(url, headers={"User-Agent": "content-auto-kit/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                target.write_bytes(response.read())
        except urllib.error.URLError as exc:
            raise KitError(f"Voiceover audio could not be downloaded: {exc}") from exc
