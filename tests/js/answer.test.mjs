import { test } from "node:test";
import assert from "node:assert/strict";
import { segments, parseSSE } from "../../src/kompass/web/answer.js";
import { pickLang, STRINGS } from "../../src/kompass/web/i18n.js";

test("segments: valid citations become cite, everything else stays text", () => {
  const out = segments("A [art-50-4] B [x] <img src=x onerror=1>", ["art-50-4"]);
  assert.deepEqual(out, [
    { type: "text", value: "A " },
    { type: "cite", id: "art-50-4" },
    { type: "text", value: " B [x] <img src=x onerror=1>" },
  ]);
});

test("segments: adjacent citations", () => {
  assert.deepEqual(segments("[art-6-1][art-6-2].", ["art-6-1", "art-6-2"]), [
    { type: "cite", id: "art-6-1" },
    { type: "cite", id: "art-6-2" },
    { type: "text", value: "." },
  ]);
});

test("parseSSE keeps a partial frame in rest", () => {
  const a = parseSSE('event: stage\ndata: {"stage":"retrieving"}\n\nevent: answer\ndata: {"te');
  assert.deepEqual(a.events, [{ event: "stage", data: { stage: "retrieving" } }]);
  const b = parseSSE(a.rest + 'xt":"ok"}\n\n');
  assert.deepEqual(b.events, [{ event: "answer", data: { text: "ok" } }]);
  assert.equal(b.rest, "");
});

test("pickLang order: query, storage, browser, default en", () => {
  assert.equal(pickLang("?lang=en", "de", "de-DE"), "en");
  assert.equal(pickLang("", null, "de-AT"), "de");
  assert.equal(pickLang("", null, "fr"), "en");
  assert.equal(pickLang("?lang=xx", "de", "en"), "de");
});

test("STRINGS: both languages have the same keys", () => {
  assert.deepEqual(Object.keys(STRINGS.de).sort(), Object.keys(STRINGS.en).sort());
});

test("versionNote: amended units get a badge text, unchanged and recitals get none", async () => {
  const { versionNote } = await import("../../src/kompass/web/answer.js");
  assert.equal(versionNote({ amended: "inserted", version: "cons-2026-07-27" }, "de"),
    "Eingefügt durch VO (EU) 2026/1744 (Digital Omnibus)");
  assert.equal(versionNote({ amended: "replaced", version: "cons-2026-07-27" }, "en"),
    "Amended by Regulation (EU) 2026/1744 (Digital Omnibus)");
  assert.equal(versionNote({ amended: null, version: "cons-2026-07-27" }, "en"), null);
  assert.equal(versionNote({ amended: null, version: "oj-2024" }, "de"), null);
});

test("answerNotes: partial note only when partial", async () => {
  const { answerNotes } = await import("../../src/kompass/web/answer.js");
  assert.deepEqual(answerNotes({ partial: true }, "de"), [STRINGS.de.partialNote]);
  assert.deepEqual(answerNotes({ partial: true }, "en"), [STRINGS.en.partialNote]);
  assert.deepEqual(answerNotes({ partial: false }, "de"), []);
  assert.deepEqual(answerNotes({}, "en"), []); // old responses without the field
  assert.match(STRINGS.de.partialNote, /weggelassen/);
});
