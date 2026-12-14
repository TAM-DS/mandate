"""Deterministic lookups in DuckDB: slots, caps, regional rules, reviewed jurisdictions.

Numbers and rules are exact facts. They are never retrieved by similarity.
"""

from __future__ import annotations

import duckdb

from .world import World


class SqlPath:
    def __init__(self, world: World) -> None:
        self.db = duckdb.connect(":memory:")
        w = world.raw
        self.db.execute("CREATE TABLE slots(id TEXT PRIMARY KEY, event TEXT, local_time TEXT, segment TEXT)")
        self.db.executemany(
            "INSERT INTO slots VALUES (?, ?, ?, ?)",
            [(s["id"], s["event"], s["local_time"], s["segment"]) for s in w["slots"]],
        )
        self.db.execute("CREATE TABLE caps(brand TEXT, event TEXT, max_impressions BIGINT, booked BIGINT)")
        self.db.executemany(
            "INSERT INTO caps VALUES (?, ?, ?, ?)",
            [(c["brand"], c["event"], c["max_impressions"], c["booked"]) for c in w["caps"]],
        )
        self.db.execute(
            "CREATE TABLE rules(id TEXT, jurisdiction TEXT, category TEXT, type TEXT, "
            "start_time TEXT, end_time TEXT)"
        )
        self.db.executemany(
            "INSERT INTO rules VALUES (?, ?, ?, ?, ?, ?)",
            [
                (r["id"], r["jurisdiction"], r["category"], r["type"], r.get("start"), r.get("end"))
                for r in w["rules"]
            ],
        )
        self.db.execute("CREATE TABLE reviewed(jurisdiction TEXT PRIMARY KEY)")
        self.db.executemany("INSERT INTO reviewed VALUES (?)", [(j,) for j in w["reviewed_jurisdictions"]])

    def slot(self, slot_id: str) -> dict | None:
        row = self.db.execute(
            "SELECT id, event, local_time, segment FROM slots WHERE id = ?", [slot_id]
        ).fetchone()
        return dict(zip(("id", "event", "local_time", "segment"), row, strict=True)) if row else None

    def is_reviewed(self, jurisdiction: str) -> bool:
        return bool(
            self.db.execute("SELECT 1 FROM reviewed WHERE jurisdiction = ?", [jurisdiction]).fetchone()
        )

    def rules_for(self, jurisdictions: list[str], category: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT id, jurisdiction, type, start_time, end_time FROM rules "
            "WHERE category = ? AND list_contains(?, jurisdiction) ORDER BY id",
            [category, jurisdictions],
        ).fetchall()
        return [dict(zip(("id", "jurisdiction", "type", "start", "end"), r, strict=True)) for r in rows]

    def cap(self, brand: str, event: str) -> dict | None:
        row = self.db.execute(
            "SELECT max_impressions, booked FROM caps WHERE brand = ? AND event = ?",
            [brand, event],
        ).fetchone()
        return {"max_impressions": row[0], "booked": row[1]} if row else None
