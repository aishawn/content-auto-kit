"""Thin review UI + JSON API (stdlib http.server).

Endpoints
  GET  /                     review page
  GET  /api/items            ?status=&sku=
  POST /api/items/<id>/status {status, note}
  POST /api/run              {manifest, mode, skip, render_video}
  GET  /api/export.csv       download CSV
  GET  /media?path=...       serve files under var/assets only

Bind to 127.0.0.1 by default. This is an operator tool, not a public service:
put it behind a reverse proxy with auth before exposing it.
"""

from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from pipelines import store
from pipelines.config import KitError, ensure_dirs, settings
from pipelines.runner import run_pipeline

STATIC_DIR = Path(__file__).resolve().parent / "static"


class Handler(BaseHTTPRequestHandler):
    server_version = "content-auto-kit/1.0"

    def log_message(self, fmt: str, *args) -> None:  # quieter console
        print(f"[web] {fmt % args}")

    # ---------- helpers ----------
    def _json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _file(self, path: Path, download_name: str | None = None) -> None:
        if not path.is_file():
            self._json({"ok": False, "error": "not found"}, 404)
            return
        data = path.read_bytes()
        mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    # ---------- routes ----------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        s = settings()

        if parsed.path in ("/", "/index.html"):
            self._file(STATIC_DIR / "index.html")
            return

        if parsed.path == "/api/items":
            store.init_db(s)
            params = parse_qs(parsed.query)
            rows = store.list_items(
                s,
                status=(params.get("status") or [None])[0],
                sku=(params.get("sku") or [None])[0],
                limit=int((params.get("limit") or ["300"])[0]),
            )
            self._json({"ok": True, "items": rows})
            return

        if parsed.path == "/api/export.csv":
            ensure_dirs(s)
            store.init_db(s)
            path = store.export_csv(s)
            self._file(path, download_name=path.name)
            return

        if parsed.path == "/media":
            params = parse_qs(parsed.query)
            raw = (params.get("path") or [""])[0]
            target = Path(unquote(raw)).resolve()
            allowed = s.assets_dir.resolve()
            if not str(target).startswith(str(allowed)) or not target.is_file():
                self._json({"ok": False, "error": "forbidden"}, 403)
                return
            self._file(target)
            return

        self._json({"ok": False, "error": "not found"}, 404)

    def do_POST(self) -> None:
        s = settings()
        store.init_db(s)
        parsed = urlparse(self.path)
        body = self._body()

        if parsed.path == "/api/run":
            manifest = body.get("manifest")
            if not manifest:
                self._json({"ok": False, "error": "manifest is required"}, 400)
                return
            try:
                result = run_pipeline(
                    manifest,
                    mode=body.get("mode") or None,
                    skip=body.get("skip") or "",
                    render_video=bool(body.get("render_video")),
                )
            except KitError as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
                return
            self._json({"ok": True, **result})
            return

        parts = parsed.path.strip("/").split("/")
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "items" and parts[3] == "status":
            item_id = parts[2]
            status = body.get("status", "")
            note = body.get("note", "")
            if status not in store.VALID_STATUSES:
                self._json({"ok": False, "error": f"invalid status: {status}"}, 400)
                return
            if not store.set_status(s, item_id, status, note):
                self._json({"ok": False, "error": "item not found"}, 404)
                return
            self._json({"ok": True, "id": item_id, "status": status})
            return

        self._json({"ok": False, "error": "not found"}, 404)


def serve(host: str = "127.0.0.1", port: int = 8787) -> None:
    s = settings()
    ensure_dirs(s)
    store.init_db(s)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"content-auto-kit review UI  ->  http://{host}:{port}")
    print(f"db: {s.db_path}")
    print("Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
