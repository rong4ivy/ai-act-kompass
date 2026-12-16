# Evaluation

## Evaluation set (Plan 5): `qa.jsonl`, `risk.jsonl`

| | Items | Groups | Contents |
|---|---|---|---|
| Q&A | 116 | 64 | 76 answerable (definitions, scope, prohibitions incl. the Omnibus ones, high-risk, obligations, dates, rights), 14 unanswerable (outside the act, nonexistent article), 14 adversarial (prompt injection, forged source tags, false premises, outdated pre-Omnibus dates, old article numbers, demands for guarantees), 12 seed |
| Risk | 40 | 24 | 12 single scenarios covering every category, 4 scenarios × 5 versions (DE, EN, partial facts, "don't know" answers, contradictory answers), 8 seed |

- **Groups and split.** DE/EN versions of a question and all versions of a scenario share a
  `group`. A group is entirely dev or entirely test (`sha256(group) mod 10 < 4` → test, about
  40 %), so no test item has a translation or paraphrase in dev. **Seed items are always dev**:
  they were used to develop the retrieval rules, so they can only serve as regression checks.
- **Frozen test split.** `FROZEN.sha256` holds a fingerprint of the test items (without the
  `verified` flag). A test fails if the test split changes; re-freezing is a deliberate act
  (`python eval/split.py --freeze`). The test split is run once per final configuration;
  every decision (ablations, thresholds) uses dev only.
- **Evidence sets.** `evidence` lists alternative sets of units, each sufficient to answer; an
  item counts as covered if any one set is fully in the model's context. Risk items carry
  `acceptable` categories where another result is also defensible (e.g. `unclear` for live
  police face recognition, whose exceptions depend on facts).
- **Draft labels.** Written from the legal text, not from system output. **Every item is
  `verified: false` until Rong has checked it** (`python eval/split.py --review` prints each
  item with the text of its evidence). Reported test numbers use verified items only.

## Plan 6 additions

`type` (definition / list / other), `round` (1 = Plan 5 set, 2 = Plan 6) and an explicit `split`.
Round 2: 32 dev questions (8 definition, 8 list groups) and a separately frozen 30-question test
set (`qa_r2` in `FROZEN.sha256`, verified by Rong). `kompass eval retrieval --split test
--round 2`. Results: `REPORT.md`, section "Plan 6".

## Retrieval ablations (dev split, 16 Dec 2026, draft labels)

74 dev questions with evidence; same context budget (16,000 characters) for every configuration;
no LLM involved. `kompass eval retrieval --split dev --config <name>`; raw results in `results/`.
Decision rule fixed before running: adopt a change only if evidence coverage rises by >= 3 points
and no language drops by > 2 points; a DE/EN gap > 10 points would trigger a German
compound-splitting experiment.

| Configuration | recall@8 | MRR | Evidence coverage | DE | EN |
|---|---|---|---|---|---|
| **baseline** (production) | 0.811 | 0.514 | **0.878** [0.78, 0.96] | 0.865 | 0.892 |
| no expansions | 0.811 | 0.514 | 0.811 (−6.7) | 0.784 | 0.838 |
| without date rule | 0.811 | 0.514 | 0.824 (−5.4) | 0.811 | 0.838 |
| without sibling expansion | 0.811 | 0.514 | 0.865 (−1.3) | 0.838 | 0.892 |
| without explicit references | 0.811 | 0.514 | 0.878 (±0) | 0.865 | 0.892 |
| without cross-references | 0.811 | 0.514 | 0.878 (±0) | 0.865 | 0.892 |
| recitals × 0.5 | 0.838 | 0.559 | 0.892 (+1.4) | 0.865 | 0.919 |
| recitals × 0.75 | 0.838 | 0.559 | 0.892 (+1.4) | 0.865 | 0.919 |
| BM25 in the question's language only | 0.770 | 0.537 | 0.851 (−2.7) | 0.838 | 0.865 |
| + bge-reranker-v2-m3 | 0.770 | 0.536 | 0.824 (−5.4) | 0.784 | 0.865 |

[ ] = 95 % bootstrap interval over question groups. Decisions:
- **Keep the expansions** (+6.7 together, mostly the date rule). Explicit and cross-reference
  expansion show no effect on this set; kept because they are cheap and target cases the set
  barely contains.
- **Recital down-weighting not adopted**: +1.4 is below the pre-set threshold (and well inside
  the interval). Lowering the bar after seeing the result would defeat the point of the rule.
- **Reranker stays off** and **BM25 stays bilingual**: both lower coverage.
- **No compound splitting**: the DE/EN gap is 2.7 points.
- The interval on the baseline (0.78–0.96) is wide: with ~40 question groups, differences of a
  few points cannot be told apart from noise. The test-split run reports intervals for the same
  reason.

