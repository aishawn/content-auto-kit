"""Load per-client marketing context.

Per-client knowledge lives in markdown, not in code. That is the whole point of
the kit: a new client is a new folder, not a new branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pipelines.config import CLIENTS_DIR, KitError

BRAND_FILE = "brand-profile.md"
STYLE_FILE = "content-style.md"
RULES_FILE = "product-rules.md"


@dataclass
class ClientContext:
    client: str
    brand: str
    style: str
    rules: str
    dir: Path

    def combined(self) -> str:
        return (
            f"## Brand profile\n{self.brand}\n\n"
            f"## Product and compliance rules\n{self.rules}\n"
        )


def client_dir(client: str) -> Path:
    return CLIENTS_DIR / client


def load_client_context(client: str) -> ClientContext:
    directory = client_dir(client)
    if not directory.is_dir():
        raise KitError(
            f"Client context not found: {directory}. "
            f"Create {BRAND_FILE}, {STYLE_FILE} and {RULES_FILE} for this client first."
        )

    values: dict[str, str] = {}
    for filename in (BRAND_FILE, STYLE_FILE, RULES_FILE):
        path = directory / filename
        if not path.is_file():
            raise KitError(f"Missing client file: {path}")
        values[filename] = path.read_text(encoding="utf-8").strip()

    return ClientContext(
        client=client,
        brand=values[BRAND_FILE],
        style=values[STYLE_FILE],
        rules=values[RULES_FILE],
        dir=directory,
    )
