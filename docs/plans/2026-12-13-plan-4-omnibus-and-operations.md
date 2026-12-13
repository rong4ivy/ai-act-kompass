# Plan 4: Digital Omnibus version and production operations

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use `- [ ]`.

**Goal:** Serve the AI Act as currently in force (including the Digital Omnibus), with versioned dates, and make the
service safe to put on the public internet (limits, spend cap, container, CI). The actual server, DNS and
Impressum are Rong's go-live steps.

**Architecture:** The Publications Office publishes an official consolidated text (CELEX `02024R1689-20260727`,
"▼M1" markers on amended passages). A second parser entry point reads that format into the same unit IDs. The
corpus becomes: articles and annexes from the consolidated text, recitals from the 2024 OJ text (consolidated
texts carry no recitals). Each unit records whether the Omnibus inserted or replaced it. Limits are in-process
(single container behind Caddy).

**Spec:** `docs/specs/2026-12-12-ai-act-assistant-design.md` (G3 version awareness, G5 production, §5.6).

## Findings that shape this plan (verified 13 Dec 2026 against the Official Journal text)

- Regulation (EU) 2026/1744 ("Digital Omnibus on AI") of 8 July 2026, OJ L 24.7.2026, in force 27 July 2026.
  It is law: the spec's "provisional agreement" fallback does not apply.
- Art. 113 as amended: Annex III high-risk (Ch. III Sections 1-3) from **2 Dec 2027** (was 2 Aug 2026); Art. 6(1) /
  Annex I from **2 Aug 2028** (was 2 Aug 2027); new prohibitions Art. 5(1)(ba), (bb), 5(1a), (1b) from
  **2 Dec 2026**; Art. 50 unchanged (2 Aug 2026). Art. 111(4): Art. 50(2) for systems placed on the market before
  2 Aug 2026 by **2 Dec 2026**.
- Art. 4 replaced: providers and deployers "shall take measures to support the development of AI literacy";
  no guaranteed level.
- New Art. 6(1a)-(1c) narrow "safety component". New Art. 4a (special-category data for bias detection).

## Global Constraints

- Version id of the served text: `cons-2026-07-27`; label DE "Konsolidierte Fassung vom 27.07.2026 (inkl.
  VO (EU) 2026/1744)", EN "Consolidated version of 27 July 2026 (incl. Regulation (EU) 2026/1744)".
- `Unit.version` = `cons-2026-07-27` for articles/annexes, `oj-2024` for recitals. New field
  `Unit.amended: Literal["inserted", "replaced"] | None` from the nearest preceding ▼M1/▼B marker.
- IDs keep the existing scheme; EN and DE ID sets must be identical; every ID cited in `risk/legal.py` must exist.
- Dates rows carry `date` (current) and `original` (2024 text, or null when unchanged) and `version`.
- Limits: request body ≤ 16 KiB (413); per client IP 10 requests/min and 100/day on `/ask` + `/classify` (429);
  global LLM spend cap per UTC day and month in EUR, default 2 € / 20 € (503 "capacity reached"), configurable by env
  `KOMPASS_DAILY_EUR`, `KOMPASS_MONTHLY_EUR`; price table for mistral-small in code. Client IP = `X-Forwarded-For`
  last hop only when `KOMPASS_TRUST_PROXY=1`. All limit messages localized DE/EN; counters in memory, spend also
  persisted to a small JSON file so a restart does not reset the cap.
- Never log question or description text; never bake the key into the image.

## Review Focus

1. A unit the Omnibus deleted (e.g. Art. 10(5)) cited from old data or the seed set: must not crash; `/unit` 404.
2. DE paragraph numbering "(1a)" and EN "1a." both strip to the label `1a`.
3. ▼B marker after an ▼M1 block resets `amended` to None for following units.
4. Spend cap reached mid-stream: the request is refused before the LLM call, never cut off half-way.
5. Spoofed `X-Forwarded-For` without trusted proxy is ignored.

---

### Task 1: Fetch and parse the consolidated text

