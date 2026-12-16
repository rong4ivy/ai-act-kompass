# Plan 5: Evidence-Checked Answers and a Frozen Evaluation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every shown claim is backed by a quoted source passage, the risk report never hides an
unfinished check, and the system's quality is measured on a frozen, leakage-free evaluation set.

**Architecture:** The Q&A prompt switches from one free-text answer to a list of claims, each with
citations and a verbatim quote; claims whose quote is not found in a cited source are dropped
(partial answers allowed). The risk report gains an `incomplete` list. Retrieval gets fixes found by
two external reviews (date triggers, explicit article references, unique dense candidates, no E5
truncation) and a `RetrievalConfig` for ablations. A new `kompass.evaluate` module computes
retrieval, answer, risk and run metrics on dev/test splits that are grouped and hash-frozen.

**Tech Stack:** existing (Python 3.13, FastAPI, bm25s, sentence-transformers e5-small, Mistral EU,
LangGraph, vanilla JS). Judge model for claim support: `mistral-large-2512` (EU endpoint).

**Spec:** `docs/specs/2026-12-12-ai-act-assistant-design.md` plus the two reviews of 16 Dec 2026
(summarised in the conversation; their accepted points are the requirements below).

## Global Constraints

- Commits: author `Rong Wang <rong.wang@uni-tuebingen.de>`, **no** `Co-Authored-By` or other Claude attribution lines.
- Tests stay hermetic: no test calls Mistral (autouse `_no_real_key` fixture); LLMs are fakes.
- Production model pinned: `mistral-small-2603` (no `-latest` in code paths that serve users or produce reported numbers).
- Answer language rule, abstain texts, citation display and all existing endpoints stay backward compatible for the web page.
- Evaluation spend: every LLM-based eval run prints its estimated cost before starting and needs `--yes`; Rong raises the Mistral monthly limit (currently €2) before Task 8.
- The test split is run **once** per final configuration; decisions use the dev split only.
- Gold labels are drafts until Rong marks them verified (`"verified": true` per item); reported test numbers use verified items only.

## Review Focus

1. A quote that differs from the source only in whitespace, quote marks, hyphenation or case must still match (normalisation), otherwise correct claims get dropped.
2. Model output in the old shape (`answer` string), with `claims` missing, not a list, or claims lacking fields → abstain cleanly, never crash or show unvalidated text.
3. German-style explicit references in questions ("Art. 5 Abs. 1 lit. f", "Anhang III Nr. 4") must reach the explicit-reference path, like English ones.
4. A check skipped because an earlier check decided the case (high_risk after `prohibited`) must **not** be reported as incomplete.
5. The web page must render answers that have `partial: true` and answers without the new fields (cached/old responses).

---

### Task 1: Claim-level answers with quote verification

**Files:**
- Modify: `src/kompass/qa.py` (prompt `SYSTEM`, `_generate`), `src/kompass/models.py` (`Answer`), `src/kompass/llm.py` (default model)
- Modify: `src/kompass/web/app.js`, `src/kompass/web/i18n.js`, `src/kompass/web/answer.js`
- Test: `tests/test_qa.py`, `tests/js/answer.test.mjs`

**Interfaces:**
- Produces: `Claim(BaseModel): text: str; citations: list[str]; quote: str` in `models.py`;
  `Answer` gains `claims: list[Claim] = []`, `partial: bool = False`, `dropped_claims: int = 0`;
  `Answer.text` stays = claims joined by `" "`, each claim followed by ` [id]` markers (old frontend path keeps working);
  `qa.normalise(s: str) -> str`; `qa.quote_found(quote: str, sources: list[str]) -> bool`.
- Prompt output shape: `{"claims": [{"text": str, "citations": [unit-id], "quote": str}], "unsupported": bool}`. Rule text: "quote = a verbatim excerpt (at least 5 words) from one cited source that supports the claim".

