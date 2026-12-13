// UI strings. Answers themselves come back in the language of the question.

export const STRINGS = {
  de: {
    tagline: "Fragen zur KI-Verordnung – mit Quellen belegt",
    notice: "Sie interagieren mit einem KI-System. Die Antworten sind Informationen, keine Rechtsberatung. Ihre Fragen werden nicht gespeichert.",
    privacy: "Datenschutz",
    imprint: "Impressum",
    tabAsk: "Fragen",
    tabRisk: "Risiko-Check",
    soon: "in Vorbereitung",
    questionLabel: "Ihre Frage zur KI-Verordnung (EU) 2024/1689",
    placeholder: "z. B. Muss unser Chatbot offenlegen, dass er eine KI ist?",
    submit: "Fragen",
    shortcut: "Strg/⌘ + Enter",
    counter: "{n} / 2000",
    examplesTitle: "Beispiele",
    examples: [
      "Muss ein Chatbot offenlegen, dass er eine KI ist?",
      "Ist KI zur Auswahl von Bewerbern ein Hochrisiko-System?",
      "Welche Pflichten gelten für Deepfakes?",
    ],
    retrieving: "Suche in der KI-Verordnung …",
    generating: "Antwort wird formuliert …",
    sources: "Quellen",
    abstainHint: "Formulieren Sie die Frage konkreter oder nennen Sie den Artikel.",
    unavailable: "Der Antwortdienst ist gerade nicht erreichbar. Bitte später erneut versuchen.",
    networkError: "Verbindung fehlgeschlagen. Bitte erneut versuchen.",
    close: "Schließen",
    openSource: "Quelle öffnen",
    eurlex: "Auf EUR-Lex öffnen",
    langName: { de: "Deutsch", en: "Englisch" },
    sourceLine: "Quelle: Verordnung (EU) 2024/1689, Amtsblatt der EU. © Europäische Union, EUR-Lex. Rechtsverbindlich ist nur die im Amtsblatt veröffentlichte Fassung.",
    openSourceCode: "Open Source (MIT)",
  },
  en: {
    tagline: "Questions about the EU AI Act – answered with sources",
    notice: "You are interacting with an AI system. Answers are information, not legal advice. Your questions are not stored.",
    privacy: "Privacy",
    imprint: "Imprint",
    tabAsk: "Ask",
    tabRisk: "Risk check",
    soon: "coming soon",
    questionLabel: "Your question about the AI Act (Regulation (EU) 2024/1689)",
    placeholder: "e.g. Does our chatbot have to disclose that it is an AI?",
    submit: "Ask",
    shortcut: "Ctrl/⌘ + Enter",
    counter: "{n} / 2000",
    examplesTitle: "Examples",
    examples: [
      "Does a chatbot have to disclose that it is an AI?",
      "Is AI for screening job applicants high-risk?",
      "What obligations apply to deep fakes?",
    ],
    retrieving: "Searching the AI Act …",
    generating: "Writing the answer …",
    sources: "Sources",
    abstainHint: "Try asking more specifically, or name the article.",
    unavailable: "The answer service is unavailable right now. Please try again later.",
    networkError: "Connection failed. Please try again.",
    close: "Close",
    openSource: "Open source text",
    eurlex: "Open on EUR-Lex",
    langName: { de: "German", en: "English" },
    sourceLine: "Source: Regulation (EU) 2024/1689, Official Journal of the EU. © European Union, EUR-Lex. Only the version published in the Official Journal is authentic.",
    openSourceCode: "Open source (MIT)",
  },
};

/** UI language: ?lang=, then the stored choice, then the browser language, else English. */
export function pickLang(search, stored, navigatorLang) {
  const q = new URLSearchParams(search).get("lang");
  if (q === "de" || q === "en") return q;
  if (stored === "de" || stored === "en") return stored;
  return (navigatorLang || "").toLowerCase().startsWith("de") ? "de" : "en";
}
