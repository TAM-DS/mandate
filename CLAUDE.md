# Mandate: instructions for Claude Code

Mandate clears ad placements during live broadcasts against contracts, regional rules,
caps and brand-safety clauses. Read `README.md` and `docs/decisions.md` before changing
behaviour.

## The invariant

**The model can propose. The system decides what is authorized.**

- Decisions come from check statuses only. `gate.py` never sees similarity scores and
  never imports the vector store. `tests/test_invariants.py` enforces it.
- Refuse on missing or conflicting evidence, never on a similarity threshold. Every
  refusal names its reason.
- A FAIL outranks MISSING or CONFLICT.
- No network access in `src/`. No model calls inside a decision. $0 per decision.
- Exactly three MCP tools (`server.TOOL_NAMES`). Only `clear_placement` writes, and only
  a receipt and its integrity checkpoint.
- Receipts hold ids and statuses, never contract or transcript text.
- All graph access stays in `graph_path.py` (Ladybug, pinned; Kuzu is archived).
- Everything in `data/` is fictional. Never add a rule that describes a real law.

## Evaluation rules

- Labels are written before a run and never changed after one. Misses stay in the score.
- `results/*.json` is written only by `scripts/run_eval.py`. Committed results hold only
  values that reproduce exactly; machine-dependent timing goes to `results/timing_*.json`
  (gitignored). After a run, `git status` should be clean.
- Any change to cases, the world or the baseline is logged in `docs/eval-log.md` with its
  reason, and the README numbers are updated to match `results/eval_all.json`.
- `eval/known_limits.yaml` retains historical failures. Keep their labels and log any fixes.

## Commands

```bash
pip install -e ".[dev]"
pytest -q
ruff check . && ruff format --check .
python scripts/run_eval.py --split all      # dev | heldout | all | limits
mandate-mcp                                  # MCP server over stdio
```
