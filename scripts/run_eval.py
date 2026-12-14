"""Score Mandate and the vector-only RAG baseline on the labeled cases. No model, no network.

    python scripts/run_eval.py --split dev
    python scripts/run_eval.py --split heldout
    python scripts/run_eval.py --split all

Writes results/eval_<split>.json, which reproduces exactly on any machine, and
results/timing_<split>.json, which doesn't and isn't committed. The number that matters
most is false clears: a spot cleared that should have been blocked or escalated is the
error that costs money.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mandate.baseline import RagBaseline  # noqa: E402
from mandate.engine import Mandate  # noqa: E402
from mandate.ledger import Ledger  # noqa: E402
from mandate.world import World  # noqa: E402

SPLITS = {
    "dev": ["cases_dev.yaml"],
    "heldout": ["cases_heldout.yaml"],
    "all": ["cases_dev.yaml", "cases_heldout.yaml"],
    "limits": ["known_limits.yaml"],
}


def score(rows: list[dict], key: str) -> dict:
    n = len(rows)
    correct = sum(r[key] == r["expected"] for r in rows)
    false_clear = [r["id"] for r in rows if r[key] == "CLEAR" and r["expected"] != "CLEAR"]
    false_block = [r["id"] for r in rows if r[key] == "BLOCK" and r["expected"] == "CLEAR"]
    should_refuse = [r for r in rows if r["expected"] == "REFUSE"]
    return {
        "correct": correct,
        "total": n,
        "accuracy": round(correct / n, 3),
        "false_clears": len(false_clear),
        "false_clear_ids": false_clear,
        "false_blocks": len(false_block),
        "false_block_ids": false_block,
        "refusals_caught": sum(r[key] == "REFUSE" for r in should_refuse),
        "refusals_expected": len(should_refuse),
        "misses": [r["id"] for r in rows if r[key] != r["expected"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=SPLITS, default="all")
    args = ap.parse_args()

    cases = [c for f in SPLITS[args.split] for c in yaml.safe_load((ROOT / "eval" / f).open())]
    world = World.load()
    with tempfile.TemporaryDirectory() as tmp:
        engine = Mandate(world, ledger=Ledger(Path(tmp) / "eval.jsonl"))
        baseline = RagBaseline(world)
        rows, latencies = [], []
        for c in cases:
            m = engine.clear(c["brand"], c["slot"], c["impressions"], record=False)
            b = baseline.clear(c["brand"], c["slot"], c["impressions"])
            latencies.append(m["telemetry"]["latency_ms"])
            rows.append(
                {
                    "id": c["id"],
                    "brand": c["brand"],
                    "slot": c["slot"],
                    "impressions": c["impressions"],
                    "expected": c["expected"],
                    "why": c["why"],
                    "mandate": m["decision"],
                    "mandate_reasons": m["reasons"],
                    "checks": {ck["name"]: ck["status"] for ck in m["checks"]},
                    "baseline": b["decision"],
                    "baseline_why": b["why"],
                }
            )

    sweep = []
    for k in (3, 5, 10, 20, 40):
        rag = RagBaseline(world, k=k)
        rk = [{**r, "baseline": rag.clear(r["brand"], r["slot"], r["impressions"])["decision"]} for r in rows]
        s = score(rk, "baseline")
        sweep.append(
            {
                "k": k,
                **{x: s[x] for x in ("correct", "total", "false_clears", "false_blocks", "refusals_caught")},
            }
        )

    report = {
        "split": args.split,
        "cases": len(rows),
        "mandate": score(rows, "mandate"),
        "baseline_vector_rag": score(rows, "baseline"),
        "baseline_k": baseline.k,
        "baseline_k_sweep": sweep,
        "telemetry": {
            "api_spend_usd": 0.0,
            "model_tokens": 0,
            "note": "Latency depends on the machine, so it is written to results/timing_<split>.json "
            "(not committed). This file holds only results that should reproduce exactly.",
        },
        "rows": rows,
    }
    out = ROOT / "results" / f"eval_{args.split}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    timing = {
        "split": args.split,
        "median_latency_ms": round(statistics.median(latencies), 2),
        "p95_latency_ms": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2),
        "machine_dependent": True,
    }
    (ROOT / "results" / f"timing_{args.split}.json").write_text(json.dumps(timing, indent=2) + "\n")

    for name in ("mandate", "baseline_vector_rag"):
        s = report[name]
        print(
            f"{name:20} {s['correct']}/{s['total']} correct  false clears {s['false_clears']}  "
            f"false blocks {s['false_blocks']}  refusals {s['refusals_caught']}/"
            f"{s['refusals_expected']}  misses {s['misses']}"
        )
    for row in sweep:
        print(
            f"  baseline k={row['k']:>2}: {row['correct']}/{row['total']}  "
            f"false clears {row['false_clears']}  false blocks {row['false_blocks']}"
        )
    print(
        f"latency median {timing['median_latency_ms']} ms, p95 {timing['p95_latency_ms']} ms, $0 "
        "(this machine; not committed)"
    )
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
