# AI Act Kompass — Plan 2: Web Service and Bilingual Page

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Serve Plan 1's cited Q&A through a FastAPI service and one clean, bilingual web page. Citations open a side panel with the source in DE and EN plus a EUR-Lex link. The AI disclosure, disclaimer and privacy notice are always visible.

**Architecture:**
- `create_app(retriever, corpus, llm)` is an app factory, so tests inject fakes and `kompass serve` injects the real components.
- `/ask` streams server-sent events: progress stages, then **one final, already-validated** answer. Raw model tokens are never streamed, because they could show citations that validation later removes (an anti-goal).
- The front end is static HTML, CSS and vanilla JS modules with no build step. All model and source text is inserted with `textContent`, never with `innerHTML`.

**Tech Stack:** FastAPI, uvicorn, sse via `StreamingResponse` (`text/event-stream`), vanilla JS (ES modules), `node --test` for the pure JS module.

**Spec:** `docs/specs/2026-12-12-ai-act-assistant-design.md` (5.5, G1, G6, 3 "Service compliance", anti-goals). Plan 1: `docs/plans/2026-12-12-plan-1-corpus-retrieval-qa.md`.

**Scope:**
- Out of scope, Plan 3: the risk check. Its tab is shown, disabled, marked "in Vorbereitung / coming soon".
- Out of scope, Plan 4: rate limits, the spend cap, deployment, the final Impressum text.

## Global Constraints

- Everything from Plan 1's Global Constraints still holds: no question text in logs, citation validation, max 2000 characters.
- `POST /ask` takes `{"question": str, "lang": "de"|"en"|null}`. The response is `text/event-stream` with events in this order:
  - `stage` `{"stage":"retrieving"}`
  - `stage` `{"stage":"generating"}` (omitted when nothing was retrieved)
  - exactly one `answer` event, carrying the `Answer` fields plus `sources`: a list of `{"id","label","heading"}` in the answer language, one per citation.
  - Invalid input is `422` JSON `{"detail": <user-facing message in the request lang, default de>}` and is sent before any stream starts.
- `GET /unit/{id}` returns `{"id", "label": {de,en}, "heading": {de,en}, "text": {de,en}, "eurlex": {de,en}}`. The `text` field is the unit plus all of its descendants. Unknown IDs return `404`. The spec's `?lang=` parameter is accepted and ignored, because both languages are always returned (the side panel shows both).
- `GET /health` returns `{"status":"ok","units":<n>}`.
- Security headers on every response:
  - `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
- No third-party requests from the page: no CDN, fonts, analytics or cookies.
- UI language comes from `?lang=`, then `localStorage["lang"]`, then the browser language (`de*` gives de), else en. Answers come in the question's language (spec G1).
- Copy, exactly:
  - DE notice: "Sie interagieren mit einem KI-System. Die Antworten sind Informationen, keine Rechtsberatung. Ihre Fragen werden nicht gespeichert."
  - EN notice: "You are interacting with an AI system. Answers are information, not legal advice. Your questions are not stored."
- `llm_unavailable` is shown as "Der Antwortdienst ist gerade nicht erreichbar. Bitte später erneut versuchen." / "The answer service is unavailable right now. Please try again later.", **not** as the abstention text.

## Review Focus

1. **Model output containing HTML or script** (`<img onerror>` in the answer text): it must render as text. Pinned by the JS test `segments` plus the rule that `app.js` uses only `textContent`, and by the CSP. Task 4.
2. **A citation marker in the text that validation removed**: the UI shows only buttons for `sources` IDs, so a leftover `[x]` that is not a valid ID stays plain text. JS test in Task 4.
3. **The client disconnects mid-stream, or the LLM is slow**: the server must not crash or log the question. Task 3 tests a generator that is closed early.
4. **Unknown, malformed or path-like unit ID** (`../../etc`, `ART-50`): `404`, never a 500. Task 2.
5. **Over-long input sent by a script that bypasses the textarea's `maxlength`**: `422` with the localized message. Task 3.

---

## File structure

```
src/kompass/labels.py      # display labels ("Art. 50 Abs. 4" / "Art. 50(4)") + EUR-Lex links
src/kompass/corpus.py      # + full_text(id, lang)
src/kompass/api.py         # create_app, routes, SSE, security headers
src/kompass/cli.py         # + serve
src/kompass/web/index.html  privacy.html  imprint.html
src/kompass/web/styles.css  app.js  answer.js  i18n.js
tests/test_labels.py  tests/test_api.py  tests/js/answer.test.mjs
```

### Task 1: Display labels, EUR-Lex links, full unit text

**Files:** Create `src/kompass/labels.py`, `tests/test_labels.py`. Modify `src/kompass/corpus.py` (+`full_text`), `tests/test_corpus.py`.

**Interfaces:**
- Produces:
  - `display_label(uid: str, lang: Literal["de","en"]) -> str`.
  - `eurlex_url(uid: str, lang) -> str`, which gives `https://eur-lex.europa.eu/legal-content/{DE|EN}/TXT/?uri=CELEX:32024R1689#{anchor}`. The anchor is `art_N`, `anx_ROMAN` or `rct_N` of the top unit.
  - `Corpus.full_text(uid, lang) -> str`: the own text, then each descendant prefixed by its source label ("(a) …"), joined with newlines, in document order.

