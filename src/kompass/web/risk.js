// Pure view-model helpers for the risk-check report (no DOM), tested with node --test.

export const CHECK_ORDER = ["scope", "prohibited", "high_risk", "transparency"];

export const CATEGORY_STYLE = {
  prohibited: { tone: "danger", de: "Verboten", en: "Prohibited" },
  high_risk: { tone: "high", de: "Hochrisiko", en: "High-risk" },
  transparency: { tone: "medium", de: "Transparenzpflichten", en: "Transparency obligations" },
  minimal: { tone: "low", de: "Minimales Risiko", en: "Minimal risk" },
  out_of_scope: { tone: "neutral", de: "Nicht anwendbar", en: "Out of scope" },
  unclear: { tone: "unclear", de: "Unklar – genauer prüfen", en: "Unclear – needs review" },
};

const STAGES = {
  extract: { de: "Beschreibung analysieren", en: "Analysing the description" },
  scope: { de: "Anwendungsbereich (Art. 2)", en: "Scope (Art. 2)" },
  prohibited: { de: "Verbotene Praktiken (Art. 5)", en: "Prohibited practices (Art. 5)" },
  high_risk: { de: "Hochrisiko-Einstufung (Art. 6, Anhang III)", en: "High-risk classification (Art. 6, Annex III)" },
  transparency: { de: "Transparenzpflichten (Art. 50)", en: "Transparency obligations (Art. 50)" },
  compile: { de: "Bericht erstellen", en: "Compiling the report" },
};

const VERDICTS = {
  in_scope: { de: "Anwendbar", en: "In scope" },
  out_of_scope: { de: "Nicht anwendbar", en: "Out of scope" },
  prohibited: { de: "Verboten", en: "Prohibited" },
  not_prohibited: { de: "Nicht verboten", en: "Not prohibited" },
  high_risk: { de: "Hochrisiko", en: "High-risk" },
  not_high_risk: { de: "Kein Hochrisiko", en: "Not high-risk" },
  derogation_possible: { de: "Ausnahme nach Art. 6 Abs. 3 möglich", en: "Art. 6(3) derogation possible" },
  applicable: { de: "Pflichten nach Art. 50", en: "Art. 50 obligations apply" },
  not_applicable: { de: "Keine Pflichten nach Art. 50", en: "No Art. 50 obligations" },
  unclear: { de: "Unklar", en: "Unclear" },
};
const SKIPPED = { de: "Nicht geprüft – ein vorheriger Schritt entscheidet", en: "Not checked – an earlier step decides" };
const ROLES = {
  all: { de: "Für alle", en: "For everyone" },
  provider: { de: "Als Anbieter", en: "As provider" },
  deployer: { de: "Als Betreiber", en: "As deployer" },
};

const INCOMPLETE = {
  de: (list) => `Achtung: Folgende Prüfungen sind nicht abgeschlossen: ${list}. Das Ergebnis kann sich ändern.`,
  en: (list) => `Note: these checks are not complete: ${list}. The result may change.`,
};

export const stageLabel = (stage, lang) => STAGES[stage]?.[lang] ?? stage;
export const roleLabel = (role, lang) => ROLES[role]?.[lang] ?? role;

/** A display-ready model of the report: fixed check order, labels, skipped flags. */
export function reportModel(report, lang) {
  const style = CATEGORY_STYLE[report.category] ?? CATEGORY_STYLE.unclear;
  const byName = new Map(report.checks.map((c) => [c.check, c]));
  const checks = CHECK_ORDER.filter((n) => byName.has(n)).map((n) => {
    const c = byName.get(n);
    return {
      ...c,
      title: stageLabel(n, lang),
      verdictLabel: c.skipped ? SKIPPED[lang] : (VERDICTS[c.verdict]?.[lang] ?? c.verdict),
      tone: c.skipped ? "skipped" : c.verdict,
    };
  });
  const incomplete = report.incomplete ?? [];
  const incompleteNote = incomplete.length
    ? INCOMPLETE[lang](incomplete.map((n) => stageLabel(n, lang)).join(", "))
    : null;
  return { category: { label: style[lang], tone: style.tone }, checks, incompleteNote };
}
