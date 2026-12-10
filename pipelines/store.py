"""SQLite content table + CSV export.

This is the only piece of state the kit owns. Everything else is derived and
can be regenerated, which keeps the operator's job small: review rows, flip
status, export.
"""

from __future__ import annotations

import csv
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from pipelines.config import Settings, ensure_dirs

KIND_IMAGE = "image"
KIND_COPY = "copy"
KIND_VIDEO = "video"

STATUS_DRAFT = "draft"
STATUS_READY = "ready_for_review"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"

VALID_STATUSES = (STATUS_DRAFT, STATUS_READY, STATUS_APPROVED, STATUS_REJECTED)

CSV_COLUMNS = [
    "sku",
    "product",
    "platform",
    "kind",
    "title",
    "body",
    "hashtags",
    "media_path",
    "source_asset",
    "provider",
    "model",
    "status",
    "review_note",
    "run_id",
    "created_at",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS run (
    id TEXT PRIMARY KEY,
    client TEXT NOT NULL,
    sku TEXT NOT NULL,
    product TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    stats TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS content_item (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    client TEXT NOT NULL,
    sku TEXT NOT NULL,
    product TEXT NOT NULL,
    platform TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    hashtags TEXT NOT NULL DEFAULT '',
    media_path TEXT NOT NULL DEFAULT '',
    source_asset TEXT NOT NULL DEFAULT '',
    prompt TEXT NOT NULL DEFAULT '',
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    review_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_content_run ON content_item(run_id);
CREATE INDEX IF NOT EXISTS idx_content_status ON content_item(status);
CREATE INDEX IF NOT EXISTS idx_content_sku ON content_item(client, sku);
"""


@dataclass
class ContentItem:
    client: str
    sku: str
    product: str
    platform: str
    kind: str
    title: str = ""
    body: str = ""
    hashtags: str = ""
    media_path: str = ""
    source_asset: str = ""
    prompt: str = ""
    provider: str = ""
    model: str = ""
    status: str = STATUS_DRAFT
    review_note: str = ""
    run_id: str = ""
    id: str = ""
    created_at: str = ""
    updated_at: str = ""

    def as_row(self) -> dict:
        return {
            "sku": self.sku,
            "product": self.product,
            "platform": self.platform,
            "kind": self.kind,
            "title": self.title,
            "body": self.body,
            "hashtags": self.hashtags,
            "media_path": self.media_path,
            "source_asset": self.source_asset,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "review_note": self.review_note,
            "run_id": self.run_id,
            "created_at": self.created_at,
        }


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def connect(s: Settings) -> sqlite3.Connection:
    ensure_dirs(s)
    conn = sqlite3.connect(s.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(s: Settings) -> Path:
    with closing(connect(s)) as conn:
        conn.executescript(SCHEMA)
        conn.commit()
    return s.db_path


def create_run(s: Settings, *, client: str, sku: str, product: str, mode: str) -> str:
    run_id = new_id("run")
    with closing(connect(s)) as conn:
        conn.execute(
            "INSERT INTO run (id, client, sku, product, mode, status, created_at) VALUES (?,?,?,?,?,?,?)",
            (run_id, client, sku, product, mode, "running", now_iso()),
        )
        conn.commit()
    return run_id


def finish_run(s: Settings, run_id: str, status: str, stats: dict) -> None:
    import json

    with closing(connect(s)) as conn:
        conn.execute(
            "UPDATE run SET status = ?, stats = ?, finished_at = ? WHERE id = ?",
            (status, json.dumps(stats, ensure_ascii=False), now_iso(), run_id),
        )
        conn.commit()


def insert_items(s: Settings, items: list[ContentItem]) -> int:
    if not items:
        return 0
    stamp = now_iso()
    rows = []
    for item in items:
        item.id = item.id or new_id("item")
        item.created_at = item.created_at or stamp
        item.updated_at = stamp
        rows.append(
            (
                item.id,
                item.run_id,
                item.client,
                item.sku,
                item.product,
                item.platform,
                item.kind,
                item.title,
                item.body,
                item.hashtags,
                item.media_path,
                item.source_asset,
                item.prompt,
                item.provider,
                item.model,
                item.status,
                item.review_note,
                item.created_at,
                item.updated_at,
            )
        )
    with closing(connect(s)) as conn:
        conn.executemany(
            """INSERT INTO content_item
               (id, run_id, client, sku, product, platform, kind, title, body, hashtags,
                media_path, source_asset, prompt, provider, model, status, review_note,
                created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )
        conn.commit()
    return len(rows)


def list_items(s: Settings, *, status: str | None = None, sku: str | None = None, limit: int = 200) -> list[dict]:
    query = "SELECT * FROM content_item WHERE 1=1"
    params: list = []
    if status:
        query += " AND status = ?"
        params.append(status)
    if sku:
        query += " AND sku = ?"
        params.append(sku)
    query += " ORDER BY sku, kind, platform, created_at LIMIT ?"
    params.append(limit)
    with closing(connect(s)) as conn:
        return [dict(row) for row in conn.execute(query, params).fetchall()]


def get_item(s: Settings, item_id: str) -> dict | None:
    with closing(connect(s)) as conn:
        row = conn.execute("SELECT * FROM content_item WHERE id = ?", (item_id,)).fetchone()
        return dict(row) if row else None


def set_status(s: Settings, item_id: str, status: str, note: str = "") -> bool:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status: {status}")
    with closing(connect(s)) as conn:
        cur = conn.execute(
            "UPDATE content_item SET status = ?, review_note = ?, updated_at = ? WHERE id = ?",
            (status, note, now_iso(), item_id),
        )
        conn.commit()
        return cur.rowcount > 0


def set_ready_for_review(s: Settings, run_id: str) -> int:
    with closing(connect(s)) as conn:
        cur = conn.execute(
            "UPDATE content_item SET status = ?, updated_at = ? WHERE run_id = ? AND status = ?",
            (STATUS_READY, now_iso(), run_id, STATUS_DRAFT),
        )
        conn.commit()
        return cur.rowcount


def export_csv(s: Settings, out_path: Path | None = None) -> Path:
    ensure_dirs(s)
    target = out_path or (s.exports_dir / f"content-review-{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = list_items(s, limit=10000)
    # utf-8-sig so Excel on Windows opens Chinese/emoji correctly.
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in CSV_COLUMNS})
    return target


def run_summary(s: Settings, run_id: str) -> dict:
    with closing(connect(s)) as conn:
        run = conn.execute("SELECT * FROM run WHERE id = ?", (run_id,)).fetchone()
        if not run:
            return {}
        counts = conn.execute(
            "SELECT kind, COUNT(*) AS n FROM content_item WHERE run_id = ? GROUP BY kind", (run_id,)
        ).fetchall()
        return {"run": dict(run), "counts": {row["kind"]: row["n"] for row in counts}}
