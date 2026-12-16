"""The risk-check workflow as a LangGraph state machine.

extract → followup ─(questions)→ END
                  └→ scope ─(out of scope)→ compile
                          └→ prohibited ─(prohibited)→ compile
                                       └→ high_risk → transparency → compile → END
"""

import logging
import operator
import time
from collections.abc import Iterator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from kompass.lang import detect_lang
from kompass.llm import LLMError
from kompass.risk import nodes
from kompass.risk.legal import DATES_NOTE, category_of, dates, incomplete_checks, obligations
from kompass.risk.models import CheckResult, Facts, Report

log = logging.getLogger("kompass.risk")

CHECKS = ["scope", "prohibited", "high_risk", "transparency"]
MAX_DESCRIPTION, MAX_ANSWERS, MAX_ANSWER = 4000, 3, 500

DISCLAIMER = {
    "de": "Automatische Ersteinschätzung, keine Rechtsberatung. Prüfen Sie das Ergebnis anhand "
          "der zitierten Vorschriften.",
    "en": "Automated first assessment, not legal advice. Check the result against the cited "
          "provisions.",
}
UNKNOWN = {"de": "Nicht angegeben: {}", "en": "Not specified: {}"}
GPAI_NOTE = {
    "de": "Für das zugrunde liegende KI-Modell mit allgemeinem Verwendungszweck gelten eigene "
          "Pflichten des Modellanbieters (Art. 53, bei systemischem Risiko zusätzlich Art. 55).",
    "en": "The underlying general-purpose AI model is subject to separate obligations of the "
          "model provider (Art. 53; additionally Art. 55 if it has systemic risk).",
}
ERRORS = {
    "empty": {"de": "Bitte beschreiben Sie das KI-System (Beschreibung fehlt).",
              "en": "Please describe the AI system (description missing)."},
    "long": {"de": "Die Beschreibung darf höchstens 4000 Zeichen lang sein.",
             "en": "The description must be at most 4000 characters."},
    "answers": {"de": "Höchstens 3 Antworten, je höchstens 500 Zeichen.",
                "en": "At most 3 answers, each at most 500 characters."},
}


def _merge(a: dict, b: dict) -> dict:
    return {**a, **b}


class RiskState(TypedDict, total=False):
    description: str
    answers: list[dict]
    lang: str
    facts: Facts
    questions: list[str]
    checks: Annotated[dict, _merge]
    tokens: Annotated[int, operator.add]
    report: dict


def prepare_risk(description: str, answers: list[dict] | None,
                 lang: str | None) -> tuple[str, list[dict], str]:
    desc = (description or "").strip()
    lang = lang if lang in DISCLAIMER else detect_lang(desc)
    if not desc:
        raise ValueError(ERRORS["empty"][lang])
    if len(desc) > MAX_DESCRIPTION:
        raise ValueError(ERRORS["long"][lang])
    answers = list(answers or [])
    if len(answers) > MAX_ANSWERS or any(
            len(str(a.get("a", ""))) > MAX_ANSWER or len(str(a.get("q", ""))) > MAX_ANSWER
            for a in answers):
        raise ValueError(ERRORS["answers"][lang])
    clean = [{"q": str(a.get("q", "")).strip(), "a": str(a.get("a", "")).strip()}
             for a in answers]
    return desc, clean, lang


def build_graph(deps: nodes.Deps):
    def extract(state):
        return nodes.extract(state, deps)

    def followup(state):
        return nodes.followup(state, deps)

    def make_check(name):
        def check(state):
            result, tokens = nodes.run_check_with_usage(name, state, deps)
            return {"checks": {name: result}, "tokens": tokens}
        return check

    def compile_(state):
        return {"report": compile_report(state)}

    g = StateGraph(RiskState)
    g.add_node("extract", extract)
    g.add_node("followup", followup)
    for name in CHECKS:
        g.add_node(name, make_check(name))
    g.add_node("compile", compile_)

    g.add_edge(START, "extract")
    g.add_edge("extract", "followup")
    g.add_conditional_edges("followup", lambda s: END if s.get("questions") else "scope",
                            [END, "scope"])
    g.add_conditional_edges(
        "scope", lambda s: "compile" if s["checks"]["scope"].verdict == "out_of_scope"
        else "prohibited", ["compile", "prohibited"])
    g.add_conditional_edges(
        "prohibited", lambda s: "compile" if s["checks"]["prohibited"].verdict == "prohibited"
        else "high_risk", ["compile", "high_risk"])
    g.add_edge("high_risk", "transparency")
    g.add_edge("transparency", "compile")
    g.add_edge("compile", END)
    return g.compile()


