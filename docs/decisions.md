# Decisions

## 1. Hybrid retrieval instead of RAG alone

Clearance mixes three kinds of fact. Caps and rule times are exact and belong in SQL.
Exclusivity is a chain of relationships (grant → territory → the city an event is in; brand
→ parent company) and belongs in a graph. Clause language is unstructured and belongs in
vector search. Sending each question to the store that answers it exactly is what lets the
gate trust the answers. The eval measures the alternative: vector-only RAG over the same
facts as text (see the README).

## 2. Routing by rule, not by a model

Five questions, five fixed routes (`router.py`). The same request always takes the same
path, the receipt records it, and there is nothing to prompt-inject. A model is useful
upstream, turning a person's question into `brand`, `slot` and `impressions`. That is the
host agent's job over MCP.

## 3. Refuse on evidence, not on similarity

Retrieval similarity is not a calibrated probability, so a threshold on it is arbitrary
and hard to defend to legal or a risk team. Mandate refuses when a check's required
evidence is missing (no reviewed ruleset, no transcript where a clause needs one) or in
conflict (two current versions of a contract naming different holders). Each refusal names
its reason. The vector store is not imported by the gate (`tests/test_invariants.py`).

## 4. A failed check outranks a refusal

If a rule or contract forbids a spot, it can't run whatever the missing evidence would have
said, so BLOCK wins over REFUSE. Refusals are reserved for cases where a person's judgement
could change the outcome.

## 5. Ladybug instead of Kuzu

Kuzu, the embedded Cypher graph database this design started from, was archived on
October 10, 2025 (final release 0.11.3; PyPI marks it archived). A new project shouldn't
take a dependency with no maintainer. Mandate uses Ladybug (`real-ladybug`), the community
fork that continues Kuzu's engine with the same Cypher and the same Python API, pinned to
0.15.3. All graph access sits in `graph_path.py`, so moving to another Cypher engine
touches one file. Dependency risk is an architecture decision, not a footnote.

## 6. Local TF-IDF for the vector path

Offline, deterministic in CI, no model download, $0. The vector path only *locates* a
brand-safety clause; what the clause forbids is decided by deterministic matching. A
stronger embedding model (for example `nomic-embed-text` through Ollama) would improve
recall on messier contracts without changing how decisions are made.

## 7. Deterministic theme matching for brand safety

Clauses and transcripts are matched against short, reviewable word lists (`themes.py`), so
every brand-safety block points to the words that caused it. The cost is recall: meaning
expressed in other words is missed. That miss is kept in the repo as a known-limits case.

## 8. Receipts hold ids, never text

The ledger records what was decided, from which evidence, by reference
(`contract:C-101-v1`, `segment:E4-G2`). Contract and transcript text stays in the source
systems. Each line carries the hash of the previous line, so tampering breaks verification.
