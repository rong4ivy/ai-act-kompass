"""Metric definitions of the evaluation, on fakes (no models, no API)."""

import pytest

from kompass.evaldata import QAItem, RiskItem
from kompass.models import Answer, Claim, Hit


def qa(id_, evidence, kind="answerable", lang="en", group=None):
    return QAItem(id=id_, group=group or id_, lang=lang, question=f"q {id_}", kind=kind,
                  evidence=evidence, source="new")


class ScriptedRetriever:
    """Returns fixed hits per question; `config` provides the context budget."""

    def __init__(self, hits, corpus):
        from kompass.retrieve import RetrievalConfig

        self.hits, self.corpus, self.config = hits, corpus, RetrievalConfig()

    def search(self, query, lang, k=8):
        return self.hits[query]


def test_retrieval_metrics_hand_computed(fixture_corpus):
    from kompass.evaluate import retrieval_metrics

    items = [qa("a", [["art-50-1"]]), qa("b", [["art-50-4", "art-50-1"], ["art-6-2"]]),
             qa("c", [], kind="unanswerable")]
    hits = {"q a": [Hit(id="art-50-4", score=1), Hit(id="art-50-1", score=1)],
            "q b": [Hit(id="art-50-4", score=1), Hit(id="art-50-1", score=0, via="sibling")],
            "q c": [Hit(id="art-50-4", score=1)]}
    m = retrieval_metrics(items, ScriptedRetriever(hits, fixture_corpus), fixture_corpus)
    assert m["n"] == 2  # unanswerable items have no evidence to find
    # a: rank 2 -> rr 0.5, recall 1; b: best set {50-4, 50-1}: search found 50-4 -> recall 0.5,
    # rr 1; the sibling completes the set in the final context -> covered
    assert m["recall@8"] == pytest.approx(0.75)
    assert m["mrr"] == pytest.approx(0.75)
    assert m["evidence_coverage"] == pytest.approx(1.0)
    assert set(m["by_lang"]) == {"en"}


def test_wilson_interval():
    from kompass.evaluate import wilson

    lo, hi = wilson(7, 8)
    assert (round(lo, 2), round(hi, 2)) == (0.53, 0.98)
    assert wilson(0, 0) == (0.0, 1.0)


def test_group_bootstrap_is_deterministic_and_brackets_the_mean():
    from kompass.evaluate import group_bootstrap

    values = {"g1": [1.0, 1.0], "g2": [0.0], "g3": [1.0], "g4": [0.0, 1.0]}
    a, b = group_bootstrap(values), group_bootstrap(values)
    assert a == b and a[0] <= 4 / 6 <= a[1]


def _answer(abstained, claims=()):
    return Answer(question_lang="en", text="t", citations=[c.citations[0] for c in claims],
                  abstained=abstained, retrieved=[], claims=list(claims))


def test_answer_metrics_definitions(fixture_corpus):
    from kompass.evaluate import answer_metrics

    good = Claim(text="ok", citations=["art-50-1"], quote="q")
    bad = Claim(text="wrong", citations=["art-50-4"], quote="q")
    items = [qa("a", [["art-50-1"]]), qa("b", [["art-6-2"]]), qa("u", [], kind="unanswerable")]
    script = {"q a": _answer(False, [good, bad]), "q b": _answer(True), "q u": _answer(True)}

    def judge(claim, passage):
        return "supported" if claim == "ok" else "not_supported"

    m = answer_metrics(items, lambda it: script[it.question], judge, fixture_corpus, repeat=2)
    assert m["runs"] == 6
    assert m["answer_rate"] == pytest.approx(0.5)      # answerable: a answered, b abstained
    assert m["abstain_correct"] == pytest.approx(1.0)  # unanswerable abstained
    assert m["claim_support_rate"] == pytest.approx(0.5)
    assert m["unsupported_claim_rate"] == pytest.approx(0.5)
    assert m["evidence_hit"] == pytest.approx(1.0)     # answered item cites its evidence
    assert m["consistency"] == pytest.approx(1.0)      # same abstain decision in both repeats


