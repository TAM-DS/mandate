"""The published numbers. If a change moves them, update the README and docs/eval-log.md."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(split):
    subprocess.run(
        [sys.executable, "scripts/run_eval.py", "--split", split],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return json.loads((ROOT / "results" / f"eval_{split}.json").read_text())


def test_published_scores():
    r = run("all")
    assert (r["mandate"]["correct"], r["mandate"]["false_clears"]) == (40, 0)
    assert r["baseline_vector_rag"]["refusals_caught"] == 0


def test_historical_false_clear_is_blocked():
    report = run("limits")
    case = next(row for row in report["rows"] if row["id"] == "k01")
    assert case["expected"] == case["mandate"] == "BLOCK"
    assert case["checks"]["brand_safety"] == "FAIL"
