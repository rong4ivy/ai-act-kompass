"""Deterministic legal knowledge for the risk check: anchor provisions per check, obligations by
category and role, and application dates.

Kept in code (not generated) because it is the most liability-sensitive part of the report.
Every line cites the provision it paraphrases. Dates follow Art. 113 and Art. 111 as amended by
Regulation (EU) 2026/1744 (Digital Omnibus on AI, OJ L 24.7.2026), i.e. the consolidated version of
27 July 2026; `original` keeps the date of the 2024 text where the Omnibus moved it.
"""

from kompass.risk.models import CheckResult, Facts

VERSION = "cons-2026-07-27"


def _span(prefix: str, letters: str) -> list[str]:
    return [f"{prefix}-{x}" for x in letters]


ANCHOR_HIGH_RISK_ANNEX_III = [
    "annex-iii", "annex-iii-1", "annex-iii-1-a", "annex-iii-1-b", "annex-iii-1-c", "annex-iii-2",
    "annex-iii-3", "annex-iii-3-a", "annex-iii-3-b", "annex-iii-3-c", "annex-iii-3-d",
    "annex-iii-4", "annex-iii-4-a", "annex-iii-4-b", "annex-iii-5", "annex-iii-5-a",
    "annex-iii-5-b", "annex-iii-5-c", "annex-iii-5-d", "annex-iii-6", "annex-iii-6-a",
    "annex-iii-6-b", "annex-iii-6-c", "annex-iii-6-d", "annex-iii-6-e", "annex-iii-7",
    "annex-iii-7-a", "annex-iii-7-b", "annex-iii-7-c", "annex-iii-7-d", "annex-iii-8",
    "annex-iii-8-a", "annex-iii-8-b",
]

ANCHORS: dict[str, list[str]] = {
    "scope": ["art-3-pt-1", "art-3-pt-3", "art-3-pt-4", "art-2-1", "art-2-1-a", "art-2-1-b",
              "art-2-1-c", "art-2-2", "art-2-3", "art-2-4", "art-2-6", "art-2-8", "art-2-10",
              "art-2-12"],
    "prohibited": ["art-5-1", "art-5-1-a", "art-5-1-b", "art-5-1-ba", "art-5-1-bb",
                   *_span("art-5-1", "cdefgh"), "art-5-1-h-i", "art-5-1-h-ii", "art-5-1-h-iii",
                   "art-5-1a", "art-5-1b"],
    "high_risk": ["art-6-1", "art-6-1-a", "art-6-1-b", "art-6-1a", "art-6-1b", "art-6-1c",
                  "art-6-2", "art-6-3", "art-6-3-a",
                  "art-6-3-b", "art-6-3-c", "art-6-3-d", "annex-i", *ANCHOR_HIGH_RISK_ANNEX_III],
    "transparency": ["art-50-1", "art-50-2", "art-50-3", "art-50-4"],
}
TRANSPARENCY_IDS = ANCHORS["transparency"]


def category_of(checks: dict[str, CheckResult]) -> str:
    """First matching rule wins (see plan 3, Global Constraints)."""

    def v(name: str) -> str | None:
        c = checks.get(name)
        return None if c is None or c.skipped else c.verdict

    if v("scope") == "out_of_scope":
        return "out_of_scope"
    if v("prohibited") == "prohibited":
        return "prohibited"
    if v("high_risk") == "high_risk":
        return "high_risk"
    if "unclear" in (v("scope"), v("prohibited"), v("high_risk")) or \
            v("high_risk") == "derogation_possible":
        return "unclear"
    if v("transparency") == "applicable":
        return "transparency"
    if v("transparency") == "unclear":
        return "unclear"  # never an uncited "minimal risk"
    return "minimal"


CHECK_ORDER = ("scope", "prohibited", "high_risk", "transparency")


def incomplete_checks(checks: dict[str, CheckResult], category: str) -> list[str]:
    """Checks that ran but did not reach a decision, so a non-"unclear" category does not hide
    them (e.g. high_risk while the prohibited-practices check is still unclear). Checks skipped
    because an earlier check already decided the case are not incomplete."""
    if category == "unclear":
        return []
    return [name for name in CHECK_ORDER
            if (c := checks.get(name)) is not None and not c.skipped
            and c.verdict in ("unclear", "derogation_possible")]


def _item(de: str, en: str, citations: list[str], lang: str) -> dict:
    return {"text": de if lang == "de" else en, "citations": citations}


