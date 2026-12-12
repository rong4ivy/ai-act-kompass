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
