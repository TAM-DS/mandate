"""Deterministic query routing.

A clearance request is split into five questions, and each goes to the store that can
answer it exactly. No model chooses the route, so the same request always takes the
same path, and the receipt can say which store answered which question.

  question                         store            why there
  -------------------------------  ---------------  -----------------------------------
  Is this jurisdiction reviewed?   graph -> SQL     location hierarchy, then a lookup
  Does a regional rule forbid it?  graph -> SQL     rules bind every territory inside
  Does someone hold exclusivity?   graph (Cypher)   grant -> territory -> event, multi-hop
  Is the sponsor's cap exceeded?   SQL (DuckDB)     arithmetic on exact numbers
  Does brand safety forbid it?     vector -> rules  find the clause, then match themes
"""

from __future__ import annotations

from . import checks

ROUTES = [
    ("jurisdiction", "graph->sql", checks.jurisdiction),
    ("regulatory", "graph->sql", checks.regulatory),
    ("exclusivity", "graph", checks.exclusivity),
    ("cap", "sql", checks.cap),
    ("brand_safety", "vector->rules", checks.brand_safety),
]


def plan() -> list[dict]:
    return [{"question": name, "route": route} for name, route, _ in ROUTES]
