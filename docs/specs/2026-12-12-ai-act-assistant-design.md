# AI Act Kompass — Design

*Status: draft for approval · 12 Dec 2026 · name: **AI Act Kompass** · domain: `aiactkompass.eu` (main), `aiactkompass.de` (redirect)*

## 1. Intent and why

Rong is moving from a postdoc into AI-engineer roles in Germany (start April 2027). Applications are being
rejected because the CV shows research but little proof of shipping LLM applications: RAG, agents,
deployment and engineering practice. This project closes that gap. It also has to be a real, useful
product, not a toy demo.

The product is a German-first, bilingual (DE/EN) assistant for the **EU AI Act** (Regulation (EU) 2024/1689).
It answers questions with paragraph-level citations, and it classifies a described AI system's risk category
with the obligations that follow.

**Target user:** a product manager or developer at a German SME who needs to know whether, and how, the
AI Act applies to their AI product.

**Why there is room** (recon on 12 Dec 2026):
- The Commission's AI Act Service Desk Compliance Checker is a beta *questionnaire*. It cannot answer open
  questions, and reviewers call it light on decision support.
- The Austrian regulator RTR runs an open-source RAG chatbot (Mistral Small, Ollama). In Rong's assessment
  its answers are poor.
- Most third-party tools are questionnaires or quizzes. Few track the Digital Omnibus changes to the
  application dates. None publish evaluation numbers.

**Differentiators** — these are what "professional" means here:
1. **Retrieval built for legal text.** Chunks follow the legal structure (article, paragraph, point).
   Cross-references are expanded, and citations are exact.
2. **Version awareness.** The system knows the original text and the Digital Omnibus amendments, and
   always says which version an answer relies on.
3. **German-first and cross-lingual.** Question in German or English, sources in either.
4. **A published, rigorous evaluation.** The test sets are open, results come with confidence intervals,
   and ablations are reported.

**Success looks like:**
- A public URL that strangers can use.
- An open GitHub repo that looks like a professional engineer built it.
- An evaluation report with real numbers.
- A résumé and website project card.
- Target: MVP live by **mid-January 2027**. Optional later: a workshop paper on the evaluation.

## 2. Goals, non-goals and anti-goals

**Goals**
- **G1 · Cited Q&A.** Questions in DE or EN, answered in the language asked. Every claim cites
  paragraph-level units (for example Art. 50(4), Annex III point 4(a)). Each citation opens the source text
  in DE and EN, plus a EUR-Lex link. If the corpus does not cover a question, the assistant says so
  instead of guessing.
- **G2 · Risk check.** The user describes an AI system in free text. A fixed multi-step workflow runs:
  1. Scope and exclusions (Art. 2).
  2. Prohibited practices (Art. 5).
  3. High-risk: Art. 6(1) with Annex I, Art. 6(2) with Annex III, and the Art. 6(3) derogation.
  4. Transparency duties (Art. 50).
  5. A note on general-purpose AI (GPAI) obligations if the user provides a model.
  6. Obligations by role (provider or deployer) and the dates they apply from.

  The output is a structured report with citations at every step. If facts are missing, the assistant asks
  at most 3 follow-up questions before concluding, and it marks conclusions that depend on assumptions.
- **G3 · Version awareness.** The corpus holds the original Regulation and the Digital Omnibus amendments.
  Answers about obligations and dates state the version and the dates (for example: Annex III high-risk
  obligations from 2 Dec 2027 under the Omnibus, instead of 2 Aug 2026). If the Omnibus's formal
  publication cannot be confirmed on EUR-Lex, it is shown as "provisional agreement".
- **G4 · Published evaluation**, versioned in the repo and summarised on the site:
  - Retrieval, citation and answer quality on about 100 gold Q&A items.
  - Classification accuracy on about 40 gold scenarios.
  - Cross-lingual retrieval.
  - Prompt-injection resistance.
  - Ablations, with bootstrap confidence intervals and paired significance tests.
- **G5 · Production engineering:**
  - FastAPI service in a Docker image.
  - Tests and CI (lint, unit tests, an eval smoke test).
  - Deployed in an EU region.
  - Observability: latency, tokens, cost and retrieved IDs — metadata only.
  - Rate limiting and a hard monthly spend cap.
- **G6 · Privacy promise:**
  - The content of questions and descriptions is never stored. Logs carry metadata only.
  - Mistral, an EU provider, is the LLM.
  - A plain privacy notice on the site.
  - The LLM and embedding providers sit behind an interface, so a self-hosted model can replace them
    later.

