"""Tests for the backend_media adapter, against a local stub server.

No network, no deps: stdlib unittest + http.server. Run with:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import base64
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pipelines.config import KitError
from pipelines.services.backend_media import BackendMediaClient

AUDIO_BYTES = b"ID3-fake-mp3-payload"


class StubHandler(BaseHTTPRequestHandler):
    received: list[dict] = []
    mode = "cues"

    def log_message(self, fmt: str, *args) -> None:  # silence
        pass

    def _send(self, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send({"status": "ok"})
            return
        self._send({"detail": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        StubHandler.received.append({"path": self.path, "body": body})

        if self.path == "/api/media/tts":
            payload = {
                "status": "ok",
                "contentBase64": base64.b64encode(AUDIO_BYTES).decode("ascii"),
                "mimeType": "audio/mpeg",
                "duration": 17.4,
                "voice": body.get("voice") or "en-US-AvaNeural",
                "provider": "edge",
            }
            if StubHandler.mode == "cues":
                payload["srtCues"] = [
                    {"start": 0.0, "end": 2.5, "text": "The engraving is cut inside the crystal."},
                    {"start": 2.5, "end": 5.0, "text": "Not printed on it."},
                ]
            else:
                payload["srt"] = "1\n00:00:00,000 --> 00:00:02,500\nProvided SRT wins.\n"
            self._send(payload)
            return

        if self.path == "/api/media/subtitles":
            self._send(
                {"status": "ok", "segments": [{"start": 0.0, "end": 1.5, "text": "Caption only."}]}
            )
            return

        self._send({"detail": "unknown"})


class BackendMediaClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        StubHandler.received = []
        StubHandler.mode = "cues"
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def test_tts_decodes_audio_and_builds_srt_from_cues(self) -> None:
        client = BackendMediaClient(self.base_url)
        voice = client.tts("The engraving is cut inside the crystal.", language="en", out_dir=self.out)

        self.assertTrue(voice.audio_path and voice.audio_path.is_file())
        self.assertEqual(voice.audio_path.read_bytes(), AUDIO_BYTES)
        self.assertEqual(voice.duration, 17.4)
        self.assertEqual(voice.provider, "edge")
        self.assertIn("00:00:00,000 --> 00:00:02,500", voice.srt_text)
        self.assertIn("Not printed on it.", voice.srt_text)

        sent = StubHandler.received[0]
        self.assertEqual(sent["path"], "/api/media/tts")
        self.assertEqual(sent["body"]["language"], "en")
        self.assertEqual(sent["body"]["uploadTarget"], "base64")

    def test_tts_prefers_server_side_srt(self) -> None:
        StubHandler.mode = "srt"
        voice = BackendMediaClient(self.base_url).tts("text", out_dir=self.out)
        self.assertIn("Provided SRT wins.", voice.srt_text)

    def test_voice_param_is_forwarded(self) -> None:
        BackendMediaClient(self.base_url).tts("text", voice="en-US-GuyNeural", out_dir=self.out)
        self.assertEqual(StubHandler.received[0]["body"]["voice"], "en-US-GuyNeural")

    def test_subtitles_returns_srt(self) -> None:
        srt = BackendMediaClient(self.base_url).subtitles("Caption only.", language="en")
        self.assertIn("Caption only.", srt)
        self.assertIn("-->", srt)

    def test_health(self) -> None:
        self.assertTrue(BackendMediaClient(self.base_url).health())

    def test_unreachable_service_raises_actionable_error(self) -> None:
        client = BackendMediaClient("http://127.0.0.1:9", timeout=2)
        with self.assertRaises(KitError) as ctx:
            client.tts("text", out_dir=self.out)
        message = str(ctx.exception)
        self.assertIn("Cannot reach backend_media", message)
        self.assertIn("BACKEND_MEDIA_BASE_URL", message)


if __name__ == "__main__":
    unittest.main()
