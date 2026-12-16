// DOM wiring. All model and source text is inserted with textContent — never innerHTML.
import { answerNotes, segments, parseSSE, versionNote } from "./answer.js";
import { STRINGS, pickLang } from "./i18n.js";
import { reportModel, roleLabel, stageLabel } from "./risk.js";

const $ = (sel) => document.querySelector(sel);
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
};

let lang = pickLang(location.search, safeGet("lang"), navigator.language);
const unitCache = new Map(); // memory only, per page load
let lastFocus = null;
let lastAnswer = null;

function safeGet(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}
function safeSet(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage disabled */ }
}
const t = (key) => STRINGS[lang][key];

// --- language -----------------------------------------------------------------------------
function applyLang() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((n) => {
    n.placeholder = t(n.dataset.i18nPlaceholder);
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((n) => {
    n.setAttribute("aria-label", t(n.dataset.i18nAria));
  });
  document.querySelectorAll("[data-notice]").forEach((n) => { n.hidden = n.dataset.notice !== lang; });
  document.querySelectorAll(".lang-toggle button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.lang === lang));
  });
  const chips = $("#examples");
  chips.replaceChildren(...t("examples").map((q) => {
    const b = el("button", "chip", q);
    b.type = "button";
    b.addEventListener("click", () => { setQuestion(q); $("#question").focus(); });
    return b;
  }));
  $("#risk-examples").replaceChildren(...t("riskExamples").map((d) => {
    const b = el("button", "chip", d.length > 70 ? `${d.slice(0, 68)}…` : d);
    b.type = "button";
    b.title = d;
    b.addEventListener("click", () => { setDescription(d); $("#description").focus(); });
    return b;
  }));
  updateRiskCounter();
  if (lastAnswer) renderAnswer(lastAnswer);
  if (lastReport) renderReport(lastReport);
}

document.querySelectorAll(".lang-toggle button").forEach((b) => {
  b.addEventListener("click", () => {
    lang = b.dataset.lang;
    safeSet("lang", lang);
    applyLang();
  });
});

// --- form -----------------------------------------------------------------------------------
const textarea = $("#question");
function setQuestion(q) {
  textarea.value = q;
  updateCounter();
}
function updateCounter() {
  $("#counter").textContent = t("counter").replace("{n}", textarea.value.length);
}
textarea.addEventListener("input", updateCounter);
textarea.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    $("#ask-form").requestSubmit();
  }
});

$("#ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = textarea.value.trim();
  if (!question) { textarea.focus(); return; }
  setBusy(true);
  lastAnswer = null;
  $("#result").hidden = true;
  setStatus(t("retrieving"));
  try {
    const resp = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept-Language": lang },
      body: JSON.stringify({ question, lang: null }),
    });
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      showMessage(typeof body.detail === "string" ? body.detail : t("networkError"));
      return;
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseSSE(buffer);
      buffer = rest;
      for (const ev of events) {
        if (ev.event === "stage") setStatus(t(ev.data.stage));
        if (ev.event === "answer") { lastAnswer = ev.data; renderAnswer(ev.data); }
      }
    }
  } catch {
    showMessage(t("networkError"));
  } finally {
    setBusy(false);
    setStatus("");
  }
});

function setBusy(busy) {
  $("#submit").disabled = busy;
  document.body.classList.toggle("busy", busy);
}
function setStatus(text) {
  $("#status").textContent = text;
}
function showMessage(text, cls = "message") {
  const box = $("#result");
  box.replaceChildren(el("p", cls, text));
  box.hidden = false;
}

// --- answer -----------------------------------------------------------------------------------
function renderAnswer(a) {
  const box = $("#result");
  if (a.error === "llm_unavailable") { showMessage(t("unavailable"), "message warn"); return; }
  const card = el("article", a.abstained ? "answer abstained" : "answer");
  card.lang = a.question_lang;
  const labels = new Map(a.sources.map((s) => [s.id, s.label]));
  const p = el("p", "answer-text");
  for (const seg of segments(a.text, a.sources.map((s) => s.id))) {
    if (seg.type === "text") p.append(document.createTextNode(seg.value));
    else p.append(citeButton(seg.id, labels.get(seg.id), a.question_lang));
  }
  card.append(p);
  for (const note of answerNotes(a, a.question_lang)) card.append(el("p", "muted small", note));
  if (a.abstained) card.append(el("p", "muted small", t("abstainHint")));
  if (a.sources.length) {
    card.append(el("h3", "sources-title", t("sources")));
    const list = el("ul", "sources");
    for (const s of a.sources) {
      const li = el("li");
      li.append(citeButton(s.id, s.label, a.question_lang), el("span", "source-heading", s.heading));
      list.append(li);
    }
    card.append(list);
  }
  box.replaceChildren(card);
  box.hidden = false;
}

