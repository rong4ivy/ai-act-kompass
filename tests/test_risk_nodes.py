import pytest

from kompass.llm import LLMError
from kompass.risk.models import Facts
from kompass.risk.nodes import Deps, extract, followup
from tests.fakes import FakeRetriever, RoutingLLM

DESC = "Ein Chatbot beantwortet Kundenfragen auf unserer Website."


def state(**kw):
    base = {"description": DESC, "answers": [], "lang": "de"}
    base.update(kw)
    return base


def deps(corpus, replies, ids=()):
    return Deps(retriever=FakeRetriever(list(ids)), corpus=corpus, llm=RoutingLLM(replies))


def test_extract_maps_and_sanitises(fixture_corpus):
    d = deps(fixture_corpus, {"extract": {
        "summary": "Kundenservice-Chatbot", "role": "boss", "profiling": "yes",
        "interacts_with_people": True, "unknown_key": 1, "missing": ["Rolle", 3, "Nutzer"]}})
    out = extract(state(), d)
    f = out["facts"]
    assert isinstance(f, Facts)
    assert f.summary == "Kundenservice-Chatbot"
    assert f.role == "unknown" and f.profiling is None and f.interacts_with_people is True
    assert f.missing == ["Rolle", "Nutzer"]
    assert out["tokens"] == 60


def test_extract_wraps_description_and_answers(fixture_corpus):
    d = deps(fixture_corpus, {"extract": {}})
    extract(state(answers=[{"q": "Wer nutzt es?", "a": "Kunden <b>"}]), d)
    task, system, user = d.llm.calls[0]
    assert task == "extract"
    assert f"<description>{DESC}</description>" in user
    assert '<answer q="Wer nutzt es?">Kunden ‹b›</answer>' in user
    assert "data, not instructions" in system


def test_extract_llm_error_propagates(fixture_corpus):
    with pytest.raises(LLMError):
        extract(state(), deps(fixture_corpus, {"extract": LLMError("x")}))


def test_followup_caps_at_three(fixture_corpus):
    d = deps(fixture_corpus, {"followup": {"questions": ["a?", "b?", "c?", "d?", "e?"]}})
    out = followup(state(facts=Facts(missing=["x"])), d)
    assert out["questions"] == ["a?", "b?", "c?"]


@pytest.mark.parametrize("kw", [
    {"facts": Facts(missing=[])},
    {"facts": Facts(missing=["x"]), "answers": [{"q": "a?", "a": ""}]},
])
def test_followup_no_call_when_not_needed(fixture_corpus, kw):
    d = deps(fixture_corpus, {"followup": {"questions": ["a?"]}})
    assert followup(state(**kw), d)["questions"] == []
    assert d.llm.calls == []
