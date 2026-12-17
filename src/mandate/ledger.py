"""Hash-chained decision metadata with a separate checkpoint for detecting lost tails.

The checkpoint detects a changed ledger while the checkpoint itself is intact. It
cannot authenticate both files against a writer who controls both.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

GENESIS = "0" * 64
# The MCP tools create separate Ledger objects in a single server process.
_LOCK = threading.RLock()


def default_path() -> Path:
    return Path(os.environ.get("MANDATE_LEDGER", Path.home() / ".mandate" / "receipts.jsonl"))


def _digest(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class LedgerIntegrityError(RuntimeError):
    def __init__(self, count: int, position: int, reason: str) -> None:
        self.count = count
        self.position = position
        super().__init__(f"Receipt verification failed at entry {position}. {reason}")


class Ledger:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self.checkpoint = self.path.with_name(self.path.name + ".checkpoint.json")

    def _read_chain(self) -> list[dict]:
        try:
            lines = self.path.read_bytes().splitlines(keepends=True)
        except FileNotFoundError:
            return []
        entries = []
        prev = GENESIS
        for i, line in enumerate(lines, 1):
            try:
                entry = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError) as exc:
                raise LedgerIntegrityError(len(lines), i, "Invalid JSON receipt.") from exc
            if not isinstance(entry, dict) or not line.endswith(b"\n"):
                raise LedgerIntegrityError(len(lines), i, "Incomplete or malformed receipt.")
            body = {k: v for k, v in entry.items() if k != "hash"}
            if (
                type(entry.get("seq")) is not int
                or entry["seq"] != i
                or entry.get("prev_hash") != prev
                or entry.get("hash") != _digest(body)
            ):
                raise LedgerIntegrityError(len(lines), i, "Invalid sequence or hash.")
            entries.append(entry)
            prev = entry["hash"]
        return entries

    def entries(self) -> list[dict]:
        with _LOCK:
            entries = self._read_chain()
            n = len(entries)
            try:
                saved = json.loads(self.checkpoint.read_text(encoding="utf-8"))
            except FileNotFoundError as exc:
                if n == 0:
                    return []
                raise LedgerIntegrityError(n, 1, "Missing checkpoint. Check the recovery guide.") from exc
            except (ValueError, RecursionError) as exc:
                raise LedgerIntegrityError(n, 1, "Invalid checkpoint.") from exc
            if not isinstance(saved, dict) or type(saved.get("count")) is not int or saved["count"] < 1:
                raise LedgerIntegrityError(n, 1, "Invalid checkpoint.")
            if saved["count"] != n:
                raise LedgerIntegrityError(
                    n, min(n, saved["count"]) + 1, "Receipt count differs from checkpoint."
                )
            if saved.get("head") != entries[-1]["hash"]:
                raise LedgerIntegrityError(n, n, "Final hash differs from checkpoint.")
            return entries

    def _save_checkpoint(self, entry: dict) -> None:
        state = {"count": entry["seq"], "head": entry["hash"]}
        with tempfile.TemporaryDirectory(dir=self.path.parent) as directory:
            temp_path = Path(directory) / "checkpoint.json"
            with temp_path.open("wb") as f:
                f.write(json.dumps(state).encode() + b"\n")
                f.flush()
                os.fsync(f.fileno())
            temp_path.replace(self.checkpoint)

    def restore_checkpoint(self, expected_count: int, expected_head: str) -> None:
        """Recover a missing checkpoint only against an independently trusted count and hash."""
        with _LOCK:
            if self.checkpoint.exists():
                raise FileExistsError("Refusing to overwrite an existing checkpoint.")
            entries = self._read_chain()
            n = len(entries)
            if not n or n != expected_count or entries[-1]["hash"] != expected_head:
                raise LedgerIntegrityError(n, n or 1, "Chain differs from the trusted count or final hash.")
            self._save_checkpoint(entries[-1])

    def append(self, receipt: dict) -> dict:
        with _LOCK:
            entries = self.entries()
            prev = entries[-1]["hash"] if entries else GENESIS
            body = {**receipt, "seq": len(entries) + 1, "prev_hash": prev}
            entry = {**body, "hash": _digest(body)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())
            # A crash between writes leaves a mismatch. Never silently bless the longer file.
            self._save_checkpoint(entry)
            return entry

    def get(self, receipt_id: str) -> dict | None:
        return next((e for e in self.entries() if e.get("receipt_id") == receipt_id), None)

    def verify(self) -> dict:
        try:
            entries = self.entries()
        except LedgerIntegrityError as exc:
            return {"ok": False, "entries": exc.count, "broken_at": exc.position, "reason": str(exc)}
        return {"ok": True, "entries": len(entries), "broken_at": None}
