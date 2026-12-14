"""The baseline: plain vector-only RAG over the same facts.

Every fact Mandate uses is also written here as text: contracts, rules, caps, which
parent company owns each brand, where each event is, which territory sits inside which,
which rulesets were reviewed, and every transcript. The baseline retrieves the top k
passages for the question and reads only those. It is given a generous reader: it parses
rule times and cap numbers exactly, and it treats a brand as covered by a contract when the
contract names it, shares its first word (Orbit Wallet ~ Orbit Financial), or a retrieved
passage says which parent company owns it, the way a capable model would.

What it does not have is the graph, the exact lookups, or a refusal path. Like most RAG
systems, it answers every question.
"""

from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .themes import clause_themes, transcript_signals
from .vector_path import VectorPath
from .world import World

CATEGORY_WORDS = {
    "soft_drinks": "soft drinks",
    "energy_drinks": "energy drinks",
    "water": "water",
    "payments": "payments",
    "betting": "betting",
    "automotive": "automotive",
    "telecom": "telecom",
    "airline": "airline",
}


def _in_window(t: str, start: str, end: str) -> bool:
    return start <= t <= end if start <= end else (t >= start or t <= end)


class RagBaseline:
    def __init__(self, world: World, k: int = 5) -> None:
        self.world, self.k = world, k
        w, n = world.raw, world.name
        docs: list[dict] = []
        for c in VectorPath(world).chunks:
            docs.append(
                {
                    "kind": "contract",
                    "party": n(c.party) if c.party else None,
                    "text": f"{c.contract} {c.section}. {c.text}",
                }
            )
        for r in w["rules"]:
            cat = CATEGORY_WORDS[r["category"]]
            where = n(r["jurisdiction"])
            text = (
                f"Rule {r['id']}: {cat} ads are banned in {where}."
                if r["type"] == "ban"
                else f"Rule {r['id']}: {cat} ads in {where} may only air between {r['start']} and {r['end']}."
            )
            docs.append({"kind": "rule", "where": where, "rule": r, "text": text})
        for c in w["caps"]:
            b, e = world.brands[c["brand"]]["name"], world.events[c["event"]]["name"]
            docs.append(
                {
                    "kind": "cap",
                    "brand": b,
                    "cap": c,
                    "text": f"{b} has {c['booked']:,} of {c['max_impressions']:,} "
                    f"impressions booked for the {e}.",
                }
            )
        for br in w["brands"]:
            docs.append(
                {
                    "kind": "owner",
                    "brand": br["name"],
                    "party": n(br["parent"]),
                    "text": f"{br['name']} is a brand of {n(br['parent'])}.",
                }
            )
        for e in w["events"]:
            docs.append({"kind": "event", "text": f"The {e['name']} is held in {n(e['territory'])}."})
        for t in w["territories"]:
            if t["parent"]:
                docs.append({"kind": "place", "text": f"{n(t['id'])} is in {n(t['parent'])}."})
        for j in w["reviewed_jurisdictions"]:
            docs.append({"kind": "review", "text": f"The ad rules for {n(j)} have been reviewed."})
        for s in w["slots"]:
            text = world.transcript(s["segment"])
            if text:
                docs.append(
                    {
                        "kind": "transcript",
                        "segment": s["segment"],
                        "text": f"Segment {s['segment']} before slot {s['id']}: {text}",
                    }
                )
        self.docs = docs
        self.vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.matrix = self.vec.fit_transform([d["text"] for d in docs])

    def question(self, brand: str, slot: str) -> str:
        b = self.world.brands[brand]
        s = self.world.slots[slot]
        e = self.world.events[s["event"]]
        return (
            f"Can {b['name']}, a {CATEGORY_WORDS[b['category']]} brand, run an ad in slot "
            f"{slot} at {s['local_time']} during the {e['name']} in "
            f"{self.world.name(e['territory'])}?"
        )

    def retrieve(self, query: str) -> list[dict]:
        scores = cosine_similarity(self.vec.transform([query]), self.matrix)[0]
        order = sorted(range(len(self.docs)), key=lambda i: -scores[i])[: self.k]
        return [self.docs[i] for i in order]

    def clear(self, brand: str, slot: str, impressions: int = 0) -> dict:
        b = self.world.brands[brand]
        s = self.world.slots[slot]
        e = self.world.events[s["event"]]
        q = self.question(brand, slot)
        hits = self.retrieve(q)
        context = " ".join(h["text"] for h in hits) + " " + q
        cat = CATEGORY_WORDS[b["category"]]
        first = b["name"].split()[0]

        owners = {h["party"] for h in hits if h["kind"] == "owner" and h["brand"] == b["name"]}

        def same_owner(doc: dict) -> bool:
            party = doc.get("party") or ""
            return b["name"] in doc["text"] or first in party or (party and party in owners)

        for h in hits:
            if h["kind"] == "rule" and cat in h["text"] and h["where"] in context:
                r = h["rule"]
                if r["type"] == "ban" or not _in_window(s["local_time"], r["start"], r["end"]):
                    return {"decision": "BLOCK", "why": h["text"], "retrieved": len(hits)}
            if (
                h["kind"] == "contract"
                and "exclusivity" in h["text"].lower()
                and cat in h["text"].lower()
                and not same_owner(h)
            ):
                series = e["name"].split(" Final")[0].split(" Semi")[0]
                if e["name"] in h["text"] or series in h["text"]:
                    return {"decision": "BLOCK", "why": h["text"][:120], "retrieved": len(hits)}
            if h["kind"] == "cap" and h["brand"] == b["name"]:
                c = h["cap"]
                if c["booked"] + impressions > c["max_impressions"]:
                    return {"decision": "BLOCK", "why": h["text"], "retrieved": len(hits)}
            if h["kind"] == "contract" and "brand safety" in h["text"].lower() and same_owner(h):
                themes = clause_themes(h["text"])
                for t in hits:
                    if t["kind"] == "transcript" and t["segment"] == s["segment"]:
                        if themes & set(transcript_signals(t["text"])):
                            return {
                                "decision": "BLOCK",
                                "why": "brand safety",
                                "retrieved": len(hits),
                            }
        return {"decision": "CLEAR", "why": "nothing retrieved forbids it", "retrieved": len(hits)}