- [ ] **Step 1: Write the failing tests.** Each row gives the ID, then the DE label, then the EN label:

| ID | DE | EN |
|---|---|---|
| `art-50-4` | `Art. 50 Abs. 4` | `Art. 50(4)` |
| `art-6-1-a` | `Art. 6 Abs. 1 lit. a` | `Art. 6(1)(a)` |
| `art-5-1-h-iii` | `Art. 5 Abs. 1 lit. h Ziff. iii` | `Art. 5(1)(h)(iii)` |
| `art-3-pt-12` | `Art. 3 Nr. 12` | `Art. 3(12)` |
| `art-113-pt-a` | `Art. 113 lit. a` | `Art. 113(a)` |
| `art-4` | `Art. 4` | `Art. 4` |
| `art-43-1-sub2-a` | `Art. 43 Abs. 1 UAbs. 2 lit. a` | `Art. 43(1), second subparagraph, (a)` |
| `annex-iii-4-a` | `Anhang III Nr. 4 lit. a` | `Annex III, point 4(a)` |
| `annex-iii` | `Anhang III` | `Annex III` |
| `annex-i-a-1` | `Anhang I Abschnitt A Nr. 1` | `Annex I, Section A, point 1` |
| `annex-vii-3.1-a` | `Anhang VII Nr. 3.1 lit. a` | `Annex VII, point 3.1(a)` |
| `recital-27` | `ErwG 27` | `Recital 27` |

  Also test:
  - `eurlex_url("annex-iii-4-a","de")` ends with `/DE/TXT/?uri=CELEX:32024R1689#anx_III`.
  - On the fixture corpus, `full_text("art-6-1","en")` contains its intro, then `"\n(a) the AI system is intended"` and `"\n(b) "`.
  - Every ID in the real corpus (skip if not built) gets a non-empty label without "None".
- [ ] **Step 2:** Run `pytest tests/test_labels.py tests/test_corpus.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement it.
  - Parse the ID segments: a point letter gives `lit.`; a lowercase roman numeral under a letter gives `Ziff.` (EN `(iii)`); `subN` gives `UAbs. N`.
  - English ordinals for subparagraphs: first to sixth.
  - Ambiguous single letters `i`, `v`, `x`: a roman numeral only when the parent segment is a letter point.
- [ ] **Step 4:** Run `pytest -q`. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: citation display labels, EUR-Lex links, full unit text`.

### Task 2: App factory, /health, /unit, security headers, `kompass serve`

**Files:** Create `src/kompass/api.py`, `tests/test_api.py`. Modify `pyproject.toml` (fastapi, uvicorn[standard]), `src/kompass/cli.py`.

**Interfaces:**
- Consumes: `Corpus`, `display_label`, `eurlex_url`, `full_text`.
- Produces:
  - `create_app(retriever, corpus, llm) -> FastAPI`, which mounts `web/` at `/static`, serves `/` from `web/index.html`, `/datenschutz` from `privacy.html` and `/impressum` from `imprint.html`.
  - CLI `kompass serve [--host 127.0.0.1] [--port 8000] [--rerank/--no-rerank]` (default `--no-rerank`, per the Plan 1 ledger) builds the real components and runs uvicorn with `access_log=False`.

