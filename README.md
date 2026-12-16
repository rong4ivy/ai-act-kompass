# AI Act Kompass

[![CI](https://github.com/rong4ivy/ai-act-kompass/actions/workflows/ci.yml/badge.svg)](https://github.com/rong4ivy/ai-act-kompass/actions/workflows/ci.yml)

**Live: [aiactkompass.eu](https://aiactkompass.eu)**

A German-first, bilingual (DE/EN) assistant for the **EU AI Act** (Regulation (EU) 2024/1689).
It answers questions with **paragraph-level citations** (e.g. `art-50-4` = Art. 50(4)), shows a claim
only when its quoted passage is found in the cited provision, and refuses to answer when the act
does not support an answer. A LangGraph risk check gives a first classification of an AI system.

**Evaluation** ([report](eval/REPORT.md)), frozen test split: 0.9 % of 333 judged claims unsupported
by their citation; 96 % of unanswerable questions refused; no dangerous misclassification in the risk
check. It also exposed two open problems: retrieving complete legal evidence (64 % coverage) and
calibrating uncertainty (only 5 of 30 runs say "unclear" when that is right). This is an evaluated
research prototype, not a dependable legal classifier: check results against the cited provisions.

## How it works

1. **Corpus:** the official EN and DE texts from the Publications Office of the EU, parsed into
   about 1,570 units per language (recitals, articles, paragraphs, points, annex points), each with
   a stable, language-independent ID, so EN and DE align one-to-one. Articles and annexes come from
   the official **consolidated version of 27 July 2026**, which includes the Digital Omnibus
   (Regulation (EU) 2026/1744); every provision it inserted or changed is marked as such. Recitals
   come from the 2024 Official Journal text.
2. **Cross-references:** "Article 6(2)", "Anhang III Nummer 4 Buchstabe a" and similar are turned
   into edges between units. References to other acts are ignored.
3. **Hybrid retrieval:** BM25 per language (Snowball stemming), plus local multilingual
   embeddings (`intfloat/multilingual-e5-small`) over both languages, fused with reciprocal rank
   fusion, optionally reranked (`BAAI/bge-reranker-v2-m3`), then expanded one hop along
   cross-references.
4. **Cited answers:** Mistral (EU endpoint) returns JSON with an answer and cited unit IDs. Every
   citation is checked: it must exist and must have been retrieved. Anything else is removed. If no
   valid citation remains, the assistant abstains.
5. **Risk check:** a LangGraph workflow. It extracts structured facts from a description of an AI
   system and asks up to three follow-up questions once if facts that matter are missing. Then it
   runs four cited checks in the order of the act: scope (Art. 2), prohibited practices (Art. 5),
   high-risk (Art. 6, Annex III) and transparency (Art. 50). Each check sees the relevant
   provisions plus retrieved context; a verdict whose citations were not shown to the model
   becomes "unclear". The category, the obligations by role and the application dates come from
   deterministic tables in code (`risk/legal.py`), not from the model.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
kompass fetch            # download EN + DE from the Publications Office (Cellar)
kompass build            # corpus (data/corpus) + search indexes (data/index)
export MISTRAL_API_KEY=...   # or put it in a git-ignored .env; never commit it
kompass ask "Muss ein Chatbot offenlegen, dass er eine KI ist?"
kompass classify "Wir entwickeln eine Software, die Bewerbungen bewertet."   # risk check
kompass serve            # web page at http://127.0.0.1:8000 (?lang=de|en, ?unit=art-50-4)
kompass eval-seed        # retrieval smoke test, no API key needed
kompass eval-risk-seed   # risk-check accuracy on 8 seed scenarios (needs the key)
pytest                   # Python tests (add -m slow to run the real embedding model)
npm test                 # JS tests for the page logic (Node ≥ 20, no dependencies)
```

## Web service

- `POST /ask` streams server-sent events: the progress stages, then one final, already validated
  answer. Raw model tokens are never streamed, so a citation that validation would remove is never
  shown.
- `POST /classify` streams the risk check: stages, then either follow-up questions or the final
  report (category, each check with reasoning and citations, obligations, dates, assumptions).
- `GET /unit/{id}` returns the source in DE and EN with EUR-Lex links.
- The page loads no third-party resources and sets no cookies. A strict Content-Security-Policy is
  in place, and all model text is rendered as text, never as HTML. Quoted legal text is marked
  `translate="no"`, so browser auto-translation cannot silently rewrite it.

## Deployment

One Docker image (CPU-only, non-root, embedding model and indexes built in, no key inside), served
by Google Cloud Run in the EU within the free tier (or behind Caddy on any server); per-IP rate limits, a body-size limit and a daily/monthly LLM spend cap protect a
public instance. See [`docs/deploy.md`](docs/deploy.md) for server, DNS and the go-live checklist.

## Privacy

The content of questions is never stored. Logs carry metadata only: latency, token counts,
retrieved and cited unit IDs. Mistral, an EU provider, is the LLM. Embeddings run locally. The
LLM sits behind an interface, so a self-hosted model can replace it later.

## Evaluation

Results: [`eval/REPORT.md`](eval/REPORT.md). Data, splits and dev ablations: [`eval/README.md`](eval/README.md).
`kompass eval {retrieval|qa|risk} --split dev|test` reproduces them (LLM runs print a cost
estimate and need `--yes`).

## Source and disclaimer

The text of Regulation (EU) 2024/1689 is © European Union, https://eur-lex.europa.eu/, reused with
attribution (Commission Decision 2011/833/EU). Only the Official Journal text is authentic.

**This tool provides information, not legal advice.** You are interacting with an AI system.

## Licence

Code: MIT. Evaluation data: CC BY 4.0.
