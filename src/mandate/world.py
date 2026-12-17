"""Load the synthetic world. Everything in data/ is fictional."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from . import data

DATA = Path(data.__file__).resolve().parent


@dataclass(frozen=True)
class World:
    raw: dict
    root: Path = DATA

    @classmethod
    def load(cls, root: Path = DATA) -> World:
        return cls(yaml.safe_load((root / "world.yaml").read_text(encoding="utf-8")), root)

    @cached_property
    def brands(self) -> dict[str, dict]:
        return {b["id"]: b for b in self.raw["brands"]}

    @cached_property
    def events(self) -> dict[str, dict]:
        return {e["id"]: e for e in self.raw["events"]}

    @cached_property
    def slots(self) -> dict[str, dict]:
        return {s["id"]: s for s in self.raw["slots"]}

    @cached_property
    def territories(self) -> dict[str, dict]:
        return {t["id"]: t for t in self.raw["territories"]}

    def name(self, key: str) -> str:
        return self.raw["names"].get(key) or self.raw["parents"].get(key) or key

    def contract_paths(self) -> list[Path]:
        return sorted((self.root / "contracts").glob("*.md"))

    def transcript(self, segment: str) -> str | None:
        p = self.root / "transcripts" / f"{segment}.txt"
        return p.read_text(encoding="utf-8").strip() if p.exists() else None
