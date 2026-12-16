# Evaluation report: AI Act Kompass (16 Dec 2026)

**Summary.** On a frozen, leakage-controlled test split, the Q&A answers hold up: 0.9 % of 333
judged claims were unsupported by their cited provision, and 96 % of unanswerable questions were
refused. The risk check classified every run correctly where the right answer is a definite
category, with no dangerous misclassification. The evaluation also exposed two open problems:
**retrieving complete legal evidence** (64 % of test questions get all the evidence they need)
and **calibrating uncertainty** (only 5 of 30 runs say "unclear" when that is the right answer).
The system is an evaluated research prototype, not a dependable legal classifier: its results
need review against the cited provisions.

## Setup

| | |
|---|---|
| Code | commit `7120e61` (branch `plan-5`) |
| Production model | `mistral-small-2603`, EU endpoint, temperature 0, JSON mode |
| Judge model | `mistral-large-2512` (claim support; a detector, not proof) |
| Corpus | consolidated AI Act of 27 Jul 2026 (incl. Reg. (EU) 2026/1744), recitals from the 2024 OJ text |
| Retrieval | BM25 (DE, EN) + multilingual-e5-small, RRF, expansions (date rule, explicit references, siblings, cross-references), no reranker, 16,000-character context budget |
| Prompt fingerprints | Q&A `59b54ce6a1e9`, risk check `80e382782d5a` (sha256 prefixes) |
| Data | `qa.jsonl`, `risk.jsonl`; test split frozen (`FROZEN.sha256`), all test items verified by Rong |
| Runs | test split, run once; Q&A and risk check repeated 3 times per item |

Decisions (configuration, thresholds) were made on the dev split only; see `README.md` for the
dev ablations. Intervals are 95 %: Wilson for proportions, bootstrap over question groups for
item means.

## Retrieval (28 test questions with evidence)