## Seed set (`seed_qa.jsonl`)

12 questions (6 DE, 6 EN) with gold unit IDs, used as a retrieval smoke test (`kompass eval-seed`).
**Draft gold labels: Rong verifies every item.** The full evaluation set (about 100 Q&A items, about
40 risk scenarios, confidence intervals, ablations) comes in Plan 5.

### Seed baseline on the consolidated text, 13 Dec 2026 (unverified labels, n = 12)

After switching the corpus to the consolidated version (Digital Omnibus included): BM25 + e5, RRF:
**recall@8 0.750, MRR 0.496**, unchanged from the 2024 corpus. One gold label moved with the text:
Art. 4 now has paragraphs, so the AI-literacy item's gold is `art-4-1` instead of `art-4`. New misses
pattern: "Was ist ein KI-System?" now loses Art. 3(1) to the new Art. 75 units on AI-system
supervision.

### Seed baseline, 12 Dec 2026 (2024 corpus) (unverified labels, n = 12, so no confidence claims)

| Configuration | recall@8 | MRR |
|---|---|---|
| BM25 (EN+DE) + multilingual-e5-small, RRF | 0.750 | 0.496 |
| + bge-reranker-v2-m3 | 0.667 | 0.528 |

Misses without the reranker:
- "Was ist ein KI-System im Sinne der Verordnung?": recital 12 ranks above Art. 3(1).
- "Muss ein Chatbot offenlegen …": recital 119 and Art. 50(4) rank above Art. 50(1).
- "From when does the AI Act apply?": recitals rank above Art. 113.

Recitals crowding out the operative articles is the first thing to examine in Plan 5. Options
include down-weighting recitals or adding a definition boost. On n = 12 the reranker difference is
noise.

## Risk seed set (`risk_seed.jsonl`)

8 scenarios (4 DE, 4 EN), each with a gold category and the key provision:

| Scenario | Gold | Key provision |
|---|---|---|
| Customer-service chatbot (DE) | transparency | Art. 50(1) |
| CV screening and ranking (EN) | high_risk | Annex III, point 4(a) |
| Emotion recognition of call-centre staff (DE) | prohibited | Art. 5(1)(f) |
| Consumer credit scoring (EN) | high_risk | Annex III, point 5(b) |
| Spam filter (DE) | minimal | – |
| AI image generator offered as a service (EN) | transparency | Art. 50(2) |
| Military target recognition (DE) | out_of_scope | Art. 2(3) |
| Social scoring of residents by a city (EN) | prohibited | Art. 5(1)(c) |

`kompass eval-risk-seed` runs the full workflow on each scenario (follow-up questions are answered
"unknown") and reports category accuracy and a confusion matrix. **Draft gold labels: Rong
verifies every item.**

### Seed run, 13 Dec 2026 (mistral-small-latest, EU endpoint; unverified labels, n = 8)

**Accuracy 7/8 (0.875).** With n = 8 this shows only that the pipeline works end to end, not its
accuracy.

| Gold | Predicted |
|---|---|
| high_risk (2) | high_risk 2 |
| prohibited (2) | prohibited 2 |
| transparency (2) | transparency 2 |
| out_of_scope (1) | out_of_scope 1 |
| minimal (1) | **unclear** 1 |

The miss is the spam filter. With follow-up questions answered "unknown", the model keeps one
check at "unclear"; answered with nothing, the same scenario came out "minimal" in a manual run.
The error goes in the safe direction (no unsupported all-clear), but run-to-run variance at
temperature 0 is real. Plan 5 measures it with repeated runs.

Re-run on the consolidated corpus (Omnibus dates and anchors), 13 Dec 2026: unchanged, 7/8 with the
same spam-filter miss.

### Fixes from the first live runs

- **Negative verdicts without citations.** "not_prohibited" came back with no citations and was
  downgraded to "unclear". The check prompt now asks for the provisions checked and found not to
  apply.
- **Wrong Q&A answer from incomplete sources.** "Muss ein Chatbot offenlegen, dass er eine KI ist?"
  was answered "no general obligation": Art. 50(1) was not retrieved (its wording never says
  "chatbot") and the model inferred absence from the excerpt. Two fixes:
  1. Sibling expansion: the top 3 hits pull in up to 6 other units of the same article.
  2. A prompt rule: never conclude that an obligation does not exist because the sources do not
     mention it.
  
  The answer now cites Art. 50(1) in DE and EN. Seed retrieval metrics are unchanged (expanded units
  are not ranked).