LITERACY = ("Maßnahmen ergreifen, um die KI-Kompetenz des Personals und anderer Personen zu "
            "fördern, die das System in Ihrem Auftrag betreiben oder nutzen (kein bestimmtes "
            "Niveau garantiert).",
            "Take measures to support the AI literacy of staff and other persons who operate or "
            "use the system on your behalf (no specific level must be guaranteed).",
            ["art-4-1"])

HIGH_RISK_PROVIDER = [
    ("Überblick: Pflichten der Anbieter von Hochrisiko-KI-Systemen.",
     "Overview: obligations of providers of high-risk AI systems.", ["art-16"]),
    ("Risikomanagementsystem über den gesamten Lebenszyklus einrichten.",
     "Establish a risk management system across the whole lifecycle.", ["art-9-1"]),
    ("Qualitätskriterien für Trainings-, Validierungs- und Testdaten einhalten (Data Governance).",
     "Meet quality criteria for training, validation and test data (data governance).",
     ["art-10-1"]),
    ("Technische Dokumentation vor dem Inverkehrbringen erstellen.",
     "Draw up technical documentation before placing the system on the market.", ["art-11-1"]),
    ("Automatische Protokollierung (Logs) technisch ermöglichen.",
     "Enable automatic recording of events (logs).", ["art-12-1"]),
    ("Gebrauchsanweisung und Transparenz gegenüber Betreibern sicherstellen.",
     "Provide instructions for use and transparency towards deployers.", ["art-13-1"]),
    ("Wirksame menschliche Aufsicht technisch ermöglichen.",
     "Design the system so that it can be effectively overseen by humans.", ["art-14-1"]),
    ("Angemessene Genauigkeit, Robustheit und Cybersicherheit gewährleisten.",
     "Achieve an appropriate level of accuracy, robustness and cybersecurity.", ["art-15-1"]),
    ("Qualitätsmanagementsystem einrichten.", "Put a quality management system in place.",
     ["art-17-1"]),
    ("Konformitätsbewertungsverfahren durchführen.", "Carry out the conformity assessment.",
     ["art-43-1", "art-43-2"]),
    ("EU-Konformitätserklärung ausstellen und CE-Kennzeichnung anbringen.",
     "Draw up the EU declaration of conformity and affix the CE marking.",
     ["art-47-1", "art-48-1"]),
    ("System vor dem Inverkehrbringen in der EU-Datenbank registrieren (Anhang III).",
     "Register the system in the EU database before placing it on the market (Annex III).",
     ["art-49-1"]),
    ("System zur Beobachtung nach dem Inverkehrbringen einrichten.",
     "Establish a post-market monitoring system.", ["art-72-1"]),
    ("Schwerwiegende Vorfälle den Marktüberwachungsbehörden melden.",
     "Report serious incidents to the market surveillance authorities.", ["art-73-1"]),
]

HIGH_RISK_DEPLOYER = [
    ("System gemäß der Gebrauchsanweisung verwenden (technische und organisatorische Maßnahmen).",
     "Use the system in accordance with the instructions for use (technical and organisational "
     "measures).", ["art-26-1"]),
    ("Menschliche Aufsicht durch kompetente, geschulte Personen sicherstellen.",
     "Assign human oversight to competent, trained persons.", ["art-26-2"]),
    ("Eingabedaten, soweit kontrolliert, relevant und repräsentativ halten.",
     "Ensure input data under your control is relevant and representative.", ["art-26-4"]),
    ("Betrieb überwachen und Anbieter bzw. Behörden bei Risiken informieren.",
     "Monitor operation and inform the provider or authorities of risks.", ["art-26-5"]),
    ("Automatisch erzeugte Protokolle mindestens sechs Monate aufbewahren.",
     "Keep automatically generated logs for at least six months.", ["art-26-6"]),
    ("Vor dem Einsatz am Arbeitsplatz Arbeitnehmervertreter und Beschäftigte informieren.",
     "Inform workers' representatives and affected workers before use at the workplace.",
     ["art-26-7"]),
    ("Betroffene Personen informieren, wenn das System Entscheidungen über sie trifft oder "
     "unterstützt (Anhang III).",
     "Inform affected persons when the system makes or assists decisions about them (Annex III).",
     ["art-26-11"]),
    ("Betroffenen auf Anfrage eine Erläuterung der Entscheidung geben.",
     "Provide affected persons with an explanation of the decision on request.", ["art-86-1"]),
]