- [ ] **Step 1: Write the failing tests**, using `TestClient(create_app(FakeRetriever([...]), fixture_corpus, FakeLLM(...)))`:
  - `/health` returns 200 with `units` equal to the fixture unit count.
  - `/unit/art-50-4` returns 200; `label == {"de":"Art. 50 Abs. 4","en":"Art. 50(4)"}`; `text.de` starts with "Betreiber"; the EUR-Lex anchor is `#art_50`.
  - `/unit/art-999`, `/unit/ART-50` and `/unit/..%2F..%2Fetc` return 404.
  - The three security headers are on `/`, `/health` and `/static/app.js`.
  - `/` returns HTML containing both notice strings (DE and EN) exactly.
  - `/datenschutz` and `/impressum` return 200.
- [ ] **Step 2:** Run `pytest tests/test_api.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement it. Add the headers with a middleware. Validate unit IDs with `corpus.exists`. Create placeholder web files here (index with the notice, empty js and css) so the tests can pass; Task 4 fills them in.
- [ ] **Step 4:** Run `pytest -q`. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: FastAPI app with unit lookup and security headers`.

### Task 3: `/ask` as server-sent events

**Files:** Modify `src/kompass/api.py`, `src/kompass/qa.py` (split for stages), `tests/test_api.py`.

**Interfaces:**
- Consumes: `answer()` internals from Plan 1.
- Produces:
  - `qa.prepare(question, lang) -> tuple[str, str]` returns (clean question, lang) or raises `ValueError`.
  - `qa.answer_stream(question, retriever, corpus, llm, lang, k=8) -> Iterator[tuple[str, dict]]` yields `("stage", …)`, then `("answer", Answer.model_dump())`. It keeps the single `kompass.qa` metadata log record.
  - `answer()` is reimplemented on top of `answer_stream` and keeps the same behaviour; the Plan 1 tests must stay green.

- [ ] **Step 1: Write the failing tests:**
  - The event order and payloads are as in Global Constraints; parse the SSE text into `(event, json)` pairs. `sources[0] == {"id":"art-50-4","label":"Art. 50(4)","heading":"Article 50 Transparency obligations for providers and deployers of certain AI systems"}` for an EN question.
  - With an empty retrieval there is no `generating` stage and the answer abstains.
  - `"x"*2001` with `lang:"en"` returns 422 with the detail containing "at most 2000 characters"; with `lang:null` and a German question, the detail is German.
  - An LLM error gives an answer event with `error=="llm_unavailable"` and status 200.
  - Privacy: with caplog at DEBUG, the question "GEHEIM-PRODUKT-42" appears in no record (including uvicorn and fastapi loggers).
  - Early close: calling `gen = answer_stream(...)`, then `next(gen)`, then `gen.close()` raises nothing and writes no log record containing the question.
