"""Semantic search over contract clauses and broadcast transcripts.

Local and offline: TF-IDF vectors from scikit-learn, no model download, no API. The
vector path only *finds* text. What the text obliges is decided deterministically
(see themes.py), so a similarity score never clears a placement on its own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .world import World

SAFETY_QUERY = "brand safety: spots must not be placed adjacent to segments showing"


@dataclass(frozen=True)
class Chunk:
    contract: str  # e.g. C-104
    doc: str  # file stem, e.g. C-104 or C-106-v2
    party: str | None  # parent company id named in the header, if any
    section: str  # section heading, e.g. "2. Brand safety"
    text: str


def _party(header: str, world: World) -> str | None:
    for pid, name in world.raw["parents"].items():
        if name in header:
            return pid
    return None


class VectorPath:
    def __init__(self, world: World) -> None:
        self.world = world
        self.chunks: list[Chunk] = []
        for path in world.contract_paths():
            body = path.read_text(encoding="utf-8")
            header = body.splitlines()[0]
            contract = re.match(r"# (C-\d+)", header).group(1)
            party = _party(header, world)
            for part in re.split(r"\n## ", body)[1:]:
                title, _, text = part.partition("\n")
                self.chunks.append(Chunk(contract, path.stem, party, title.strip(), text.strip()))
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self.matrix = self.vectorizer.fit_transform([c.section + " " + c.text for c in self.chunks])

    def search(self, query: str, party: str | None = None, k: int = 3) -> list[tuple[Chunk, float]]:
        scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix)[0]
        ranked = sorted(zip(self.chunks, scores, strict=True), key=lambda cs: -cs[1])
        if party is not None:
            ranked = [(c, s) for c, s in ranked if c.party == party]
        return [(c, float(s)) for c, s in ranked[:k]]

    def safety_clause(self, party: str) -> tuple[Chunk, float] | None:
        """The party's brand-safety clause, if its contracts have one."""
        for chunk, score in self.search(SAFETY_QUERY, party=party, k=5):
            if score > 0 and "brand safety" in chunk.section.lower():
                return chunk, score
        return None

    def transcript(self, segment: str) -> str | None:
        return self.world.transcript(segment)