function citeButton(id, label, answerLang) {
  const b = el("button", "cite", label || id);
  b.type = "button";
  b.translate = false; // keep "Art. 50 Abs. 4" exact under browser auto-translation
  b.title = t("openSource");
  b.addEventListener("click", () => openPanel(id, answerLang, b));
  return b;
}

// --- source panel ----------------------------------------------------------------------------
async function openPanel(id, primary = lang, opener = null) {
  lastFocus = opener || document.activeElement;
  const panel = $("#panel");
  $("#panel-title").textContent = id;
  $("#panel-heading").textContent = "";
  $("#panel-body").replaceChildren(el("p", "muted", "…"));
  panel.hidden = false;
  $("#scrim").hidden = false;
  panel.focus();
  try {
    let unit = unitCache.get(id);
    if (!unit) {
      const resp = await fetch(`/unit/${encodeURIComponent(id)}`);
      if (!resp.ok) throw new Error(String(resp.status));
      unit = await resp.json();
      unitCache.set(id, unit);
    }
    const other = primary === "de" ? "en" : "de";
    $("#panel-title").textContent = unit.label[primary];
    $("#panel-heading").textContent = unit.heading[primary];
    const body = [primary, other].map((lg) => {
      const sec = el("section", "source-text");
      sec.lang = lg;
      sec.translate = false; // quoted legal text: never machine-translated in place
      sec.append(el("span", "lang-tag", t("langName")[lg]), el("p", "pre", unit.text[lg]));
      return sec;
    });
    const links = el("p", "small eurlex");
    for (const lg of [primary, other]) {
      const a = el("a", null, `${t("eurlex")} (${lg.toUpperCase()})`);
      a.href = unit.eurlex[lg];
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      links.append(a);
    }
    const note = versionNote(unit, primary);
    const badge = note ? [el("p", "amended-badge", note)] : [];
    $("#panel-body").replaceChildren(...badge, ...body, links);
  } catch {
    $("#panel-body").replaceChildren(el("p", "message warn", t("networkError")));
  }
}

function closePanel() {
  $("#panel").hidden = true;
  $("#scrim").hidden = true;
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
}
$("#panel-close").addEventListener("click", closePanel);
$("#scrim").addEventListener("click", closePanel);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#panel").hidden) closePanel();
});

// --- tabs ------------------------------------------------------------------------------------
const tabs = [...document.querySelectorAll('[role="tab"]')];
function selectTab(tab, focus = false) {
  for (const t2 of tabs) {
    const on = t2 === tab;
    t2.setAttribute("aria-selected", String(on));
    t2.tabIndex = on ? 0 : -1;
    document.getElementById(t2.getAttribute("aria-controls")).hidden = !on;
  }
  if (focus) tab.focus();
}
tabs.forEach((tab, i) => {
  tab.addEventListener("click", () => selectTab(tab));
  tab.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      selectTab(next, true);
    }
  });
});

// --- risk check --------------------------------------------------------------------------------
const STAGE_ORDER = ["extract", "scope", "prohibited", "high_risk", "transparency", "compile"];
const descArea = $("#description");
let lastReport = null;
let riskDescription = "";

function setDescription(d) {
  descArea.value = d;
  updateRiskCounter();
}
function updateRiskCounter() {
  $("#risk-counter").textContent = t("counter4000").replace("{n}", descArea.value.length);
}
descArea.addEventListener("input", updateRiskCounter);
descArea.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
    e.preventDefault();
    $("#risk-form").requestSubmit();
  }
});

$("#risk-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const d = descArea.value.trim();
  if (!d) { descArea.focus(); return; }
  riskDescription = d;
  runClassify(d, null);
});

function renderProgress(done) {
  const list = $("#risk-progress");
  list.replaceChildren(...STAGE_ORDER.map((s) => {
    const li = el("li", done.has(s) ? "done" : "pending", stageLabel(s, lang));
    return li;
  }));
  list.hidden = false;
}

async function runClassify(description, answers) {
  $("#risk-submit").disabled = true;
  document.body.classList.add("busy");
  $("#followup-form").hidden = true;
  $("#risk-result").hidden = true;
  lastReport = null;
  const done = new Set();
  renderProgress(done);
  try {
    const resp = await fetch("/classify", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept-Language": lang },
      body: JSON.stringify({ description, answers, lang: null }),
    });
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      riskMessage(typeof body.detail === "string" ? body.detail : t("networkError"));
      return;
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done: end } = await reader.read();
      if (end) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseSSE(buffer);
      buffer = rest;
      for (const ev of events) {
        if (ev.event === "stage") { done.add(ev.data.stage); renderProgress(done); }
        if (ev.event === "followup") renderFollowup(ev.data.questions);
        if (ev.event === "report") { lastReport = ev.data; renderReport(ev.data); }
      }
    }
  } catch {
    riskMessage(t("networkError"));
  } finally {
    $("#risk-submit").disabled = false;
    document.body.classList.remove("busy");
    $("#risk-progress").hidden = true;
  }
}