- [ ] **Step 2:** Run `pytest tests/test_api.py tests/test_qa.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement it. Use `StreamingResponse(media_type="text/event-stream")` with the `Cache-Control: no-store` and `X-Accel-Buffering: no` headers. Frames are `event: <name>\ndata: <json>\n\n`. Validate input before creating the response.
- [ ] **Step 4:** Run `pytest -q`. Expected: PASS, including all Plan 1 tests.
- [ ] **Step 5:** Commit with the message `feat: streaming /ask endpoint with validated final answer`.

### Task 4: The page

**Files:** Write `src/kompass/web/{index.html,styles.css,app.js,answer.js,i18n.js}`, `tests/js/answer.test.mjs`.

**Interfaces:**
- `answer.js` (pure, no DOM) exports:
  - `segments(text, sourceIds) -> Array<{type:"text",value}|{type:"cite",id}>`. A `[id]` becomes `cite` only if `id` is in `sourceIds`; otherwise the bracket text stays text.
  - `parseSSE(buffer) -> {events: Array<{event, data}>, rest: string}`.
- `i18n.js` exports `STRINGS = {de:{…}, en:{…}}` and `pickLang(search, stored, navigatorLang)`.

- [ ] **Step 1: Write the failing JS tests** (`node --test tests/js/`):
  - `segments("A [art-50-4] B [x] <img src=x onerror=1>", ["art-50-4"])` gives text "A ", cite art-50-4, then text " B [x] <img src=x onerror=1>" (unchanged, as text).
  - Adjacent citations give two cite segments.
  - `parseSSE` handles a frame split across two chunks (`rest` carries the partial frame).
  - `pickLang("?lang=en","de","de-DE") === "en"`, `pickLang("", null, "de-AT") === "de"`, `pickLang("", null, "fr") === "en"`, and `pickLang("?lang=xx","de","en") === "de"`.
- [ ] **Step 2:** Run `node --test tests/js/`. Expected: FAIL.
- [ ] **Step 3:** Implement the modules, then `app.js` (DOM only, `textContent` only), `index.html` and `styles.css`:
  - **Header:** the name "AI Act Kompass", a tagline (DE "Fragen zur KI-Verordnung – mit Quellen belegt" / EN "Questions about the EU AI Act – answered with sources"), and a DE|EN toggle (`aria-pressed`).
  - **Notice bar:** always visible, the exact notice copy, plus a privacy link.
  - **Tabs:** "Fragen / Ask" is active. "Risiko-Check" is disabled with the badge "in Vorbereitung / coming soon".
  - **Ask form:**
    - A textarea (`maxlength=2000`) with a live counter.
    - Three example-question chips per language.
    - Submit on button or Ctrl/⌘+Enter. The button is disabled while running.
    - Status shown with `aria-live="polite"`: "Suche in der KI-Verordnung …", then "Antwort wird formuliert …", or the EN equivalents.
  - **Answer card:**
    - Text with citation buttons labelled with the source label.
    - A "Quellen / Sources" list below, each item showing label and heading.
    - An abstention gets a muted style and the hint "Formulieren Sie die Frage konkreter oder nennen Sie den Artikel."
    - `llm_unavailable` gets the service message from the Global Constraints.
  - **Side panel:**
    - Opens on any citation click. Shows the label and heading, then the text in the answer language first and the other language second (each with a small language tag), then EUR-Lex links for both languages.
    - Close button and Esc; focus moves to the panel and back.
    - Fetches `/unit/{id}`, cached per session in a JS `Map` (memory only, no storage).
  - **Footer:** the EUR-Lex attribution line, Datenschutz, Impressum, and "Open source (MIT)".
  - **Visual style:**
    - System font stack, base size 16–17 px, max content width about 46 rem.
    - Neutral greys with one accent, EU blue `#003399`, used sparingly. Visible focus rings; WCAG AA contrast.
    - Responsive: the panel becomes a bottom sheet under 720 px. Supports `prefers-color-scheme: dark`.
- [ ] **Step 4:** Run `node --test tests/js/ && pytest -q`. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: bilingual web page with citation side panel`.

### Task 5: Privacy and Impressum pages; end-to-end check in a browser

**Files:** Write `src/kompass/web/privacy.html`, `imprint.html`. Modify `README.md`.

- [ ] **Step 1:** `privacy.html` (DE first, then EN) states only what the code does:
  - The question is sent to Mistral AI (EU endpoint) to generate the answer and is not stored by this service.
  - Logs hold only technical metadata (time, duration, token counts, IDs of the cited articles).
  - No cookies, tracking or third-party resources.
  - The language choice is kept in the browser's localStorage.
  - Server logs for operations and abuse protection come with deployment (Plan 4) and must be added here then.

  Mark it as `Entwurf – vor Veröffentlichung prüfen` (draft, review before publishing). `imprint.html` is a placeholder: "Impressum wird vor der Veröffentlichung ergänzt." (Plan 4; spec 7 open point).
- [ ] **Step 2:** Run `kompass serve`, open `http://127.0.0.1:8000/?lang=de` in Chrome, and check each of these on a screenshot:
  - The notice is visible.
  - The toggle switches all UI text.
  - An example chip fills the textarea.
  - Without a key, asking shows the service-unavailable message, not a crash.
  - The side panel opens for a citation. Without a key, check it by opening a citation through the dev-only query `?unit=art-50-4`, which `app.js` supports to open the panel directly; keep it, since it also makes source links shareable.
  - The layout at 390 px wide.
  - Record anything off and fix it, test first where it is logic.
- [ ] **Step 3:** Add `kompass serve` to the README quickstart, plus one screenshot (`docs/screenshot-de.png`).
- [ ] **Step 4:** Run `pytest -q && node --test tests/js/ && ruff check .`. Expected: PASS.
- [ ] **Step 5:** Commit with the message `feat: privacy and imprint pages; README serve instructions`.
