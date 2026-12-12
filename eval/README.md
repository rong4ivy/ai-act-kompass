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
