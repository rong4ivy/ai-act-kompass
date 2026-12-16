// Pure helpers (no DOM), unit-tested with `node --test tests/js/`.
import { STRINGS } from "./i18n.js";

const MARKER = /\[([a-z0-9.\-]+)\]/g;

/** Split answer text into text and citation segments. Only IDs in `sourceIds` become
 *  citations; anything else (including HTML) stays literal text, to be set via textContent. */
export function segments(text, sourceIds) {
  const valid = new Set(sourceIds);
  const out = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    if (!valid.has(m[1])) continue;
    if (m.index > last) out.push({ type: "text", value: text.slice(last, m.index) });
    out.push({ type: "cite", id: m[1] });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ type: "text", value: text.slice(last) });
  return out;
}

/** Parse complete server-sent-event frames from `buffer`; return the unparsed remainder. */
export function parseSSE(buffer) {
  const frames = buffer.split("\n\n");
  const rest = frames.pop();
  const events = [];
  for (const frame of frames) {
    let event = "message";
    const data = [];
    for (const line of frame.split("\n")) {
      if (line.startsWith("event: ")) event = line.slice(7);
      else if (line.startsWith("data: ")) data.push(line.slice(6));
    }
    if (data.length) events.push({ event, data: JSON.parse(data.join("\n")) });
  }
  return { events, rest };
}

const AMENDED = {
  inserted: { de: "Eingefügt durch VO (EU) 2026/1744 (Digital Omnibus)", en: "Inserted by Regulation (EU) 2026/1744 (Digital Omnibus)" },
  replaced: { de: "Geändert durch VO (EU) 2026/1744 (Digital Omnibus)", en: "Amended by Regulation (EU) 2026/1744 (Digital Omnibus)" },
};

/** Badge text for a unit changed by the Digital Omnibus, or null. */
export function versionNote(unit, lang) {
  return AMENDED[unit.amended]?.[lang] ?? null;
}

/** Notes shown under an answer, in the answer's language. */
export function answerNotes(answer, lang) {
  return answer.partial ? [STRINGS[lang].partialNote] : [];
}
