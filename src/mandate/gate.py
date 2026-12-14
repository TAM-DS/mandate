"""The decision. Deterministic, and every outcome names its reasons.

  BLOCK   any check FAILED: a rule, contract, cap or clause forbids the placement.
  REFUSE  nothing forbids it, but evidence is MISSING or in CONFLICT. A person decides.
  CLEAR   every check that applies PASSED.

A block outranks a refusal: when one check fails, the placement can't run whatever the
missing evidence would have said. Similarity scores never decide anything here.
"""

from __future__ import annotations

from .checks import CONFLICT, FAIL, MISSING, Check

CLEAR, BLOCK, REFUSE = "CLEAR", "BLOCK", "REFUSE"


def decide(checks: list[Check]) -> tuple[str, list[str]]:
    failed = [c for c in checks if c.status == FAIL]
    if failed:
        return BLOCK, [c.reason for c in failed]
    unresolved = [c for c in checks if c.status in (MISSING, CONFLICT)]
    if unresolved:
        return REFUSE, [c.reason for c in unresolved]
    return CLEAR, ["Every applicable check passed."]
