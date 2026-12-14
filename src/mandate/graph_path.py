"""Multi-hop relationship checks in an embedded property graph, queried with Cypher.

Engine: Ladybug (`real-ladybug`), the maintained community fork of Kuzu. Kuzu itself was
archived on October 10, 2025; see docs/decisions.md.

Nodes: Territory, Parent, Brand, Event, Grant.
Edges: Territory-PART_OF->Territory, Parent-OWNS->Brand, Event-HELD_IN->Territory,
       Parent-HOLDS->Grant, Grant-COVERS->Territory.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import real_ladybug as lb

from .world import World

SCHEMA = [
    "CREATE NODE TABLE Territory(id STRING, kind STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Parent(id STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Brand(id STRING, category STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Event(id STRING, series STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Grant(key STRING, contract STRING, version INT64, status STRING, "
    "category STRING, scope_series STRING, scope_event STRING, PRIMARY KEY(key))",
    "CREATE REL TABLE PART_OF(FROM Territory TO Territory)",
    "CREATE REL TABLE OWNS(FROM Parent TO Brand)",
    "CREATE REL TABLE HELD_IN(FROM Event TO Territory)",
    "CREATE REL TABLE HOLDS(FROM Parent TO Grant)",
    "CREATE REL TABLE COVERS(FROM Grant TO Territory)",
]

MAX_DEPTH = 6  # city -> country -> region -> global is 3 hops; 6 leaves headroom


class GraphPath:
    def __init__(self, world: World, path: Path | None = None) -> None:
        self._tmp = None
        if path is None:
            self._tmp = tempfile.TemporaryDirectory(prefix="mandate-graph-")
            path = Path(self._tmp.name) / "graph"
        self.db = lb.Database(str(path))
        self.conn = lb.Connection(self.db)
        for stmt in SCHEMA:
            self.conn.execute(stmt)
        self._load(world)

    def _q(self, query: str, params: dict | None = None) -> list[list]:
        result = self.conn.execute(query, params or {})
        rows = []
        while result.has_next():
            rows.append(result.get_next())
        return rows

    def _load(self, world: World) -> None:
        w = world.raw
        for t in w["territories"]:
            self._q("CREATE (:Territory {id: $id, kind: $kind})", {"id": t["id"], "kind": t["kind"]})
        for t in w["territories"]:
            if t["parent"]:
                self._q(
                    "MATCH (a:Territory {id: $a}), (b:Territory {id: $b}) CREATE (a)-[:PART_OF]->(b)",
                    {"a": t["id"], "b": t["parent"]},
                )
        for p in w["parents"]:
            self._q("CREATE (:Parent {id: $id})", {"id": p})
        for b in w["brands"]:
            self._q("CREATE (:Brand {id: $id, category: $c})", {"id": b["id"], "c": b["category"]})
            self._q(
                "MATCH (p:Parent {id: $p}), (b:Brand {id: $b}) CREATE (p)-[:OWNS]->(b)",
                {"p": b["parent"], "b": b["id"]},
            )
        for e in w["events"]:
            self._q("CREATE (:Event {id: $id, series: $s})", {"id": e["id"], "s": e["series"] or ""})
            self._q(
                "MATCH (e:Event {id: $e}), (t:Territory {id: $t}) CREATE (e)-[:HELD_IN]->(t)",
                {"e": e["id"], "t": e["territory"]},
            )
        for g in w["exclusivity"]:
            key = f"{g['contract']}-v{g['version']}"
            self._q(
                "CREATE (:Grant {key: $k, contract: $c, version: $v, status: $st, category: $cat, "
                "scope_series: $ss, scope_event: $se})",
                {
                    "k": key,
                    "c": g["contract"],
                    "v": g["version"],
                    "st": g["status"],
                    "cat": g["category"],
                    "ss": g["scope_series"] or "",
                    "se": g["scope_event"] or "",
                },
            )
            self._q(
                "MATCH (p:Parent {id: $p}), (g:Grant {key: $k}) CREATE (p)-[:HOLDS]->(g)",
                {"p": g["holder"], "k": key},
            )
            self._q(
                "MATCH (g:Grant {key: $k}), (t:Territory {id: $t}) CREATE (g)-[:COVERS]->(t)",
                {"k": key, "t": g["territory"]},
            )

    def ancestors(self, territory: str) -> list[str]:
        """The territory and everything it sits inside, nearest first."""
        rows = self._q(
            f"MATCH p = (a:Territory {{id: $t}})-[:PART_OF*0..{MAX_DEPTH}]->(b:Territory) "
            "RETURN b.id, length(p) ORDER BY length(p)",
            {"t": territory},
        )
        return [r[0] for r in rows]

    def parent_of(self, brand: str) -> str | None:
        rows = self._q("MATCH (p:Parent)-[:OWNS]->(:Brand {id: $b}) RETURN p.id", {"b": brand})
        return rows[0][0] if rows else None

    def grants_covering(self, event: str, category: str) -> list[dict]:
        """Current exclusivity grants in this category whose territory contains the event's
        location and whose scope names this event or its series. Multi-hop by design."""
        rows = self._q(
            f"MATCH (e:Event {{id: $e}})-[:HELD_IN]->(:Territory)-[:PART_OF*0..{MAX_DEPTH}]->"
            "(t:Territory)<-[:COVERS]-(g:Grant {category: $cat}), (p:Parent)-[:HOLDS]->(g) "
            "WHERE g.status = 'current' AND (g.scope_event = e.id OR "
            "(g.scope_series <> '' AND g.scope_series = e.series)) "
            "RETURN g.contract, g.version, p.id, t.id ORDER BY g.contract, g.version",
            {"e": event, "cat": category},
        )
        return [{"contract": r[0], "version": r[1], "holder": r[2], "territory": r[3]} for r in rows]
