import { test } from "node:test";
import assert from "node:assert/strict";
import { CATEGORY_STYLE, reportModel, stageLabel } from "../../src/kompass/web/risk.js";
import { STRINGS as STRINGS_I18N } from "../../src/kompass/web/i18n.js";

const report = (over = {}) => ({
  lang: "de", category: "high_risk",
  checks: [
    { check: "transparency", verdict: "not_applicable", skipped: false, citations: [] },
    { check: "scope", verdict: "in_scope", skipped: false, citations: ["art-3-pt-1"] },
    { check: "high_risk", verdict: "high_risk", skipped: false, citations: ["annex-iii-4-a"] },
    { check: "prohibited", verdict: "unclear", skipped: true, citations: [] },
  ],
  labels: {}, ...over,
});

test("checks come in fixed order with skipped flags", () => {
  const m = reportModel(report(), "de");
  assert.deepEqual(m.checks.map((c) => c.check), ["scope", "prohibited", "high_risk", "transparency"]);
  assert.equal(m.checks[1].skipped, true);
  assert.equal(m.checks[2].verdictLabel, "Hochrisiko");
});

test("category labels in both languages", () => {
  const cases = {
    prohibited: ["Verboten", "Prohibited"],
    high_risk: ["Hochrisiko", "High-risk"],
    transparency: ["Transparenzpflichten", "Transparency obligations"],
    minimal: ["Minimales Risiko", "Minimal risk"],
    out_of_scope: ["Nicht anwendbar", "Out of scope"],
    unclear: ["Unklar – genauer prüfen", "Unclear – needs review"],
  };
  for (const [cat, [de, en]] of Object.entries(cases)) {
    assert.equal(reportModel(report({ category: cat }), "de").category.label, de);
    assert.equal(reportModel(report({ category: cat }), "en").category.label, en);
  }
});

test("unknown category falls back to the unclear style", () => {
  const m = reportModel(report({ category: "banana" }), "en");
  assert.equal(m.category.tone, CATEGORY_STYLE.unclear.tone);
  assert.equal(m.category.label, "Unclear – needs review");
});

test("stage labels", () => {
  assert.equal(stageLabel("high_risk", "de"), "Hochrisiko-Einstufung (Art. 6, Anhang III)");
  assert.equal(stageLabel("nope", "en"), "nope");
});

test("reportModel: incomplete checks produce a warning, none otherwise", async () => {
  const { reportModel } = await import("../../src/kompass/web/risk.js");
  const base = { category: "high_risk", checks: [] };
  const de = reportModel({ ...base, incomplete: ["prohibited"] }, "de");
  assert.match(de.incompleteNote, /nicht abgeschlossen/);
  assert.match(de.incompleteNote, /Verbotene Praktiken \(Art\. 5\)/);
  assert.match(reportModel({ ...base, incomplete: ["prohibited", "scope"] }, "en").incompleteNote,
    /not complete: Prohibited practices \(Art\. 5\), Scope \(Art\. 2\)/);
  assert.equal(reportModel(base, "de").incompleteNote, null); // old reports without the field
  assert.equal(reportModel({ ...base, incomplete: [] }, "en").incompleteNote, null);
});

test("risk page warns that missing facts make the result less certain", () => {
  assert.match(STRINGS_I18N.de.riskUncertainty, /unvollständig|widersprüchlich/);
  assert.match(STRINGS_I18N.en.riskUncertainty, /incomplete|contradictory/);
});
