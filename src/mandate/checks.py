"""The five clearance checks. Each returns a status, a readable reason, and evidence.

Statuses:
  PASS            the check ran and found nothing against the placement
  FAIL            the check found something that blocks it
  MISSING         evidence the check needs does not exist
  CONFLICT        two sources disagree
  NOT_APPLICABLE  the check doesn't apply (no cap booked, no brand-safety clause)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .graph_path import GraphPath
from .sql_path import SqlPath
from .themes import clause_themes, transcript_signals
from .vector_path import VectorPath
from .world import World

PASS, FAIL, MISSING, CONFLICT, NA = "PASS", "FAIL", "MISSING", "CONFLICT", "NOT_APPLICABLE"


@dataclass
class Check:
    name: str
    paths: list[str]
    status: str
    reason: str
    evidence: list[dict] = field(default_factory=list)
    ms: float = 0.0


@dataclass
class Context:
    brand: dict
    parent: str
    slot: dict
    event: dict
    territory: str
    lineage: list[str]  # territory and its ancestors, nearest first
    country: str | None
    impressions: int


def _in_window(t: str, start: str, end: str) -> bool:
    return start <= t <= end if start <= end else (t >= start or t <= end)


def _timed(fn):
    def wrapper(*args, **kwargs) -> Check:
        t0 = time.perf_counter()
        check = fn(*args, **kwargs)
        check.ms = round((time.perf_counter() - t0) * 1000, 3)
        return check

    return wrapper


@_timed
def jurisdiction(ctx: Context, sql: SqlPath, world: World) -> Check:
    paths = ["graph", "sql"]
    if ctx.country is None:
        return Check("jurisdiction", paths, MISSING, "The slot's location has no country.")
    ev = [{"type": "territory_path", "path": ctx.lineage}]
    if not sql.is_reviewed(ctx.country):
        return Check(
            "jurisdiction",
            paths,
            MISSING,
            f"No reviewed ad ruleset for {world.name(ctx.country)}. No ruleset is not the "
            "same as no restrictions.",
            ev,
        )
    return Check("jurisdiction", paths, PASS, f"{world.name(ctx.country)} has a reviewed ruleset.", ev)


@_timed
def regulatory(ctx: Context, sql: SqlPath, world: World) -> Check:
    paths = ["graph", "sql"]
    rules = sql.rules_for(ctx.lineage, ctx.brand["category"])
    t = ctx.slot["local_time"]
    for r in rules:
        where = world.name(r["jurisdiction"])
        ev = [
            {
                "type": "rule",
                "id": r["id"],
                "jurisdiction": r["jurisdiction"],
                "applies_via": ctx.lineage,
            }
        ]
        if r["type"] == "ban":
            return Check(
                "regulatory",
                paths,
                FAIL,
                f"Rule {r['id']}: {ctx.brand['category']} ads are banned in {where}, which "
                f"contains {world.name(ctx.territory)}.",
                ev,
            )
        if r["type"] == "window" and not _in_window(t, r["start"], r["end"]):
            return Check(
                "regulatory",
                paths,
                FAIL,
                f"Rule {r['id']}: {ctx.brand['category']} ads in {where} may only air "
                f"{r['start']}–{r['end']}; this slot is at {t}.",
                ev,
            )
    if rules:
        ids = ", ".join(r["id"] for r in rules)
        return Check(
            "regulatory",
            paths,
            PASS,
            f"Applicable rules satisfied ({ids}).",
            [{"type": "rule", "id": r["id"]} for r in rules],
        )
    return Check("regulatory", paths, PASS, f"No rule restricts {ctx.brand['category']} ads here.")


@_timed
def exclusivity(ctx: Context, graph: GraphPath, world: World) -> Check:
    paths = ["graph"]
    grants = graph.grants_covering(ctx.event["id"], ctx.brand["category"])
    if not grants:
        return Check("exclusivity", paths, PASS, f"No {ctx.brand['category']} exclusivity covers this event.")
    by_contract: dict[str, list[dict]] = {}
    for g in grants:
        by_contract.setdefault(g["contract"], []).append(g)
    for contract, versions in by_contract.items():
        holders = {v["holder"] for v in versions}
        if len(versions) > 1 and len(holders) > 1:
            names = " and ".join(f"v{v['version']} ({world.name(v['holder'])})" for v in versions)
            return Check(
                "exclusivity",
                paths,
                CONFLICT,
                f"Contract {contract} has more than one current version naming different "
                f"holders: {names}. A human has to resolve which one stands.",
                [{"type": "grant", **v} for v in versions],
            )
    for g in grants:
        if g["holder"] != ctx.parent:
            return Check(
                "exclusivity",
                paths,
                FAIL,
                f"Contract {g['contract']} gives {world.name(g['holder'])} {ctx.brand['category']} "
                f"exclusivity in {world.name(g['territory'])}, which contains "
                f"{world.name(ctx.territory)}.",
                [{"type": "grant", **g, "event_path": ctx.lineage}],
            )
    return Check(
        "exclusivity",
        paths,
        PASS,
        f"{world.name(ctx.parent)} holds the exclusivity that covers this event.",
        [{"type": "grant", **g} for g in grants],
    )


@_timed
def cap(ctx: Context, sql: SqlPath, world: World) -> Check:
    paths = ["sql"]
    row = sql.cap(ctx.brand["id"], ctx.event["id"])
    if row is None:
        return Check("cap", paths, NA, "No impression cap is booked for this brand and event.")
    after = row["booked"] + ctx.impressions
    ev = [{"type": "cap", "brand": ctx.brand["id"], "event": ctx.event["id"], **row}]
    if after > row["max_impressions"]:
        return Check(
            "cap",
            paths,
            FAIL,
            f"{row['booked']:,} booked + {ctx.impressions:,} requested = {after:,}, over the "
            f"{row['max_impressions']:,} cap.",
            ev,
        )
    return Check(
        "cap",
        paths,
        PASS,
        f"{after:,} of {row['max_impressions']:,} impressions after this placement.",
        ev,
    )


@_timed
def brand_safety(ctx: Context, vec: VectorPath, world: World) -> Check:
    paths = ["vector"]
    found = vec.safety_clause(ctx.parent)
    if found is None:
        return Check(
            "brand_safety",
            paths,
            NA,
            f"No brand-safety clause in {world.name(ctx.parent)}'s contracts.",
        )
    chunk, score = found
    themes = clause_themes(chunk.text)
    clause_ev = {
        "type": "clause",
        "contract": chunk.doc,
        "section": chunk.section,
        "similarity": round(score, 3),
    }
    if not themes:
        return Check(
            "brand_safety",
            paths,
            NA,
            f"{chunk.doc} §{chunk.section} adds no restrictions.",
            [clause_ev],
        )
    segment = ctx.slot["segment"]
    text = vec.transcript(segment)
    if not text or not text.strip():
        return Check(
            "brand_safety",
            paths,
            MISSING,
            f"{chunk.doc} forbids {', '.join(sorted(themes))} next to this spot, and the "
            f"transcript for segment {segment} is missing, so the segment can't be checked.",
            [clause_ev, {"type": "segment", "id": segment, "transcript": None}],
        )
    signals = transcript_signals(text)
    hits = {th: w for th, w in signals.items() if th in themes}
    seg_ev = {"type": "segment", "id": segment, "signals": signals}
    if hits:
        what = "; ".join(f"{th} ({', '.join(w)})" for th, w in hits.items())
        return Check(
            "brand_safety",
            paths,
            FAIL,
            f"{chunk.doc} forbids placement next to {', '.join(sorted(themes))}. Segment "
            f"{segment} shows {what}.",
            [clause_ev, seg_ev],
        )
    return Check(
        "brand_safety",
        paths,
        PASS,
        f"Segment {segment} shows none of: {', '.join(sorted(themes))}.",
        [clause_ev, seg_ev],
    )