**Non-goals (for now)**
- GDPR and other laws.
- Germany's national implementing law.
- Languages beyond DE and EN.
- User accounts.
- Long multi-turn chat memory. Q&A is single-turn; only the risk check asks follow-up questions.
- Self-hosted models (the design keeps them possible).
- Legal advice.

**Anti-goals** — the project fails if any of these happen, even if everything works:
- An answer cites an article number that does not exist, or that was not retrieved.
- Outdated application dates are presented as current.
- Users' product descriptions get stored or sent to logging or tracing tools.
- The demo looks like a toy (default Gradio look, broken German, no citations).
- API costs can run away under abuse.
- The README claims things the evaluation does not show.

## 3. Constraints

- **Time:** Rong works part-time alongside the postdoc. MVP in about 4–5 weeks (mid-January 2027).
- **Budget:** a few euros a month for hosting, plus LLM usage under a hard cap (default €15 a month).
- **LLM:** Mistral API for now. Rong creates the account and API key, and the key lives only in
  the deployment's secret store.
- **Hosting:** an EU region, consistent with the privacy promise.
- **Repo:** public on GitHub (`rong4ivy`), MIT licence for code, CC BY 4.0 for the evaluation data. The
  README is in English; the UI is in DE and EN.
- **Service compliance:**
  - Disclose that the user is interacting with AI (Art. 50) and that this is not legal advice.
  - Privacy notice.
  - Acknowledge the EUR-Lex source, which may be reused with attribution.
  - An Impressum for a public website in Germany (see section 7).
- **Honesty:** this goes on a CV, so every claim must be backed by the code or the evaluation.

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Framework defaults (LangChain loaders and splitter, a vector DB, an LLM API) | Fastest. Generic chunking and retrieval suit legal text poorly; likely RTR's weakness | Rejected |
| **B** | **Retrieval built for legal text, plus a LangGraph workflow for the risk check, plus the Mistral API** | 1–2 weeks more work. The quality comes from Rong's own design, which gives depth to talk about in interviews, and framework keywords stay covered | **Chosen by Rong** |
| C | Self-hosted open models, as RTR does | Best privacy story. Needs an always-on GPU (tens to hundreds of euros a month) and more operations | Deferred. Kept possible through the provider interface |

## 5. Design (decided parts)

### 5.1 Corpus and ingestion
- **Source:** EUR-Lex, CELEX 32024R1689, in EN and DE. Prefer the structured Formex XML; fall back to HTML.
  Optional v2 additions: the Commission's guidelines on the AI-system definition, on prohibited practices,
  and on high-risk classification.
- **Parsing:** build a tree of recitals, chapters, sections, articles, paragraphs, points, annexes and annex
  points.
  - Each unit gets a stable, language-independent ID: `art-50-4`, `annex-iii-4-a`, `recital-27`.
  - EN and DE units are aligned by ID. This is what makes cross-lingual retrieval and its evaluation
    rigorous.
- **Cross-references:** extract them with patterns for both languages ("Article 6(2)", "Annex III",
  "Artikel 6 Absatz 2", "Anhang III") and store them as edges between units.
- **Versions:** turn the Omnibus amending act into amendment operations and apply them to produce a
  consolidated "v2". Every unit carries version metadata, including validity and the dates it applies
  from.

### 5.2 Retrieval
- **Hybrid search:** BM25 per language (German needs stemming or decompounding) plus dense multilingual
  embeddings, merged with reciprocal rank fusion, then reranked.
- **Searched in both languages:** results are merged by unit ID and presented in the user's language.
- **Cross-reference expansion:** each retrieved unit brings in the units it references, one hop deep.
- **Corpus size:** small (a few thousand units), so an embedded or local index is enough.

### 5.3 Generation
- The Mistral chat API returns structured JSON: answer text, a list of cited unit IDs, and an "unsupported"
  flag.
- **Post-validation:** every cited ID must exist and must be among the retrieved units. Invalid citations
  are dropped. If nothing valid remains, the assistant abstains.
- Retrieved text and user input are treated as data, never as instructions.

### 5.4 Risk-check workflow (LangGraph)
1. Extract structured facts from the description: purpose, sector, role, whether it interacts with people,
   whether it generates content, biometrics, whether it is a product safety component, and so on.
2. Ask follow-up questions if critical facts are missing (at most 3).
3. Run the checks for Art. 2, Art. 5, Art. 6 with Annexes I and III, Art. 6(3), Art. 50 and the GPAI note.
   Each check retrieves its own context and gives a cited verdict.