def compile_report(state: dict) -> dict:
    lang, facts = state["lang"], state["facts"]
    done: dict[str, CheckResult] = dict(state.get("checks") or {})
    checks = [done.get(name) or CheckResult(check=name, verdict="unclear", skipped=True)
              for name in CHECKS]
    by_name = {c.check: c for c in checks}
    category = category_of(by_name)
    transparency = by_name["transparency"].applicable if not by_name["transparency"].skipped \
        else []
    assumptions = [a for c in checks for a in c.assumptions]
    assumptions += [UNKNOWN[lang].format(m) for m in facts.missing]
    gpai_note = None
    if facts.is_gpai_model and category != "out_of_scope":
        gpai_note = {"text": GPAI_NOTE[lang],
                     "citations": ["art-53-1"] + (["art-55-1"] if facts.gpai_systemic_risk
                                                  else [])}
    return Report(
        lang=lang, category=category, facts=facts, checks=checks,
        obligations=obligations(category, transparency, facts.role, facts, lang),
        dates=dates(category, transparency, facts, lang,
                    prohibited_citations=by_name["prohibited"].citations),
        dates_note=DATES_NOTE[lang],
        gpai_note=gpai_note, assumptions=list(dict.fromkeys(assumptions)),
        incomplete=incomplete_checks(by_name, category),
        disclaimer=DISCLAIMER[lang],
    ).model_dump()


def _error_report(lang: str, facts: Facts | None) -> dict:
    return Report(lang=lang, category="unclear", facts=facts or Facts(), checks=[],
                  obligations=[], dates=[], dates_note=DATES_NOTE[lang], assumptions=[],
                  disclaimer=DISCLAIMER[lang], error="llm_unavailable").model_dump()


def run_stream(description: str, answers: list[dict], lang: str,
               deps: nodes.Deps) -> Iterator[tuple[str, dict]]:
    """Yield ("stage", {"stage": node}) after each completed step, then ("followup", ...) or
    ("report", ...). Inputs must already be validated by `prepare_risk`. Writes one
    metadata-only log record."""
    start = time.perf_counter()
    meta = {"lang": lang, "tokens": 0, "category": None, "verdicts": {}, "questions": 0,
            "error_type": None}
    state: dict = {"description": description, "answers": answers, "lang": lang,
                   "checks": {}, "tokens": 0}
    final: tuple[str, dict]
    try:
        for update in build_graph(deps).stream(state, stream_mode="updates"):
            for node, delta in update.items():
                delta = delta or {}
                if "checks" in delta:
                    state["checks"] = {**state["checks"], **delta["checks"]}
                state["tokens"] += delta.get("tokens", 0)
                state.update({k: v for k, v in delta.items() if k not in ("checks", "tokens")})
                if node != "followup":
                    yield "stage", {"stage": node}
        if state.get("questions"):
            meta["questions"] = len(state["questions"])
            final = ("followup", {"questions": state["questions"]})
        else:
            report = state["report"]
            meta["category"] = report["category"]
            final = ("report", report)
    except LLMError:
        meta["error_type"] = "llm_unavailable"
        final = ("report", _error_report(lang, state.get("facts")))
    meta["tokens"] = state["tokens"]
    meta["verdicts"] = {n: c.verdict for n, c in state["checks"].items()}
    meta["latency_ms"] = round((time.perf_counter() - start) * 1000)
    log.info("risk", extra=meta)
    yield final