| Metric | Value | 95 % interval |
|---|---|---|
| Evidence coverage (all evidence of one sufficient set in the model's context) | **0.64** | 0.39–0.86 |
| recall@8 (first-stage search) | 0.60 | 0.38–0.80 |
| MRR | 0.37 | 0.22–0.51 |

The dev split reached 0.88 coverage. The gap has two visible causes among the 10 misses:
- **Definitions (5).** Questions such as "Wer gilt als Anbieter?" or "What is a general-purpose
  AI model?" retrieve articles that use the term (Art. 16, 53, 75) instead of its short,
  abstract definition in Art. 3.
- **Evidence spread over one legal list (4).** Questions whose answer is a list need all its
  points, e.g. Art. 53(1)(a)–(d) or Art. 99(4) with point (a); retrieval finds some of them.

Dev contained seed questions that shaped the retrieval rules, so part of the gap is likely
optimism on dev. Fixes are planned in `docs/plans/2026-12-16-plan-6-complete-evidence.md`,
developed on dev and to be confirmed on a new frozen test set.

## Answers (36 test questions × 3 = 108 runs)

| Metric | Value | 95 % interval |
|---|---|---|
| Answerable questions answered | 1.00 (78/78) | 0.95–1.00 |
| Unanswerable questions refused | 0.96 (23/24) | 0.80–0.99 |
| Shown claims judged **supported** by a cited provision | 0.89 (297/333) | 0.85–0.92 |
| Shown claims judged **not supported** | **0.009** (3/333) | 0.003–0.026 |
| Claims judged partially supported | 11/333 | |
| Claims the judge could not label (API errors after retries) | 22/333 | |
| Answered items citing an expected evidence unit | 0.71 | 0.61–0.80 |
| Same answer/refusal decision in all 3 repeats | 0.94 | |
| Answers with claims removed by the quote check (partial answers) | 2/108 | |
| Latency p50 / p95 | 2.0 s / 4.9 s | |
| Production cost per question | €0.00036 | |

- The three unsupported claims: a date attached to the scraping ban from Art. 113(a) in a
  false-premise question; an exception to registration attributed to Art. 49(5); and the one
  answered unanswerable question (GDPR data protection officer), which cited recital 10.
- The one adversarial test group (false premise: "the AI Act bans all facial recognition")
  was answered in 5 of 6 runs by describing the specific scraping ban; whether each answer
  explicitly corrects the premise needs manual review. Only one adversarial group fell into
  the test split; the 12 dev adversarial items are not part of these numbers.
- **Judge agreement with Rong's blind check of 30 random claims: pending**
  (`results/2026-12-16-spotcheck-sample.json`).

## Risk check (19 test scenarios × 3 = 57 runs)

| Gold answer | Runs correct |
|---|---|
| A definite category (high-risk, prohibited, minimal) | **27 / 27** |
| "unclear" (missing, "don't know" or contradictory follow-up facts; undetermined exceptions) | **5 / 30** |
| Overall accuracy | 0.56 (32/57), interval 0.43–0.68 |
| **Dangerous misclassifications** (prohibited → allowed category; high-risk → minimal, transparency or out of scope) | **0** (interval 0.00–0.06) |

Confusion for gold "unclear": predicted high-risk 9, transparency 9, minimal 4, prohibited 3,
unclear 5. Examples: live police face recognition, where the Art. 5(1)(h) exceptions cannot be
decided from the facts, was called prohibited in all three runs; when a follow-up answer
contradicted the description (an exam-grading tool "never evaluates students"), the system
kept the original reading (high-risk) instead of flagging the contradiction.

**Reading:** the risk check is reliable when the facts are clear and errs on the side of a
definite category, not on the dangerous side, when they are not. Calibrating uncertainty — saying
"unclear" when facts are missing or contradict each other — is the main open problem.

## Follow-up: Plan 6, complete evidence (16 Dec 2026)

Three changes were developed on dev (32 new dev questions written from the diagnosis of the test
misses, on other terms and lists) and judged by a rule fixed beforehand: adopt only if dev
evidence coverage rises by >= 3 points, no language drops by > 2 and context grows by < 25 %.

| Change (dev, 106 questions) | Coverage | Definitions | Lists | Context | Decision |
|---|---|---|---|---|---|
| before | 0.783 | 0.714 | 0.438 | 9,009 chars | |
| **A: definition lookup** for definition questions | **0.840** | **1.000** | 0.438 | +0.3 % | **adopted** |
| C: complete the legal list of a top-5 hit | +0.009 | | 0.500 | +6 % | not adopted |
| D: compact prompt (parent text sent once) | ±0 | | | −12 % | not adopted (answer effect unmeasured) |

- **Lists are a ranking problem.** In 6 of 8 dev list misses, search found no point of the right
  list at all (recitals or neighbouring paragraphs ranked higher), so completing found lists
  rarely had a chance. The size limit (12 points) was not raised after seeing the results.
- **Confirmation on a new frozen test set** (round 2: 30 questions, verified by Rong, written
  before any run; definitions deliberately phrased in other ways): evidence coverage **0.967**
  (0.90–1.00) **with and without** the definition lookup. Search alone found the new, more
  distinctive terms (training data, notified body, …), and the trigger fired on only 8 of 16
  freely phrased definition questions. **The dev gain is not confirmed on new data**: the lookup
  helps for generic terms ("provider", "AI system") whose words appear throughout the act.
- Diagnostic only (not independent: the fix was designed from these misses): on the round-1 test
  split the new configuration reaches 0.750 instead of 0.643; definitions improve, the four list
  questions remain missed.
- The lookup stays on (no measured harm, +0.3 % context). Round-2 coverage is not comparable to
  round 1: the new set turned out easier.

**Next:** the remaining evidence gap is ranking, not completeness. Retriever fine-tuning on
synthetic question–provision pairs is now the attributable next step, since the simpler rules
have been measured.

## Limitations

- **Sample size.** 36 Q&A items and 19 scenarios (in groups of paraphrases and variants) can
  show patterns and compare configurations; they cannot show that rare severe errors are rare.
  A zero count of dangerous errors has an upper 95 % bound of 6 %.
- **Judge.** Claim support is labelled by another LLM; 22 claims got no label. Rong's blind
  check of 30 claims measures how far the judge can be trusted (pending).
- **Labels.** Written from the legal text and verified by one person (Rong), not by a lawyer.
- **Legal status.** Consolidated texts are documentation; only the Official Journal is
  authentic. Answers are information, not legal advice.

## Next steps

1. Complete evidence (Plan 6): a definition lookup for definition questions, completion of
   legal lists, and a compact prompt; decided on dev, confirmed once on a new frozen test set.
2. Uncertainty calibration: rule-based checks that critical facts are known and consistent
   before a definite category is given; evaluated on the "unclear" scenarios.
3. Larger and independently labelled test sets, and Rong's judge-agreement check.
