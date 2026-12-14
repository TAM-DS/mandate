"""Append-only, hash-chained receipts. Each line carries the hash of the line before it,
so an edit or deletion anywhere breaks verification.

Receipts hold metadata only: ids, statuses and evidence references. Never transcript or
contract text.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

GENESIS = "0" * 64


def default_path() -> Path:
    return Path(os.environ.get("MANDATE_LEDGER", Path.home() / ".mandate" / "receipts.jsonl"))


def _digest(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class Ledger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def append(self, receipt: dict) -> dict:
        entries = self.entries()
        prev = entries[-1]["hash"] if entries else GENESIS
        body = {**receipt, "seq": len(entries) + 1, "prev_hash": prev}
        entry = {**body, "hash": _digest(body)}
        with self.path.open("a") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def get(self, receipt_id: str) -> dict | None:
        return next((e for e in self.entries() if e.get("receipt_id") == receipt_id), None)

    def verify(self) -> dict:
        prev = GENESIS
        entries = self.entries()
        for i, e in enumerate(entries, 1):
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prev_hash") != prev or _digest(body) != e.get("hash"):
                return {"ok": False, "entries": len(entries), "broken_at": i}
            prev = e["hash"]
        return {"ok": True, "entries": len(entries), "broken_at": None}
