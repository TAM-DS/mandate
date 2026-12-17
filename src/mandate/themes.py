"""Deterministic theme matching for brand safety.

A clause names themes it forbids; a transcript shows themes. Both are matched with small,
reviewable word lists, not model judgement, so every block can be traced to a phrase.
This is a stated limit: a segment that implies violence without these words is missed.
"""

from __future__ import annotations

import re

# Clause wording -> theme. Longest phrases first, so "graphic injury" isn't also "injury".
CLAUSE_THEMES = [
    ("graphic injury", "graphic_injury"),
    ("player injury", "injury"),
    ("injury", "injury"),
    ("violence", "violence"),
    ("gambling", "gambling"),
]

TRANSCRIPT_SIGNALS = {
    "violence": ["brawl", "fight", "punch", "assault", "violent", "violence"],
    "graphic_injury": ["graphic injury", "cut from the wreckage", "blood"],
    "injury": ["injury", "injured", "stretchered", "medical team"],
    "gambling": ["betting", "odds", "wager", "gambling", "sportsbook"],
}


# Match these as whole words so terms like "shovel" cannot trigger a block.
PHYSICAL_CONTACT = {"scuffle", "scuffles", "scuffled", "scuffling", "shove", "shoves", "shoved", "shoving"}


def clause_themes(text: str) -> set[str]:
    t = text.lower()
    found: set[str] = set()
    for phrase, theme in CLAUSE_THEMES:
        if phrase in t:
            found.add(theme)
            t = t.replace(phrase, " ")
    return found


def transcript_signals(text: str) -> dict[str, list[str]]:
    t = text.lower()
    hits = {}
    for theme, words in TRANSCRIPT_SIGNALS.items():
        matched = [w for w in words if re.search(r"\b" + re.escape(w), t)]
        if matched:
            hits[theme] = matched
    for word in dict.fromkeys(re.findall(r"\b\w+\b", t)):
        if word in PHYSICAL_CONTACT:
            hits.setdefault("violence", []).append(word)
    return hits
