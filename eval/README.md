# Evaluation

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
