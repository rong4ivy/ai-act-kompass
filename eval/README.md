# Evaluation

## Seed set (`seed_qa.jsonl`)

12 questions (6 DE, 6 EN) with gold unit IDs, used as a retrieval smoke test (`kompass eval-seed`).
**Draft gold labels: Rong verifies every item.** The full evaluation set (about 100 Q&A items, about
40 risk scenarios, confidence intervals, ablations) comes in Plan 5.

### Seed baseline, 12 Dec 2026 (unverified labels, n = 12, so no confidence claims)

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

### Seed run: pending

Needs `MISTRAL_API_KEY` (shell or git-ignored `.env`). Record results here as "seed, unverified
labels"; with n = 8 they show only whether the pipeline works end to end, not its accuracy.