function riskMessage(text, cls = "message") {
  const box = $("#risk-result");
  box.replaceChildren(el("p", cls, text));
  box.hidden = false;
}

function renderFollowup(questions) {
  const form = $("#followup-form");
  const inputs = questions.map((q, i) => {
    const id = `fu-${i}`;
    const wrap = el("div", "fu-item");
    const label = el("label", null, q);
    label.htmlFor = id;
    const input = el("input");
    input.id = id;
    input.type = "text";
    input.maxLength = 500;
    wrap.append(label, input);
    return { q, input, wrap };
  });
  const go = el("button", "primary", t("followupContinue"));
  go.type = "submit";
  const skip = el("button", "secondary", t("followupSkip"));
  skip.type = "button";
  const row = el("div", "form-row");
  row.append(skip, go);
  form.replaceChildren(el("h3", null, t("followupTitle")), ...inputs.map((x) => x.wrap), row);
  form.hidden = false;
  form.onsubmit = (e) => {
    e.preventDefault();
    runClassify(riskDescription, inputs.map((x) => ({ q: x.q, a: x.input.value.trim() })));
  };
  skip.onclick = () => runClassify(riskDescription, inputs.map((x) => ({ q: x.q, a: "" })));
  inputs[0]?.input.focus();
}

function citeRow(ids, labels, rlang) {
  const span = el("span", "cites");
  for (const id of ids) span.append(citeButton(id, labels[id], rlang));
  return span;
}

function renderReport(r) {
  const box = $("#risk-result");
  if (r.error === "llm_unavailable") { riskMessage(t("unavailable"), "message warn"); return; }
  const m = reportModel(r, lang);
  const card = el("article", "report");
  const banner = el("div", `banner tone-${m.category.tone}`);
  banner.append(el("span", "banner-kicker", t("resultFor")), el("strong", null, m.category.label));
  card.append(banner);
  if (m.incompleteNote) card.append(el("p", "message warn", m.incompleteNote));
  card.append(el("p", "muted small", t("riskUncertainty")));

  card.append(el("h3", "sources-title", t("reportSteps")));
  const steps = el("ol", "steps");
  for (const c of m.checks) {
    const li = el("li", c.skipped ? "step skipped" : "step");
    const head = el("div", "step-head");
    head.append(el("span", "step-title", c.title), el("span", `verdict v-${c.tone}`, c.verdictLabel));
    li.append(head);
    if (!c.skipped && c.reasoning) {
      const p = el("p", "step-reason", c.reasoning);
      p.lang = r.lang;
      li.append(p);
    }
    if (c.citations.length) li.append(citeRow(c.citations, r.labels, r.lang));
    steps.append(li);
  }
  card.append(steps);

  if (r.obligations.length) {
    card.append(el("h3", "sources-title", t("reportObligations")));
    for (const g of r.obligations) {
      card.append(el("h4", "role", roleLabel(g.role, lang)));
      const ul = el("ul", "obligations");
      for (const it of g.items) {
        const li = el("li");
        li.lang = r.lang;
        li.append(el("span", null, it.text), citeRow(it.citations, r.labels, r.lang));
        ul.append(li);
      }
      card.append(ul);
    }
  }
  if (r.gpai_note) {
    card.append(el("h3", "sources-title", t("reportGpai")));
    const p = el("p", null, r.gpai_note.text);
    p.append(citeRow(r.gpai_note.citations, r.labels, r.lang));
    card.append(p);
  }
  if (r.dates.length) {
    card.append(el("h3", "sources-title", t("reportDates")));
    const table = el("table", "dates");
    for (const d of r.dates) {
      const tr = el("tr");
      const fmt = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(
        lang === "de" ? "de-DE" : "en-GB", { day: "numeric", month: "long", year: "numeric" });
      const td = el("td");
      td.append(el("span", null, d.what), citeRow(d.citations, r.labels, r.lang));
      const dateCell = el("td", "date", fmt(d.date));
      if (d.original) dateCell.append(el("span", "previously", `${t("previously")} ${fmt(d.original)}`));
      tr.append(dateCell, td);
      table.append(tr);
    }
    card.append(table, el("p", "muted small", r.dates_note));
  }
  if (r.assumptions.length) {
    card.append(el("h3", "sources-title", t("reportAssumptions")));
    const ul = el("ul", "assumptions");
    for (const a of r.assumptions) ul.append(el("li", null, a));
    card.append(ul);
  }
  card.append(el("p", "disclaimer small", r.disclaimer));
  box.replaceChildren(card);
  box.hidden = false;
}

// --- start -------------------------------------------------------------------------------------
applyLang();
updateCounter();
const unitParam = new URLSearchParams(location.search).get("unit");
if (unitParam && /^[a-z0-9.\-]{1,40}$/.test(unitParam)) openPanel(unitParam, lang);