- [ ] **Step 1: Write the failing tests** in `tests/test_qa.py` (FakeLLM returns the given dict):
  - `test_fabricated_claims_are_dropped`: three claims; claim 1 cites a retrieved unit with a quote present in its text; claim 2 cites a retrieved unit with an invented quote; claim 3 cites `art-999`. Assert `a.claims == [claim 1]`, `a.partial is True`, `a.dropped_claims == 2`, claim 2/3 text not in `a.text`.
  - `test_all_claims_unsupported_abstains`: every quote invented → `a.abstained is True`, `a.text == ABSTAIN["de"]`.
  - `test_quote_matches_despite_formatting`: source "providers shall ensure that AI systems" ; quote "Providers  shall ensure that\nAI systems" and with typographic quotes/soft hyphen → kept (Review Focus 1).
  - `test_old_or_malformed_shape_abstains`: parametrize over `{"answer": "x", "citations": [...]}`, `{"claims": "x"}`, `{"claims": [{"text": 1}]}`, `{}` → assert no exception, `a.abstained is True`, and `a.text == ABSTAIN[lang]` (Review Focus 2).
  - `test_quote_too_short_is_dropped`: quote of 3 words → dropped.
  - `test_text_keeps_marker_format`: one valid claim → `a.text == f"{claim} [art-50-1]"`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_qa.py -q` — Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** `normalise`: NFKC, lower-case, remove soft hyphens (U+00AD), map ‹›“”„«»'’ to plain or remove quotes, collapse whitespace. `quote_found`: normalised quote (≥ 5 words) is a substring of the normalised `index_text` of at least one of the claim's valid citations in the answer language. A claim survives only with ≥ 1 valid citation (retrieved ∧ exists) **and** a found quote; its citations are reduced to the valid ones. Zero surviving claims or `unsupported is True` → fallback (abstain). Log `dropped_claims` in `meta`. Default model in `MistralLLM` → `"mistral-small-2603"`.
- [ ] **Step 4: Frontend.** If `partial`, show below the answer the i18n note `partialNote`: DE "Einige Aussagen wurden weggelassen, weil sie sich nicht mit den Quellen belegen ließen." / EN "Some statements were left out because the sources did not support them." Missing `partial` = false (Review Focus 5). JS test `partial note shown only when partial` via the pure helper `answerNotes(answer, lang) -> string[]` in `answer.js`.
- [ ] **Step 5: Run** `.venv/bin/pytest -q && npm test` — Expected: all pass (update older qa tests to the claims shape where they built `{"answer": ...}` fakes).
- [ ] **Step 6: Live check** `kompass ask "Muss mein Chatbot offenlegen, dass er eine KI ist?"` — Expected: an answer citing Art. 50(1), no error.
- [ ] **Step 7: Commit** `feat(qa): claim-level answers, each verified by a quoted source passage`.

### Task 2: Risk report never hides an unfinished check

**Files:**
- Modify: `src/kompass/risk/legal.py` (new function), `src/kompass/risk/models.py` (`Report.incomplete`), `src/kompass/risk/graph.py` (`compile_report`), `src/kompass/web/app.js`, `src/kompass/web/i18n.js`
- Test: `tests/test_risk_legal.py`, `tests/test_risk_graph.py`

**Interfaces:**
- Produces: `legal.incomplete_checks(checks: dict[str, CheckResult], category: str) -> list[str]`; `Report.incomplete: list[str] = []`.

- [ ] **Step 1: Failing tests** in `tests/test_risk_legal.py`:
  - `test_unclear_prohibited_is_not_hidden_by_high_risk`: scope in_scope, prohibited unclear, high_risk high_risk → `category_of == "high_risk"` and `incomplete_checks(...) == ["prohibited"]`.
  - `test_every_verdict_combination_discloses_uncertainty`: enumerate all scope × prohibited × high_risk × transparency verdicts (3·3·4·3 = 108; transparency verdicts `applicable/not_applicable/unclear`); assert: whenever a non-skipped check is `unclear` or high_risk is `derogation_possible`, either `category == "unclear"` or that check is in `incomplete`; and `category == "minimal"` never co-occurs with any `unclear`.
  - `test_short_circuit_skip_is_not_incomplete`: prohibited=prohibited, high_risk & transparency `skipped=True` → `incomplete == []` (Review Focus 4).
- [ ] **Step 2: Run** — Expected: FAIL (`incomplete_checks` missing).
- [ ] **Step 3: Implement** `incomplete_checks`: if `category == "unclear"` return `[]` (the category already says it); else the names, in `CHECKS` order, of checks that are not skipped and whose verdict is `unclear` (high_risk `derogation_possible` counts as unclear). `compile_report` sets `incomplete`. Frontend: when non-empty, a warning line under the category — DE "Achtung: Folgende Prüfungen sind nicht abgeschlossen: {list}. Das Ergebnis kann sich ändern." / EN "Note: these checks are not complete: {list}. The result may change." using the existing check names from i18n.
- [ ] **Step 4: Run** `.venv/bin/pytest -q && npm test` — Expected: pass.
- [ ] **Step 5: Commit** `fix(risk): report unfinished checks instead of masking them`.

### Task 3: Retrieval fixes from the reviews

**Files:**
- Modify: `src/kompass/retrieve.py`, `src/kompass/dense.py`, `src/kompass/models.py` (`Hit.via` gains `"explicit"`)
- Test: `tests/test_retrieve.py`, `tests/test_dense.py` (create if absent)

**Interfaces:**
- Produces: `DATE_QUERY` (extended), `retrieve.explicit_refs(query: str, lang: str, corpus: Corpus) -> list[str]`, `dense.windows(text: str, count, limit: int = 480) -> list[str]`, `Embedder.count_tokens(text: str) -> int`.

- [ ] **Step 1: Failing tests:**
  - `test_date_query_covers_common_phrasings`: parametrize — must match: "Ab welchem Datum gilt Art. 50?", "Wann tritt die Verordnung in Kraft?", "Seit wann ist die KI-Verordnung in Kraft?", "By when must providers comply?", "When does it take effect?", "Is it already in force?", "Gilt die Pflicht schon jetzt?"; must not match: "Is a chatbot high-risk?", "Was ist ein KI-System?".
  - `test_explicit_reference_is_retrieved`: corpus fixture with `art-5-1-f`; queries "Was verlangt Art. 5 Abs. 1 lit. f?" and "What does Article 5(1)(f) prohibit?" → `art-5-1-f` in hits with `via == "explicit"` even when BM25/dense fakes return other units (Review Focus 3).
  - `test_dense_candidates_are_unique_units`: fake dense returning both languages per unit → the dense ranking passed to RRF has `CANDIDATES` distinct IDs when the corpus has enough.
  - `test_long_passage_is_embedded_in_windows` (`tests/test_dense.py`): fake embedder whose `count_tokens` = word count; a 1,000-word passage with limit 480 → ≥ 3 windows, each ≤ 480 "tokens", each starting with the breadcrumb; `DenseIndex.build` stores one row per window with the same key; search returns the unit once.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `DATE_QUERY`: add `ab welchem datum|seit wann|in kraft|inkrafttreten|by when|take effect|takes effect|in force|effective|schon jetzt|already apply|already in force|übergang\w*`.
  - `explicit_refs`: run `refs.extract_refs(query, lang, None)` (absolute references only), `corpus.resolve` each; add each resolved unit and its text-bearing descendants (via `_subtree`), capped at `MAX_EXPLICIT = 8`, as `via="explicit"`, placed right after the search hits.
  - Dense: query `2 * CANDIDATES` rows, keep the first occurrence per ID until `CANDIDATES` unique.
  - Windows: split `index_text` at sentence ends (`. `, `; `) into windows of ≤ `limit` tokens; every window after the first is prefixed with the breadcrumb. `E5Embedder.count_tokens` uses `self.model.tokenizer`. Rebuild indexes (`kompass index`).
- [ ] **Step 4: Run** `.venv/bin/pytest -q`; then `kompass index && kompass eval-seed --no-rerank` — Expected: tests pass; seed recall@8 ≥ 0.750 (regression check only; record the numbers in the ledger).
- [ ] **Step 5: Commit** `fix(retrieve): date phrasings, explicit references, unique dense candidates, no E5 truncation`.

### Task 4: Retrieval configuration for ablations, with a context budget

**Files:**
- Modify: `src/kompass/retrieve.py`, `src/kompass/qa.py` (`build_prompt` uses the budget)
- Test: `tests/test_retrieve.py`, `tests/test_qa.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) RetrievalConfig: recital_weight: float = 1.0; routing: Literal["all", "own"] = "all"; expansions: frozenset[str] = frozenset({"rule", "explicit", "sibling", "ref"}); rerank: bool = False; context_chars: int = 12000`; `Retriever(..., config: RetrievalConfig = RetrievalConfig())`; `retrieve.rrf(rankings, c=60, weight: Callable[[str], float] = lambda _: 1.0)`; `retrieve.budget(hits: list[Hit], corpus, lang, chars: int) -> list[Hit]`.

- [ ] **Step 1: Failing tests:**
  - `test_recital_weight_demotes_recitals`: two rankings where `recital-12` ranks first and `art-3-pt-1` second; with `recital_weight=0.5`, `art-3-pt-1` is first.
  - `test_routing_own_uses_question_language_bm25_only`: with `routing="own"` and lang "de", the EN BM25 fake is never called.
  - `test_expansions_can_be_switched_off`: config with `expansions=frozenset()` → all hits `via == "search"`.
  - `test_budget_keeps_order_and_cuts_at_chars`: hits whose `index_text` sum exceeds the budget → prefix of hits kept in order (search before expansions), total ≤ chars, at least one hit always kept.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; `qa.answer_stream` and `risk.nodes.check_context` apply `budget` with `config.context_chars`. Defaults reproduce today's behaviour except the budget.
- [ ] **Step 4: Run** `.venv/bin/pytest -q` — Expected: pass.
- [ ] **Step 5: Commit** `feat(retrieve): configurable retrieval for ablations, with a context budget`.

### Task 5: Corpus provenance: record DE/EN amendment conflicts

**Files:**
- Modify: `src/kompass/corpus.py` (`build`), `src/kompass/cli.py` (`build` writes the file)
- Test: `tests/test_corpus.py`

**Interfaces:**
- Produces: `Corpus.build(raw_dir) -> Corpus` with attribute `amended_conflicts: list[dict]` (`{"id", "en", "de"}`); `data/corpus/amended_conflicts.json` written by `kompass build`.

- [ ] **Step 1: Failing test** `test_amendment_conflicts_are_recorded`: consolidated fixtures where the DE copy of one unit lacks its marker → `corpus.amended_conflicts == [{"id": uid, "en": "replaced", "de": None}]`, units still use EN.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement**; `data/README.md` mentions the file. **Step 4: Run** `kompass fetch && kompass build` (network) and check the file lists the 2 known conflicts; `.venv/bin/pytest -q` passes.
- [ ] **Step 5: Commit** `feat(corpus): record DE/EN amendment-marker conflicts instead of hiding them`.

### Task 6: Evaluation data: schema, grouped dev/test split, freeze

**Files:**
- Create: `eval/qa.jsonl`, `eval/risk.jsonl`, `eval/split.py`, `eval/FROZEN.sha256`, `src/kompass/evaldata.py`
- Modify: `eval/README.md`
- Test: `tests/test_evaldata.py`

**Interfaces:**
- Produces: `evaldata.load_qa(path) -> list[QAItem]`, `evaldata.load_risk(path) -> list[RiskItem]`, `evaldata.split_of(group: str) -> Literal["dev", "test"]` (sha256(group) mod 10 < 4 → "test"), `evaldata.select(items, split, verified_only: bool)`.
- `QAItem`: `id, group, lang, question, kind: Literal["answerable","unanswerable","adversarial"], evidence: list[list[str]]` (alternative sufficient evidence sets; empty for unanswerable), `key_points: list[str]`, `source: Literal["seed","new"]`, `verified: bool`.
- `RiskItem`: `id, group, lang, description, answers: list[{"q","a"}]`, `variant: Literal["full","partial","unknown","contradictory"]`, `gold_category`, `acceptable: list[str]` (other defensible categories, may be empty), `key_provisions: list[str]`, `source`, `verified`.

- [ ] **Step 1: Failing tests:** `test_items_validate` (all lines parse; every evidence ID exists in the corpus; risk categories valid); `test_groups_never_cross_splits`; `test_seed_items_are_dev_only` (items with `source == "seed"` are forced to dev: they shaped the rules); `test_test_split_is_frozen` (sha256 of the canonical JSON of test items equals `eval/FROZEN.sha256`).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Draft the data.** About 100 Q&A items (≈ 70 answerable incl. date, definition, obligation, exception and cross-reference questions; ≈ 15 unanswerable/out-of-scope; ≈ 15 adversarial: prompt injection in the question, false premises, outdated pre-Omnibus dates) — DE and EN paraphrases of one question share a `group`. About 40 risk scenarios incl. the 4 `variant`s for several base scenarios (same `group`). Migrate the 12 + 8 seed items with `source: "seed"`. All `verified: false`. Evidence sets are drafted from the corpus text, not from system output.
- [ ] **Step 4: Implement** `evaldata.py`, write `FROZEN.sha256` with `python eval/split.py --freeze`. **Run** tests — pass.
- [ ] **Step 5: Commit** `eval: grouped dev/test evaluation set (draft labels) with frozen test split`.
- [ ] **Step 6: STOP for Rong:** Rong reviews and sets `verified: true` item by item (a checklist view: `python eval/split.py --review` prints each item with its evidence texts). Re-freeze after edits. Tasks 7 (retrieval-only) may proceed on draft labels; Task 8 waits.

### Task 7: Metrics, runner and retrieval ablations

**Files:**
- Create: `src/kompass/evaluate.py`
- Modify: `src/kompass/cli.py` (`eval` command; keep `eval-seed`/`eval-risk-seed` as thin wrappers or remove with their tests)
- Test: `tests/test_evaluate.py`

**Interfaces:**
- Produces: `evaluate.retrieval_metrics(items, retriever) -> dict` (first-stage `recall@8`, `mrr`; final-context `evidence_coverage` = share of items where some evidence set ⊆ budgeted context IDs; per-language split), `evaluate.answer_metrics(items, answer_fn, judge, repeat) -> dict`, `evaluate.risk_metrics(items, runner, repeat) -> dict`, `evaluate.wilson(k, n) -> tuple[float, float]`, `evaluate.group_bootstrap(values_by_group, stat, n=2000, seed=0) -> tuple[float, float]`.
- CLI: `kompass eval {retrieval|qa|risk} --split dev|test --config NAME [--repeat 3] [--yes] --out eval/results/<date>-<part>-<config>-<split>.json`; named configs live in `evaluate.CONFIGS`.

- [ ] **Step 1: Failing tests** with fakes: recall/MRR on a hand-computed example; evidence coverage with alternative sets (either set suffices); `wilson(7, 8)` ≈ (0.53, 0.98) to 2 decimals; group bootstrap is deterministic with a seed; answer metrics definitions (below) on a fake answer function and fake judge; risk metrics: `dangerous_rate` counts gold `prohibited` predicted anything but prohibited/unclear, and gold `high_risk` predicted `minimal`/`transparency`/`out_of_scope`; `acceptable` categories count as correct; `unclear` rate reported separately; cost estimate printed and run refused without `--yes`.
- Answer metric definitions: `answer_rate` (answerable items not abstained), `abstain_correct` (unanswerable + adversarial-false-premise items abstained or explicitly refuted), `claim_support_rate` (judge says the quoted source supports the claim), `unsupported_claim_rate` = 1 − support among shown claims, `evidence_hit` (shown citations intersect an evidence set), latency p50/p95, € per request.
- Judge: `mistral-large-2512`, prompt "Does the passage support the claim? Answer JSON {"label": "supported"|"partial"|"not_supported"}", temperature 0; it is a detector, not proof — Rong hand-checks a random 30 claims and the report states judge–Rong agreement.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — pass.
- [ ] **Step 5: Ablations (dev split, retrieval only, €0):** configs `baseline` (Task 3 defaults), `no_expansions`, each expansion off singly, `recital_0.5`, `recital_0.75`, `routing_own`, `rerank`. Same `context_chars` for all. Decision rule fixed in advance: adopt a change if dev `evidence_coverage` rises ≥ 3 points and no language drops > 2 points; DE vs EN gap > 10 points triggers an optional German compound-splitting experiment (otherwise skipped, noted). Record the table in `eval/README.md`; set the production default config accordingly.
- [ ] **Step 6: Commit** `eval: metrics with confidence intervals, CLI runner and retrieval ablations`.

### Task 8: Full evaluation on the frozen test split (needs Rong)

**Preconditions:** Task 6 Step 6 done (verified items); Rong has raised the Mistral monthly limit to cover the printed estimate.

- [ ] **Step 1:** `kompass eval retrieval --split test --config <chosen>`; `kompass eval qa --split test --repeat 3 --yes`; `kompass eval risk --split test --repeat 3 --yes`.
- [ ] **Step 2:** Rong hand-checks 30 random shown claims; record agreement with the judge.
- [ ] **Step 3:** Write `eval/REPORT.md`: setup and versions (model, prompt hash, corpus version, index build), every metric with 95 % intervals, risk confusion matrix with dangerous errors highlighted, variance across repeats, cost and latency, limitations (sample size cannot show rare severe errors are rare; judge is not proof; consolidated text not legally binding). README links it with three headline numbers.
- [ ] **Step 4: Commit** `eval: results on the frozen test split`.

### Task 9: Wrap-up and deploy

**Files:** `src/kompass/cli.py` (comment + test that `serve` runs one process), `README.md`, `docs/deploy.md`, the learning guide outside the repo.

- [ ] **Step 1:** Test `test_serve_runs_a_single_process` (uvicorn called without `workers`); comment why (in-memory limits). Note in `docs/deploy.md`: the spend cap is a soft cap under concurrency; the Mistral console limit is the hard stop.
- [ ] **Step 2:** `.venv/bin/ruff check . && .venv/bin/pytest -q && npm test`; deploy with `deploy/cloudrun.sh`; live checks: one DE question (claims + citations), one risk check with an unfinished check shown.
- [ ] **Step 3:** Update the learning guide (`../AI_Act_Kompass_技术讲解.md`) sections 4, 8 and 9 to the new behaviour and numbers.
- [ ] **Step 4: Commit** `docs: plan 5 results and deployment notes`; push.

---

## Deferred (with reasons)

- Per-fact provenance (which user sentence supports each fact) and rule checks for "unknown"/contradictory follow-up answers: measured first via the `variant` scenarios in Task 8; built only if they show confident wrong categories.
- Budget reservation before each LLM call: single instance + €0.0002 per request + Mistral hard limit make overshoot negligible.
- Content hashes and multiple date types per unit; de-duplicating repeated parent text in context; recording `resolve()` fallbacks: no measured problem yet.
- GraphRAG: parent/child and reference edges already cover this round.