FRIA = ("Grundrechte-Folgenabschätzung durchführen – für Einrichtungen des öffentlichen Rechts, "
        "private Erbringer öffentlicher Dienste sowie bei Kreditwürdigkeitsprüfung oder "
        "Lebens-/Krankenversicherungs-Tarifierung (Anhang III Nr. 5 lit. b, c).",
        "Carry out a fundamental rights impact assessment – for bodies governed by public law, "
        "private entities providing public services, and for credit scoring or life/health "
        "insurance pricing (Annex III, point 5(b), (c)).", ["art-27-1"])

TRANSPARENCY = {
    "art-50-1": ("provider",
                 "System so gestalten, dass Personen erkennen, dass sie mit einer KI interagieren "
                 "(sofern nicht offensichtlich).",
                 "Design the system so that people are informed they are interacting with an AI "
                 "system (unless obvious)."),
    "art-50-2": ("provider",
                 "Synthetische Audio-, Bild-, Video- oder Textausgaben maschinenlesbar als "
                 "KI-generiert kennzeichnen.",
                 "Mark synthetic audio, image, video or text outputs in a machine-readable format "
                 "as artificially generated."),
    "art-50-3": ("deployer",
                 "Betroffene über den Einsatz von Emotionserkennung oder biometrischer "
                 "Kategorisierung informieren.",
                 "Inform exposed persons about the operation of emotion recognition or biometric "
                 "categorisation."),
    "art-50-4": ("deployer",
                 "Deepfakes und KI-generierte Texte zu Themen von öffentlichem Interesse als "
                 "künstlich erzeugt offenlegen.",
                 "Disclose deep fakes, and AI-generated text published on matters of public "
                 "interest, as artificially generated or manipulated."),
}

GPAI = [
    ("Pflichten für Anbieter von KI-Modellen mit allgemeinem Verwendungszweck: technische "
     "Dokumentation, Informationen für nachgelagerte Anbieter, Urheberrechts-Strategie, "
     "Zusammenfassung der Trainingsinhalte.",
     "Obligations for providers of general-purpose AI models: technical documentation, "
     "information for downstream providers, copyright policy, summary of training content.",
     ["art-53-1"]),
]
GPAI_SYSTEMIC = ("Zusätzlich bei systemischem Risiko: Modellbewertung, Risikominderung, "
                 "Meldung schwerwiegender Vorfälle, Cybersicherheit.",
                 "Additionally for systemic risk: model evaluation, risk mitigation, serious "
                 "incident reporting, cybersecurity.", ["art-55-1"])

UNCLEAR_NOTE = ("Offene Punkte klären. Wer sich bei einem Anhang-III-System auf die Ausnahme nach "
                "Art. 6 Abs. 3 stützt, muss die Bewertung vor dem Inverkehrbringen dokumentieren.",
                "Clarify the open points. A provider relying on the Art. 6(3) derogation for an "
                "Annex III system must document that assessment before placing it on the market.",
                ["art-6-4"])

PROHIBITED = ("Die Praxis darf in der EU weder in Verkehr gebracht, in Betrieb genommen noch "
              "verwendet werden.",
              "The practice must not be placed on the market, put into service or used in the "
              "EU.", ["art-5-1"])


def _is_provider(role: str) -> bool:
    return role in ("provider", "both", "unknown")


def _is_deployer(role: str) -> bool:
    return role in ("deployer", "both", "unknown")


def obligations(category: str, transparency: list[str], role: str, facts: Facts,
                lang: str) -> list[dict]:
    """Obligations grouped by role: [{"role": "provider"|"deployer"|"all", "items": [...]}]."""
    if category == "out_of_scope":
        return []
    if category == "prohibited":
        return [{"role": "all", "items": [_item(*PROHIBITED, lang)]}]

    provider: list[dict] = []
    deployer: list[dict] = []
    if category == "high_risk":
        if _is_provider(role):
            provider += [_item(*x, lang) for x in HIGH_RISK_PROVIDER]
        if _is_deployer(role):
            deployer += [_item(*x, lang) for x in HIGH_RISK_DEPLOYER]
            if facts.decisions_about_people:
                deployer.append(_item(*FRIA, lang))
    if category == "unclear" and _is_provider(role):
        provider.append(_item(*UNCLEAR_NOTE, lang))
    for pid in TRANSPARENCY_IDS:
        if pid in transparency:
            who, de, en = TRANSPARENCY[pid]
            target = provider if who == "provider" else deployer
            if (who == "provider" and _is_provider(role)) or \
                    (who == "deployer" and _is_deployer(role)):
                target.append(_item(de, en, [pid], lang))
    if facts.is_gpai_model and _is_provider(role):
        provider += [_item(*x, lang) for x in GPAI]
        if facts.gpai_systemic_risk:
            provider.append(_item(*GPAI_SYSTEMIC, lang))

    groups = [{"role": "all", "items": [_item(*LITERACY, lang)]}]
    if provider:
        groups.append({"role": "provider", "items": provider})
    if deployer:
        groups.append({"role": "deployer", "items": deployer})
    return groups


