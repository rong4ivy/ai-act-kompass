import json
from pathlib import Path

import pytest

from kompass.models import Hit
from kompass.seed_eval import seed_metrics


class ScriptedRetriever:
    def __init__(self, by_query):
        self.by_query = by_query

    def search(self, query, lang, k=8):
        return [Hit(id=i, score=1.0) for i in self.by_query[query]] + [
            Hit(id="gold-b", score=0.0, via="ref")]  # ref expansion never counts


def test_seed_metrics():
    items = [{"q": "a", "lang": "en", "gold": ["gold-a"]},
             {"q": "b", "lang": "de", "gold": ["gold-b"]}]
    r = ScriptedRetriever({"a": ["x", "gold-a"], "b": ["y", "z"]})
    m = seed_metrics(items, r)
    assert m == {"recall@8": pytest.approx(0.5), "mrr": pytest.approx(0.25), "n": 2}


def test_seed_file_is_valid_and_bilingual():
    root = Path(__file__).resolve().parents[1]
    items = [json.loads(line) for line in (root / "eval/seed_qa.jsonl").open()]
    assert len(items) == 12
    assert sorted(i["lang"] for i in items).count("de") == 6
    assert all(i["gold"] for i in items)


# --- risk seed ------------------------------------------------------------------------------------
from kompass.seed_eval import risk_seed_metrics  # noqa: E402


def test_risk_seed_metrics_answers_followups_with_unknown():
    calls = []

    def runner(description, answers, lang):
        calls.append((description, answers, lang))
        if description == "chatbot" and not answers:
            return "followup", {"questions": ["Who uses it?", "Where?"]}
        return "report", {"category": {"chatbot": "transparency", "cv": "minimal",
                                       "spam": "minimal"}[description]}

    items = [{"description": "chatbot", "lang": "en", "gold": "transparency"},
             {"description": "cv", "lang": "de", "gold": "high_risk"},
             {"description": "spam", "lang": "en", "gold": "minimal"}]
    m = risk_seed_metrics(items, runner)
    assert m["n"] == 3 and m["accuracy"] == pytest.approx(2 / 3)
    assert m["confusion"] == {"transparency": {"transparency": 1}, "high_risk": {"minimal": 1},
                              "minimal": {"minimal": 1}}
    assert calls[1] == ("chatbot", [{"q": "Who uses it?", "a": "unknown"},
                                    {"q": "Where?", "a": "unknown"}], "en")


def test_risk_seed_file():
    root = Path(__file__).resolve().parents[1]
    items = [json.loads(line) for line in (root / "eval/risk_seed.jsonl").open()]
    assert len(items) == 8
    assert sorted(i["lang"] for i in items) == ["de"] * 4 + ["en"] * 4
    cats = {"prohibited", "high_risk", "transparency", "minimal", "out_of_scope"}
    assert all(i["gold"] in cats and i["description"] for i in items)
    from kompass.corpus import Corpus

    corpus = Corpus.load(root / "data/corpus")
    assert all(corpus.exists(a) for i in items for a in i["key"])