4. Compile the report: category, the reasoning trail, obligations by role, applicable dates (by version),
   assumptions, and a disclaimer.

### 5.5 Service and user interface
- **API:**
  - `POST /ask` and `POST /classify`, streaming the result.
  - `GET /unit/{id}?lang=` returns the source text.
  - `GET /health`.
- **Web page:** one clean page with a DE/EN toggle and two tabs, "Fragen / Ask" and "Risiko-Check".
  Citations are clickable and open a side panel showing the source in both languages, with a EUR-Lex link.
  The AI disclosure, disclaimer and privacy notice are always visible.

### 5.6 Operations
- **Deployment:** a Docker image on an EU host (Germany or Frankfurt region), with HTTPS.
- **CI:** GitHub Actions runs lint, unit tests and a small evaluation smoke test.
- **Limits:** a per-IP rate limit, a global daily and monthly spend cap with a polite "capacity reached"
  message, and a maximum input length.
- **Observability:** metadata only — latency, tokens, cost, retrieved IDs, the outcome of citation
  validation. No question text.

### 5.7 Evaluation (EVAL.md in the repo, summary on the site)
- **Data:**
  - About 100 Q&A items with gold unit IDs and reference answers, in DE and EN.
  - About 40 risk scenarios with a gold category and the key articles. Draw them from official examples
    where possible (Annex III, Commission guidance), so the labels are defensible.
  - LLM-assisted drafting is allowed, but Rong verifies every item manually.
- **Metrics:**
  - Retrieval: recall@k and MRR.
  - Citations: precision and recall.
  - Faithfulness, judged by an LLM. The judge is checked against a human-labelled subset and the agreement
    is reported.
  - Answer correctness.
  - Classification: accuracy, a confusion matrix, and per-step accuracy.
  - Cross-lingual retrieval in all four directions (EN to EN, EN to DE, DE to EN, DE to DE).
  - Success rate of prompt-injection attacks.
- **Ablations:**
  - BM25 vs dense vs hybrid; adding the reranker; adding cross-reference expansion.
  - Two or three embedding models.
  - Mistral small vs large on the risk check.
- **Statistics:** bootstrap 95% confidence intervals and paired tests (McNemar or permutation).

### 5.8 Milestones (target dates)
| Week | Deliverable |
|---|---|
| 1 (to 21 Dec) | Ingestion and parsing (EN/DE, IDs, cross-references); hybrid index; Q&A working from the command line |
| 2 (to 4 Jan) | First version of the gold Q&A set; retrieval tuning and ablations; FastAPI service; citation validation |
| 3 (to 11 Jan) | Risk-check workflow; scenario set; web page |
| 4 (to 18 Jan) | Omnibus versioning; deployment with limits; full evaluation run; EVAL.md and README; **go live** |
| After | Résumé and website card; Commission guidelines in the corpus; self-hosted option; possible workshop paper |

## 6. Left to the builder
- Exact libraries within these constraints: BM25 implementation, index store, which reranker, the
  frontend approach (Python templates or a light JS framework).
- Embedding provider. Prefer local models, so that query text is not sent anywhere extra, if a small server
  can serve them fast enough; otherwise the Mistral embeddings API. Decide with the ablation.
- Default Mistral models, prompts and the chunk schema details.
- Hosting provider within an EU region. *My call: Hetzner (Germany) or Fly.io (Frankfurt). Pick on price
  and ease.*
- Rate-limit numbers. *My call: 20 requests per hour per IP to start.*

## 7. Decisions and remaining open points
**Decided (12 Dec):**
- **Working mode: (b) pairing.** I draft each module; Rong reads, rewrites and owns it, so Rong can explain
  and defend every design decision in interviews. Each milestone ends with Rong walking through the code.
- **Name: AI Act Kompass.** Clear to German and international users; "Kompass" signals orientation.
  Repo name `ai-act-kompass`.
- **Domain:** `aiactkompass.eu` as the main site (EU law, bilingual product), `aiactkompass.de` redirecting
  to it. Both were free on 12 Dec (checked via the DENIC and EURid whois). Rong registers and pays for them
  (about €10–20 a year in total; e.g. INWX, Hetzner or Cloudflare).
- **Mistral API key:** Rong creates it and stores it only in the host's secret store / a local `.env`
  that is never committed (see section 3).

**Still open (decide before go-live, mid-January):**
- **Impressum:** which name and postal address to publish. A German public site normally needs one.
