import logging

import pytest

from kompass.llm import LLMError
from kompass.risk.graph import prepare_risk, run_stream
from kompass.risk.nodes import Deps
from tests.fakes import FakeRetriever, RoutingLLM

CHATBOT = "Ein Chatbot beantwortet Kundenfragen auf unserer Website. GEHEIM-SYSTEM-7."
NEG = {
    "check:scope": {"verdict": "in_scope", "reasoning": "KI-System.", "citations": ["art-3-pt-1"]},
    "check:prohibited": {"verdict": "not_prohibited", "reasoning": "-", "citations": []},
    "check:high_risk": {"verdict": "not_high_risk", "reasoning": "Nicht Anhang III.",
                        "citations": ["art-6-2"]},
    "check:transparency": {"applicable": ["art-50-1"], "reasoning": "Interaktion.",
                           "citations": ["art-50-1"]},
}


def run(corpus, replies, answers=(), lang="de", desc=CHATBOT):
    llm = RoutingLLM(replies)
    # art-6-2 is "retrieved" for every check, so it is shown and may be cited by any check
    deps = Deps(retriever=FakeRetriever(["art-6-2"]), corpus=corpus, llm=llm)
    events = list(run_stream(desc, list(answers), lang, deps))
    return events, llm


def extract_reply(**kw):
    base = {"summary": "Customer-service chatbot", "role": "provider",
            "interacts_with_people": True, "missing": []}
    base.update(kw)
    return base


def test_followup_round(fixture_corpus):
    events, llm = run(fixture_corpus, {
        "extract": extract_reply(missing=["Wer sind die Nutzer?"]),
        "followup": {"questions": ["Wer nutzt den Chatbot?", "Wird er in der EU genutzt?"]}})
    assert events[-1] == ("followup", {"questions": ["Wer nutzt den Chatbot?",
                                                     "Wird er in der EU genutzt?"]})
    assert not any(t.startswith("check:") for t in llm.tasks())


def test_full_run_transparency(fixture_corpus):
    events, llm = run(fixture_corpus, {"extract": extract_reply(), **NEG},
                      answers=[{"q": "Wer?", "a": "Kunden"}])
    kind, report = events[-1]
    assert kind == "report" and report["error"] is None
    # art-5 is not in the fixture corpus, so the prohibited check is uncited -> unclear
    assert report["checks"][1]["verdict"] == "unclear"
    assert report["category"] == "unclear"
    assert [s["stage"] for k, s in events if k == "stage"] == [
        "extract", "scope", "prohibited", "high_risk", "transparency", "compile"]


def test_full_run_category_transparency_with_cited_prohibited_check(fixture_corpus):
    replies = {"extract": extract_reply(), **NEG}
    replies["check:prohibited"] = {"verdict": "not_prohibited", "reasoning": "-",
                                   "citations": ["art-6-2"]}  # shown via retrieval
    events, _ = run(fixture_corpus, replies)
    report = events[-1][1]
    assert report["category"] == "transparency"
    cites = {c for g in report["obligations"] for it in g["items"] for c in it["citations"]}
    assert "art-50-1" in cites and "art-4-1" in cites
    assert "2026-08-02" in {d["date"] for d in report["dates"]}
    assert "Digital Omnibus" in report["dates_note"]
    assert report["disclaimer"].startswith("Automatische Ersteinschätzung")


def test_prohibited_skips_later_checks(fixture_corpus):
    replies = {"extract": extract_reply(emotion_recognition=True), **NEG}
    replies["check:prohibited"] = {"verdict": "prohibited", "reasoning": "x",
                                   "citations": ["art-6-2"]}
    events, llm = run(fixture_corpus, replies)
    report = events[-1][1]
    assert report["category"] == "prohibited"
    skipped = {c["check"]: c["skipped"] for c in report["checks"]}
    assert skipped == {"scope": False, "prohibited": False, "high_risk": True,
                       "transparency": True}
    assert "check:high_risk" not in llm.tasks() and "check:transparency" not in llm.tasks()


def test_empty_answers_conclude_with_assumptions(fixture_corpus):
    replies = {"extract": extract_reply(missing=["Nutzerkreis"]), **NEG}
    events, llm = run(fixture_corpus, replies, answers=[{"q": "Wer?", "a": ""}])
    assert events[-1][0] == "report"
    assert "followup" not in llm.tasks()
    assert any("Nutzerkreis" in a for a in events[-1][1]["assumptions"])


def test_llm_error_mid_graph(fixture_corpus):
    replies = {"extract": extract_reply(), **NEG, "check:high_risk": LLMError("down")}
    events, _ = run(fixture_corpus, replies)
    kind, report = events[-1]
    assert kind == "report"
    assert report["error"] == "llm_unavailable" and report["checks"] == []
    assert report["category"] == "unclear"


def test_privacy_and_metadata_log(fixture_corpus, caplog):
    caplog.set_level(logging.DEBUG)
    run(fixture_corpus, {"extract": extract_reply(), **NEG})
    for rec in caplog.records:
        assert "GEHEIM-SYSTEM-7" not in rec.getMessage()
        assert all("GEHEIM-SYSTEM-7" not in str(v) for v in vars(rec).values())
    (rec,) = [r for r in caplog.records if r.name == "kompass.risk"]
    for field in ("lang", "latency_ms", "tokens", "category", "verdicts", "questions",
                  "error_type"):
        assert hasattr(rec, field)
    assert rec.tokens > 0


def test_gpai_note(fixture_corpus):
    replies = {"extract": extract_reply(is_gpai_model=True, gpai_systemic_risk=True), **NEG}
    report = run(fixture_corpus, replies, lang="en")[0][-1][1]
    assert report["gpai_note"]["citations"] == ["art-53-1", "art-55-1"]


@pytest.mark.parametrize("desc,answers,msg", [
    ("", [], "Beschreibung"),
    ("x" * 4001, [], "4000"),
    ("ok", [{"q": "a", "a": "b"}] * 4, "3"),
    ("ok", [{"q": "a", "a": "b" * 501}], "500"),
])
def test_prepare_risk_rejects(desc, answers, msg):
    with pytest.raises(ValueError, match=msg):
        prepare_risk(desc, answers, "de")


def test_prepare_risk_detects_lang():
    assert prepare_risk("  Our tool screens job applicants.  ", None, None) == (
        "Our tool screens job applicants.", [], "en")


def test_compile_report_shows_new_prohibition_date():
    from kompass.risk.graph import compile_report
    from kompass.risk.models import CheckResult, Facts

    state = {"lang": "en", "facts": Facts(), "checks": {
        "scope": CheckResult(check="scope", verdict="in_scope", citations=["art-2-1"]),
        "prohibited": CheckResult(check="prohibited", verdict="prohibited",
                                  citations=["art-5-1-ba"])}}
    report = compile_report(state)
    assert report["category"] == "prohibited"
    assert "2026-12-02" in {d["date"] for d in report["dates"]}


def test_report_lists_incomplete_checks():
    from kompass.risk.graph import compile_report
    from kompass.risk.models import CheckResult, Facts

    checks = {"scope": CheckResult(check="scope", verdict="in_scope", citations=["art-2-1"]),
              "prohibited": CheckResult(check="prohibited", verdict="unclear"),
              "high_risk": CheckResult(check="high_risk", verdict="high_risk",
                                       citations=["annex-iii-4-a"]),
              "transparency": CheckResult(check="transparency", verdict="not_applicable",
                                          citations=["art-50-1"])}
    r = compile_report({"lang": "de", "facts": Facts(role="provider"), "checks": checks})
    assert r["category"] == "high_risk" and r["incomplete"] == ["prohibited"]
