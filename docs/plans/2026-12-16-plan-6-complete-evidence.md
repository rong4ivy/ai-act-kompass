# Plan 6: Complete Legal Evidence — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Close the two retrieval failure patterns found on the Plan 5 test split — definitions
(Art. 3) and answers spread over the points of one legal list — and confirm the result once on a
newly frozen test set.

**Architecture:** (A) a definition lookup: for clear definition questions only, a stemmed DE/EN
term dictionary built from Art. 3 adds the matching definition (`via="definition"`). (C) list
completion: a search hit that is a list introduction or one of its points brings in the whole
legal list — the introduction and all its points, each keeping its own ID (`via="list"`). (D) a
compact prompt: a unit whose ancestor is already in the context is sent with its own text only;
search keeps the rich `index_text`. The context budget counts the compact size.

**Spec:** Rong's decision of 16 Dec 2026 (conversation): start with A, then C and D together;
tightened rules below; dev-only development; one run on a new frozen set; fine-tuning deferred.

## Global Constraints

- Commits: author Rong Wang, no Claude attribution.
- Development and every decision on **dev** only. The Plan 5 test split is not used to tune; it
  stays as reported. The new test set (round 2) is written before any of its results is seen,
  verified by Rong, frozen, run once.
- Decision rule (fixed now): adopt a change if dev evidence coverage rises by >= 3 points, no
  language drops by > 2 points, and mean context size grows by < 25 %.
- Retrieval evaluation only (no paid model calls) until the final confirmation.
- Expected effects are hypotheses; reports state measured numbers only.

## Rules (tightened by Rong)

- **A — trigger:** only clear definition questions: DE `was (ist|sind|bedeutet|versteht man unter)`,
  `wer (ist|gilt als)`, `definition`, `begriff`; EN `what (is|are|does .* mean)`, `who (is|counts
  as)`, `define`, `definition of`, `meaning of`. A question that only mentions "Anbieter" while
  asking about obligations gets no definition.
- **A — matching:** term from the quoted start of each Art. 3 point (`‘provider’`, `„Anbieter“`,
  alternatives like `‘SME’`), in both languages; Snowball-stemmed, contiguous token match (so
  "KI-Modelle mit allgemeinem Verwendungszweck" matches the singular term). Longest match wins;
  at most 2 definitions.
- **C — which list:** the list a search hit belongs to: a unit whose text ends with ":" and has
  point children, with all its point descendants. Never Art. 3 as a whole (81 definitions) and
  never lists with more than 12 points. Only for search hits ranked 1–5.
- **D — compact prompt:** keep each unit's own ID; send a parent's text once, before its children;
  children carry only their own text. Quote verification still checks against `index_text`.

## Review Focus

1. Obligation question mentioning a defined term ("Welche Pflichten hat ein Anbieter?") → no definition added.
2. Plural/inflected term in the question ("Betreiber", "KI-Modelle mit allgemeinem Verwendungszweck") → definition found.
3. A hit inside Art. 3 (one definition) → not the whole of Art. 3.
4. Compact prompt with a child whose parent is not in context → child sent with full `index_text`.
5. A quote taken from the list introduction while citing a point → still verified.

---

### Task 1: Dev examples and per-type metrics
- Data: `eval/qa.jsonl` gains a field `type: "definition" | "list" | "other"` (default `other`)
  and `round: 1 | 2` (default 1). Round-1 items keep their split. New dev items: about 15
  definition and 15 list questions (DE/EN pairs), `split: "dev"` explicit — **written from the
  diagnosis of the test misses, never copying test questions**.
- `evaldata.split_of` honours an explicit `split`; `freeze_hashes` covers round 1 (unchanged hash)
  and round 2 separately.
- `evaluate.retrieval_metrics` reports coverage by `type`, mean compact context chars and p50/p95
  search latency.
- Tests: explicit split respected; round-1 hash unchanged; per-type coverage hand-computed.

### Task 2: A — definition lookup
- `kompass/definitions.py`: `build_terms(corpus) -> dict[str, list[tuple[tuple[str, ...], str]]]`
  (lang → stemmed term tokens → unit id), `is_definition_question(q: str) -> bool`,
  `lookup(q: str, lang, terms) -> list[str]`.
- `Retriever.search`: `via="definition"` right after search hits; expansion name `"definition"`
  in `RetrievalConfig.expansions`.
- Tests: Review Focus 1–2; "Wer gilt als Anbieter?" → `art-3-pt-3`; "What is an SME?" →
  `art-3-pt-14a`; non-definition question → nothing.
- Dev ablation: baseline vs +definition. Apply the decision rule.

### Task 3: C + D — complete lists and compact prompt
- `Retriever.search`: `via="list"` expansion per the rule; `Corpus.list_of(uid) -> str | None`.
- `qa.build_prompt` and `retrieve.budget` use `Corpus.prompt_text(uid, lang, included: set[str])`.
- Tests: Review Focus 3–5; Art. 53(1)(c) hit → 53(1) intro + (a)–(d) incl. (b)(i)/(ii); compact
  prompt contains the 53(1) introduction once.
- Dev ablation: +list, +compact, both; full-list coverage on `type == "list"`; context size;
  latency. Apply the decision rule.

### Task 4: New frozen test set and one confirmation run
- About 30 new round-2 items (definitions, lists, other), written before any run, `verified:
  false` → Rong verifies → freeze round 2.
- One retrieval run of the adopted configuration on round-2 test; result and the Plan 5 numbers
  side by side in `eval/REPORT.md`.

## Deferred
- Retriever fine-tuning on synthetic question–unit pairs: only after A/C/D are measured, so the
  source of any improvement stays attributable.
