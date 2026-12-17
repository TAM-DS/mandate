# Eval log

How the published numbers came to be, in order. Labels were never changed after a run.

## December 14, 2026

1. **Labels first.** 40 requests written by hand from the contracts and rules: 28 dev
   (`eval/cases_dev.yaml`), 12 held out (`eval/cases_heldout.yaml`). Expected decisions:
   17 CLEAR, 16 BLOCK, 7 REFUSE.
2. **First dev run.** Mandate 28/28. RAG baseline (k = 5) 17/28.
3. **Baseline fairness fix, before the held-out run.** Inspecting the baseline's errors
   showed two false blocks caused by information it had never been given: which parent
   company owns each brand. Mandate's graph has that; the baseline's corpus didn't. Added
   one "X is a brand of Y" passage per brand. Dev: still 17/28, but the errors changed
   (one false block fixed; one rule now pushed out of the top 5 by the extra passages).
4. **Depth sweep added**, so the comparison doesn't rest on one choice of k:
   k = 3, 5, 10, 20, 40.
5. **Held-out, run once.** Mandate 12/12. Baseline 7/12 at k = 5.
6. **Known limit added after scoring.** A new slot (E4-S3) whose segment describes a
   scuffle without any of the violence words. Both systems clear it: a false clear,
   expected. It lives in `eval/known_limits.yaml`, outside the 40, and adding it changed
   no score. `tests/test_eval.py` fails if it silently starts passing.

Final, all 40: Mandate 40/40, 0 false clears, 7/7 refusals. Baseline (k = 5) 24/40,
14 false clears, 0/7 refusals; at k = 40, 30/40 with 4 false clears.

**What the perfect score does and doesn't mean.** One person wrote the world, the labels
and the engine, so 40/40 shows the engine applies its rules as designed. The finding that
should transfer is the gap: plain retrieval misses multi-hop facts and can't refuse.

## December 14, 2026: timing moved out of the results files

Re-running the eval on a second machine (an Apple Silicon laptop) reproduced every score
and every decision exactly, but `git status` showed the results files as changed: they
also held latency, which depends on the machine (4.5 ms median there, about 20 ms on the
build machine). Latency now goes to `results/timing_<split>.json`, which is not committed,
so `results/eval_<split>.json` holds only what should reproduce exactly, and a clean
`git status` after a run is itself the reproducibility check. No score changed.


## December 17, 2026

The original case `k01` exposed a false clear for the Bloom Group violence clause.
The shared transcript matcher now recognizes forms of “scuffle” and “shove” as
whole words. The case ID, input, transcript and expected BLOCK are unchanged.
Its explanation now describes the historical miss. It remains separate from the
40 scored requests because it informed the change. The test now checks that the
brand-safety check blocks it.

Mandate blocks `k01`. The vector baseline still clears it at k = 3, 5 and 10,
and now blocks it at k = 20 and 40. The dev, held-out and combined result files
reproduce byte for byte. These reruns are regression checks on existing labels.