**Files:** `src/kompass/fetch.py` (`fetch_act(lang, dest, client=None, celex=CONSOLIDATED)` writes `aiact_{lang}_cons.xhtml`
for the consolidated CELEX, `aiact_{lang}.xhtml` for the OJ), `src/kompass/parse.py` (`parse_consolidated(xhtml, lang)`),
`src/kompass/models.py` (`amended`), `tests/fixtures/{en,de}_cons_excerpt.xhtml` (art_3 first points, art_4, art_5, art_6,
art_50, art_113, anx_III), `tests/test_parse_cons.py`.

- [ ] Failing tests: `art-5-1-ba` exists, `amended == "inserted"`, text starts "the placing on the market"; `art-5-1-b`
  `amended is None`; `art-113-pt-c-i` contains "2 December 2027"; `art-4-1` contains "support the development";
  `art-6-1a` exists in EN and DE; DE paragraph text does not start with "(1)"; `annex-iii-4-a` exists; EN and DE ID
  lists are equal; no unit has empty text unless it has children.
- [ ] Implement; run; commit `feat(corpus): parse the consolidated text with amendment markers`.

### Task 2: Versioned corpus

**Files:** `src/kompass/corpus.py` (`Corpus.build` = consolidated articles/annexes + OJ recitals), `cli.py fetch`
(fetches both), `src/kompass/api.py` (`/unit` returns `version`, `amended`), web side panel badge, `qa.py` prompt
states the version, rebuilt `data/corpus/*.jsonl`, `data/README.md`.

- [ ] Failing tests: built corpus from fixtures contains recitals (`oj-2024`) and `art-5-1-ba`
  (`cons-2026-07-27`, inserted); `/unit/art-5-1-ba` JSON has `amended: "inserted"` and `version`; SYSTEM prompt names
  the consolidated version; real-corpus test: EN/DE ID sets equal, recitals 180, `art-10-5` absent.
- [ ] Implement, rebuild corpus and indexes, rerun seed retrieval (record), commit
  `feat(corpus): serve the consolidated text (Digital Omnibus) with version metadata`.

### Task 3: Legal tables follow the Omnibus

**Files:** `src/kompass/risk/legal.py`, tests.

- [ ] Failing tests: dates — high_risk Annex III `2027-12-02` (original `2026-08-02`); Annex I `2028-08-02` (original
  `2027-08-02`); prohibited `2025-02-02` plus a row for the new prohibitions `2026-12-02` when the prohibited check cites
  `art-5-1-ba`/`bb`; transparency `2026-08-02` (original null); every row `version == "cons-2026-07-27"`; literacy text
  DE contains "Maßnahmen", EN "take measures"; anchors include `art-5-1-ba`, `art-5-1-bb`, `art-5-1a`, `art-5-1b`,
  `art-6-1a`, `art-6-1b`, `art-6-1c`; dates note mentions 2026/1744; all IDs exist in the real corpus.
- [ ] Implement; UI shows "bisher …"/"previously …" under a changed date; commit
  `feat(risk): dates and obligations per Regulation (EU) 2026/1744`.

### Task 4: Limits and spend cap

**Files:** `src/kompass/limits.py` (`RateLimiter`, `SpendTracker`, `client_ip`), `api.py` wiring, `llm.py` reports cost,
`tests/test_limits.py`.

- [ ] Failing tests for each constraint in Global Constraints (413, 429 after 10/min with injectable clock, 503 when
  cap reached and no LLM call made, spend survives restart via file, XFF ignored unless trusted, localized messages).
- [ ] Implement; commit `feat(ops): body size, rate limits and spend cap`.

### Task 5: Container, CI and go-live checklist

**Files:** `Dockerfile` (python:3.13-slim, non-root, embedding model and indexes built at image build, no key),
`.dockerignore`, `deploy/compose.yaml` + `deploy/Caddyfile` (HTTPS for aiactkompass.eu, security headers),
`.github/workflows/ci.yml` (ruff, pytest, npm test), `docs/deploy.md` (Hetzner steps, DNS, secrets, backups) and the
go-live checklist (Mistral Scale, training off, spend limit, Impressum, privacy page final).

- [ ] `docker build` succeeds locally if Docker is available (else record "not verified"); `/health` from the
  container; CI file validated with a YAML parse test. Commit `feat(ops): container, CI and deployment guide`.
