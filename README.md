# Mandate

**Can this ad run in the next live break?** Fizzle Cola has booked 950,000 of its one million impressions. A request for 50,000 can clear. One more impression blocks the spot. If a required transcript is missing, ad ops needs a decision they can escalate.

Mandate checks live broadcast ads against contracts, regional rules, sponsor caps and brand-safety clauses. It combines DuckDB, a Ladybug graph and local TF-IDF search. Five deterministic checks produce **CLEAR**, **BLOCK** or **REFUSE**, with reasons and an auditable receipt. Three MCP tools run locally with no model or API calls.

> The model can propose. The system decides what is authorized.

[Run the demo](#quick-start) · [See the evidence](#results) · [Review failure handling](#build-for-the-1) · [CI results](https://github.com/TAM-DS/mandate/actions/workflows/ci.yml)

Built with Claude Code. All brands, places, events, contracts and rules are fictional. This reference implementation does not provide legal advice or describe a broadcaster's internal systems.

---

## The question

*"Can this sponsor's ad run in this slot, in this market?"*

Before a spot airs, legal, finance and ad ops have to know three things, and the answers live in different places:

| They need to know | Where the answer lives | Why plain search struggles |
| --- | --- | --- |
| Does a rival hold **category exclusivity** here? | Contracts that name a *region*, not the city the match is in, and a *parent company*, not the brand | The answer is two or three hops away from the words in the question |
| Does a **regional rule** forbid it at this time? | A rules table, where a rule on a region binds every country inside it | Times and bans are exact facts, not things to be "similar" to |
| Does the **adjacent segment** break a brand-safety clause? | Clause text in contracts, and the transcript of the segment before the break | You need the clause *and* the segment, and the segment may not have been delivered |

## Results

The original evaluation used 40 hand-labeled requests. The first 28 informed development. The remaining 12 were held back until the engine was frozen. CI now replays all 40 as regression tests. The baseline is plain vector-only RAG over **the same facts written as text** (contracts, rules, caps, brand ownership, where each event is, which territory contains which, every transcript), with a generous reader that parses times and numbers exactly.

| All 40 requests | Mandate | Vector-only RAG (k = 5) |
| --- | --- | --- |
| Correct | **40 / 40** | 24 / 40 |
| **False clears** (ran when it should have been blocked or escalated) | **0** | **14** |
| False blocks | 0 | 1 |
| Refusals when evidence was missing or conflicting | **7 / 7** | 0 / 7 |
| Held-out only | 12 / 12 | 7 / 12 |
| Median decision time · API spend | about 5–20 ms, depending on the machine · $0 | n/a · $0 |

**False clears are the number that matters.** A spot that runs when it shouldn't is the error that costs money and relationships. The baseline's 14: 8 placements it should have blocked, plus 6 it should have escalated. Plain RAG has no way to say "I can't confirm this," so every missing or conflicting fact became a CLEAR.

**More retrieval narrows the gap but doesn't close it.** So no one has to take k = 5 on trust, the baseline was run at every depth:

| Passages read (k) | 3 | 5 | 10 | 20 | 40 (half the corpus) |
| --- | --- | --- | --- | --- | --- |
| Correct | 22 | 24 | 26 | 29 | 30 |
| False clears | 17 | 14 | 8 | 5 | 4 |

Even reading half of everything, RAG can't refuse. The 7 cases that need a human can't be answered correctly by a system that always answers.

**A false clear we caught after scoring.** In [case k01](eval/known_limits.yaml), a scuffle breaks out and a steward is shoved. The original matcher missed both words and cleared the spot despite [Bloom’s contract](data/contracts/C-104.md). Mandate now identifies both actions and blocks the spot. The [regression result](results/eval_limits.json) stays separate from the 40. Both systems use the revised vocabulary. At k = 5 the baseline still misses the case.

The vocabulary remains finite. For example, “a player strikes a steward” can still escape the matcher. Unfamiliar wording needs human review before real-world use.

Results: [`results/eval_all.json`](results/eval_all.json) · [dev](results/eval_dev.json) · [held-out](results/eval_heldout.json) · [known limits](results/eval_limits.json) · how the numbers came to be: [`docs/eval-log.md`](docs/eval-log.md)

## How it works

```mermaid
flowchart LR
    A[Coding agent<br/>Claude, any MCP client] -->|brand, slot, impressions| R[Router<br/>deterministic]
    R --> G[(Graph<br/>Ladybug · Cypher)]
    R --> S[(SQL<br/>DuckDB)]
    R --> V[(Vector<br/>local TF-IDF)]
    G --> C[Five checks]
    S --> C
    V --> C
    C --> GATE{Gate}
    GATE -->|every check passed| CLEAR
    GATE -->|a check failed| BLOCK
    GATE -->|evidence missing or in conflict| REFUSE
    GATE --> L[(Hash-chained<br/>receipt)]
```

**One question per store, chosen by rule, not by a model.** The same request always takes the same route, and the receipt says which store answered what.

| Check | Route | Why there |
| --- | --- | --- |
| Is this jurisdiction's ruleset reviewed? | graph → SQL | Walk city → country, then an exact lookup |
| Does a regional rule forbid it? | graph → SQL | A rule on a region binds everything inside it |
| Does someone else hold exclusivity? | graph (Cypher) | grant → territory → event, plus parent-company ownership: multi-hop by design |
| Is the sponsor's cap exceeded? | SQL | Arithmetic on exact numbers |
| Does brand safety forbid it? | vector → rules | Search finds the clause; deterministic matching decides what it forbids |

The exclusivity check, as it actually runs:

```cypher
MATCH (e:Event {id: $e})-[:HELD_IN]->(:Territory)-[:PART_OF*0..6]->(t:Territory)
      <-[:COVERS]-(g:Grant {category: $cat}), (p:Parent)-[:HOLDS]->(g)
WHERE g.status = 'current'
  AND (g.scope_event = e.id OR (g.scope_series <> '' AND g.scope_series = e.series))
RETURN g.contract, g.version, p.id, t.id
```

**The gate refuses on evidence, not on similarity.** Retrieval similarity scores aren't calibrated probabilities, so a threshold on them can't be defended to a risk team. Mandate refuses when something a check *needs* doesn't exist or two sources disagree, and says which:

- no reviewed ruleset for the jurisdiction ("no ruleset is not the same as no restrictions")
- a contract with two current versions naming different holders
- a brand-safety clause that requires checking the adjacent segment, and no transcript for it

A failed check outranks a refusal: if a rule forbids the spot, it's blocked, whatever the missing evidence would have said.

**Every MCP decision leaves a receipt.** Receipts record the request, decision, check statuses, timing and evidence references such as `contract:C-101-v1` and `segment:E4-G2`. Source contracts and transcripts stay out of the ledger. Each entry links to the previous hash. A separate checkpoint records the expected count and final hash.

An example. Ace Sportsbook, a betting brand, wants the 21:30 break in the Gulf Champions Cup Final in Qadira City:

```json
{
  "decision": "BLOCK",
  "reasons": ["Rule R-2: betting ads are banned in Region Gulf, which contains Qadira City."],
  "checks": [
    {"name": "jurisdiction", "status": "PASS",           "reason": "Qadira has a reviewed ruleset."},
    {"name": "regulatory",   "status": "FAIL",           "reason": "Rule R-2: betting ads are banned in Region Gulf, which contains Qadira City."},
    {"name": "exclusivity",  "status": "PASS",           "reason": "No betting exclusivity covers this event."},
    {"name": "cap",          "status": "NOT_APPLICABLE", "reason": "No impression cap is booked for this brand and event."},
    {"name": "brand_safety", "status": "NOT_APPLICABLE", "reason": "No brand-safety clause in Ace Gaming's contracts."}
  ]
}
```

The rule never mentions Qadira City. It names Region Gulf, two hops up. The graph makes that connection. The RAG baseline at k = 5 retrieved the first hop ("Qadira City is in Qadira") but neither the second ("Qadira is in Region Gulf") nor the rule itself, and **cleared the spot** (case `d08`).

## Quick start

With Python 3.11 or 3.12, run these commands from a clone on macOS or Linux.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
python scripts/smoke_mcp.py
```

The installed package includes the fictional world, seven contracts and 15 transcripts. The smoke test launches `mandate-mcp` over stdio in a temporary directory. It checks the cap boundary, a missing transcript, the historical false clear and a damaged receipt log. It leaves your own ledger untouched.

For development and evaluation, use the same environment.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/run_eval.py --split all
python scripts/run_eval.py --split limits
git diff --exit-code -- 'results/eval_*.json'
```

To use it from an MCP client, add the following configuration to `.mcp.json`. If the client runs outside the activated environment, replace `mandate-mcp` with the absolute path printed by `command -v mandate-mcp`.

```json
{ "mcpServers": { "mandate": { "command": "mandate-mcp" } } }
```

| Tool | Result | Writes |
| --- | --- | --- |
| `clear_placement(brand, slot, impressions)` | CLEAR, BLOCK or REFUSE with evidence and reasons | One receipt and its checkpoint |
| `get_receipt(receipt_id)` | A verified receipt | Nothing |
| `verify_receipts()` | Chain and checkpoint status, including the first detected problem | Nothing |

## Build for the 1%

Run `clear_placement` with the inputs below. Each request reads the same booking snapshot. A clearance does **not** reserve inventory. Omitted impressions default to zero for a policy check.

| Input or exception | Expected outcome | Why |
| --- | --- | --- |
| `fizzle-cola`, `E1-S1`, `50000` | CLEAR | Exactly 1,000,000 impressions |
| Same brand and slot, `50001` | BLOCK | One impression over the cap |
| Negative, fractional, boolean or text volume | Input error, no receipt | Invalid requests never reach the checks |
| `bloom-telecom`, `E2-S2`, `0` | REFUSE | A required transcript is missing |
| `lumencard`, `E5-S1`, `0` | REFUSE | Two current contract versions name different holders |
| `bloom-telecom`, `E4-S3`, `0` | BLOCK | The scuffle and shove violate clause C-104 |
| Delete the newest receipt | Verification fails | The checkpoint remembers the missing tail. Lookups and new clearances stop until recovery. |

Receipts default to `~/.mandate/receipts.jsonl`. Set `MANDATE_LEDGER` for a different path. Back up the ledger and its adjacent `.checkpoint.json` file together. **Upgrading from 0.1.0 with existing receipts?** Read the [recovery guide](docs/decisions.md#receipt-recovery) before restarting.

## Decisions

Full reasoning in [`docs/decisions.md`](docs/decisions.md).

- **Hybrid retrieval, not RAG alone.** Exact facts go to SQL, relationships to a graph, language to vectors.
- **Ladybug, not Kuzu.** Kuzu was archived on October 10, 2025. Mandate uses Ladybug (`real-ladybug`, pinned), the maintained community fork with the same Cypher, behind one small module so the engine can be swapped.
- **Local TF-IDF, not a hosted embedding model.** Offline, deterministic in CI, $0. The vector path only *finds* clauses, so a stronger embedding model would change recall, not decisions.
- **Deterministic theme matching for brand safety.** Every block traces to a named word in a transcript. The cost is the known limit above.
- **No model inside the decision.** The host agent turns a person's question into a structured request; Mandate decides.

## Limits

- **The world is fictional and small:** 12 brands, 8 events, 16 ad slots (one used only by the known-limits case), 7 contract documents, 4 rules. Real contracts are longer, messier and contradict each other in more ways than one.
- **One person wrote the world, the labels and the engine.** The held-out set was written up front and the labels reflect how the author reads the contracts. 40/40 shows the engine does what its rules say, not that the rules are complete. The comparison with the baseline is the meaningful result.
- **Brand safety matches words, not meaning.** See the known-limits case.
- **Times are local slot times.** No time zones, daylight saving, or broadcasts that air in several markets at once.
- **Contracts are pre-extracted.** Exclusivity grants live in `data/world.yaml`; Mandate doesn't parse them from contract PDFs.
- **Run one server process per ledger.** In-process calls are serialized. Anyone able to replace or remove both the ledger and its checkpoint can defeat verification. Keep an independent backup for recovery.

## Layout

```
data/          fictional world: world.yaml, contracts/, transcripts/
src/mandate/   engine, router, checks, gate, ledger, three stores, baseline, MCP server
eval/          dev, held-out and known-limits cases
scripts/       run_eval.py, smoke_mcp.py
results/       eval outputs
docs/          decisions, eval log
tests/         unit, invariant and published-score tests
```

## License

Apache 2.0