# key: (date, original date of the 2024 text or None, DE, EN, citations)
DATE_ROWS = {
    "prohibitions": ("2025-02-02", None, "Verbote nach Art. 5 gelten",
                     "Prohibitions under Art. 5 apply", ["art-113-pt-a"]),
    "new_prohibitions": ("2026-12-02", None,
                         "Neue Verbote (Art. 5 Abs. 1 lit. ba, bb: nicht einvernehmliche intime "
                         "Deepfakes, Darstellungen sexuellen Kindesmissbrauchs) gelten",
                         "New prohibitions (Art. 5(1)(ba), (bb): non-consensual intimate deep "
                         "fakes, child sexual abuse material) apply",
                         ["art-113-pt-a", "art-5-1a"]),
    "literacy": ("2025-02-02", None, "Pflicht zu Maßnahmen für KI-Kompetenz (Art. 4) gilt",
                 "AI literacy obligation (Art. 4) applies", ["art-113-pt-a"]),
    "gpai": ("2025-08-02", None,
             "Pflichten für KI-Modelle mit allgemeinem Verwendungszweck gelten",
             "Obligations for general-purpose AI models apply", ["art-113-pt-b"]),
    "annex_iii": ("2027-12-02", "2026-08-02",
                  "Pflichten für Hochrisiko-Systeme nach Anhang III gelten",
                  "Obligations for Annex III high-risk systems apply", ["art-113-pt-c-i"]),
    "transparency": ("2026-08-02", None, "Transparenzpflichten nach Art. 50 gelten",
                     "Transparency obligations under Art. 50 apply", ["art-113"]),
    "marking_legacy": ("2026-12-02", None,
                       "Kennzeichnung nach Art. 50 Abs. 2 für Systeme, die vor dem 2.8.2026 in "
                       "Verkehr gebracht wurden",
                       "Art. 50(2) marking for systems placed on the market before 2 Aug 2026",
                       ["art-111-4"]),
    "annex_i": ("2028-08-02", "2027-08-02",
                "Pflichten für Hochrisiko-Produkte nach Art. 6 Abs. 1 (Anhang I) gelten",
                "Obligations for Art. 6(1) high-risk products (Annex I) apply",
                ["art-113-pt-c-ii"]),
}
NEW_PROHIBITIONS = {"art-5-1-ba", "art-5-1-bb", "art-5-1a", "art-5-1b"}

DATES_NOTE = {
    "de": "Daten nach der konsolidierten Fassung vom 27.07.2026 (inkl. VO (EU) 2026/1744, "
          "„Digital Omnibus“). „Bisher“ nennt das Datum des ursprünglichen Texts von 2024.",
    "en": "Dates per the consolidated version of 27 July 2026 (incl. Regulation (EU) 2026/1744, "
          "the 'Digital Omnibus'). 'Previously' gives the date in the original 2024 text.",
}


def dates(category: str, transparency: list[str], facts: Facts, lang: str,
          prohibited_citations: list[str] = ()) -> list[dict]:
    if category == "out_of_scope":
        return []
    keys = ["prohibitions"] if category == "prohibited" else ["literacy"]
    if category == "prohibited" and NEW_PROHIBITIONS & set(prohibited_citations):
        keys.append("new_prohibitions")
    if facts.is_gpai_model:
        keys.append("gpai")
    if category == "high_risk":
        keys.append("annex_i" if facts.safety_component_or_annex_i_product else "annex_iii")
    if transparency and category != "prohibited":
        keys.append("transparency")
        if "art-50-2" in transparency:
            keys.append("marking_legacy")
    rows = []
    for k in keys:
        date, original, de, en, cites = DATE_ROWS[k]
        rows.append({"what": de if lang == "de" else en, "date": date, "original": original,
                     "version": VERSION, "citations": cites})
    return sorted(rows, key=lambda r: r["date"])
