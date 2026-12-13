// DOM wiring. All model and source text is inserted with textContent — never innerHTML.
import { segments, parseSSE } from "./answer.js";
import { STRINGS, pickLang } from "./i18n.js";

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
  if (lastAnswer) renderAnswer(lastAnswer);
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
      headers: { "Content-Type": "application/json" },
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
    $("#panel-body").replaceChildren(...body, links);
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

// --- start -------------------------------------------------------------------------------------
applyLang();
updateCounter();
const unitParam = new URLSearchParams(location.search).get("unit");
if (unitParam && /^[a-z0-9.\-]{1,40}$/.test(unitParam)) openPanel(unitParam, lang);