def risk(id_, gold, acceptable=(), answers=()):
    return RiskItem(id=id_, group=id_, lang="en", description=f"d {id_}", variant="full",
                    gold_category=gold, acceptable=list(acceptable),
                    answers=[{"q": "", "a": a} for a in answers], source="new")


def test_risk_metrics_and_dangerous_errors():
    from kompass.evaluate import risk_metrics

    items = [risk("p", "prohibited"), risk("h", "high_risk"), risk("m", "minimal"),
             risk("x", "prohibited", acceptable=["unclear"]),
             risk("f", "high_risk", answers=["yes"])]
    pred = {"d p": "minimal", "d h": "transparency", "d m": "minimal", "d x": "unclear",
            "d f": "high_risk"}
    seen_answers = {}

    def runner(description, answers, lang):
        if description == "d f" and not answers:
            return "followup", {"questions": ["Who decides?"]}
        seen_answers[description] = answers
        return "report", {"category": pred[description]}

    m = risk_metrics(items, runner, repeat=1)
    assert m["accuracy"] == pytest.approx(3 / 5)  # m, x (acceptable unclear), f
    assert m["dangerous"] == 2                    # prohibited->minimal, high_risk->transparency
    assert m["dangerous_rate"] == pytest.approx(2 / 5)
    assert m["unclear_rate"] == pytest.approx(1 / 5)
    assert seen_answers["d f"] == [{"q": "Who decides?", "a": "yes"}]
    assert m["confusion"]["prohibited"] == {"minimal": 1, "unclear": 1}


def test_llm_runs_need_confirmation(monkeypatch):
    from typer.testing import CliRunner

    from kompass import cli

    monkeypatch.setattr(cli, "_load", lambda rerank: (_ for _ in ()).throw(AssertionError))
    res = CliRunner().invoke(cli.app, ["eval", "qa", "--split", "dev"])
    assert res.exit_code != 0 and "estimated cost" in res.output.lower()


def test_judge_retries_transient_errors(monkeypatch):
    from kompass import evaluate
    from kompass.llm import LLMError

    monkeypatch.setattr(evaluate.time, "sleep", lambda s: None)
    calls = []

    class Flaky:
        def complete_json(self, system, user):
            calls.append(1)
            if len(calls) < 3:
                raise LLMError("SDKError")
            return {"label": "supported"}, {}

    assert evaluate.make_judge(Flaky())("c", "p") == "supported" and len(calls) == 3


def test_judge_gives_error_label_after_retries(monkeypatch):
    from kompass import evaluate
    from kompass.llm import LLMError

    monkeypatch.setattr(evaluate.time, "sleep", lambda s: None)

    class Down:
        def complete_json(self, system, user):
            raise LLMError("SDKError")

    assert evaluate.make_judge(Down())("c", "p") == "error"


def test_judge_called_once_per_passage_and_errors_counted(fixture_corpus):
    from kompass.evaluate import answer_metrics

    cl = Claim(text="x", citations=["art-50-1", "art-50-4"], quote="q")
    calls = []

    def judge(claim, passage):
        calls.append(passage)
        return "error"

    m = answer_metrics([qa("a", [["art-50-1"]])], lambda it: _answer(False, [cl]), judge,
                       fixture_corpus)
    assert len(calls) == 2 and m["judge_errors"] == 1 and m["claims"] == 1


def test_retrieval_metrics_by_type_and_latency(fixture_corpus):
    from kompass.evaldata import QAItem
    from kompass.evaluate import retrieval_metrics

    items = [QAItem(id="d", group="d", lang="en", question="q d", kind="answerable",
                    evidence=[["art-50-1"]], source="new", type="definition"),
             QAItem(id="l", group="l", lang="en", question="q l", kind="answerable",
                    evidence=[["art-6-2"]], source="new", type="list")]
    hits = {"q d": [Hit(id="art-50-1", score=1)], "q l": [Hit(id="art-50-4", score=1)]}
    m = retrieval_metrics(items, ScriptedRetriever(hits, fixture_corpus), fixture_corpus)
    assert m["by_type"] == {"definition": 1.0, "list": 0.0}
    assert m["search_ms_p50"] >= 0 and m["search_ms_p95"] >= m["search_ms_p50"]
