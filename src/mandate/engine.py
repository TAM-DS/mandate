"""Mandate: clear, block or refuse an ad placement, with a receipt for every decision."""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from . import checks as C
from .gate import REFUSE, decide
from .graph_path import GraphPath
from .ledger import Ledger
from .router import ROUTES, plan
from .sql_path import SqlPath
from .vector_path import VectorPath
from .world import World


def _evidence_refs(evidence: list[dict]) -> list[str]:
    """Ids only, for the ledger. Never text."""
    refs = []
    for e in evidence:
        t = e.get("type")
        if t == "rule":
            refs.append(f"rule:{e['id']}")
        elif t == "grant":
            refs.append(f"contract:{e['contract']}-v{e['version']}")
        elif t == "clause":
            refs.append(f"clause:{e['contract']}#{e['section']}")
        elif t == "segment":
            refs.append(f"segment:{e['id']}")
        elif t == "cap":
            refs.append(f"cap:{e['brand']}@{e['event']}")
        elif t == "territory_path":
            refs.append("path:" + ">".join(e["path"]))
    return refs


class Mandate:
    def __init__(self, world: World | None = None, ledger: Ledger | None = None) -> None:
        self.world = world or World.load()
        self.sql = SqlPath(self.world)
        self.graph = GraphPath(self.world)
        self.vector = VectorPath(self.world)
        self.ledger = ledger or Ledger()

    def _context(self, brand_id: str, slot_id: str, impressions: int) -> C.Context | str:
        brand = self.world.brands.get(brand_id)
        if brand is None:
            return f"Unknown brand '{brand_id}'. Known brands: {', '.join(sorted(self.world.brands))}."
        slot = self.sql.slot(slot_id)
        if slot is None:
            return f"Unknown slot '{slot_id}'. Known slots: {', '.join(sorted(self.world.slots))}."
        event = self.world.events[slot["event"]]
        lineage = self.graph.ancestors(event["territory"])
        country = next((t for t in lineage if self.world.territories[t]["kind"] == "country"), None)
        return C.Context(
            brand=brand,
            parent=self.graph.parent_of(brand_id),
            slot=slot,
            event=event,
            territory=event["territory"],
            lineage=lineage,
            country=country,
            impressions=impressions,
        )

    def clear(self, brand: str, slot: str, impressions: int = 0, record: bool = True) -> dict:
        if isinstance(impressions, bool) or not isinstance(impressions, int) or impressions < 0:
            raise ValueError("impressions must be a non-negative integer")
        t0 = time.perf_counter()
        request = {"brand": brand, "slot": slot, "impressions": impressions}
        ctx = self._context(brand, slot, impressions)
        if isinstance(ctx, str):
            results = [C.Check("request", [], C.MISSING, ctx)]
        else:
            stores = {"sql": self.sql, "graph": self.graph, "vector": self.vector}
            results = []
            for name, _route, fn in ROUTES:
                if name in ("jurisdiction", "regulatory", "cap"):
                    results.append(fn(ctx, stores["sql"], self.world))
                elif name == "exclusivity":
                    results.append(fn(ctx, stores["graph"], self.world))
                else:
                    results.append(fn(ctx, stores["vector"], self.world))
        decision, reasons = decide(results)
        latency = round((time.perf_counter() - t0) * 1000, 3)
        out = {
            "receipt_id": uuid.uuid4().hex[:12],
            "decision": decision,
            "reasons": reasons,
            "request": request,
            "route": plan(),
            "checks": [asdict(c) for c in results],
            "telemetry": {"latency_ms": latency, "api_spend_usd": 0.0, "model_tokens": 0},
        }
        if decision == REFUSE:
            out["next_step"] = "Escalate to legal or ad ops with this receipt; do not run the spot."
        if record:
            receipt = {
                "receipt_id": out["receipt_id"],
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "request": request,
                "decision": decision,
                "checks": [
                    {"name": c.name, "status": c.status, "evidence": _evidence_refs(c.evidence)}
                    for c in results
                ],
                "latency_ms": latency,
            }
            out["ledger"] = {"seq": self.ledger.append(receipt)["seq"]}
        return out
