"""Retrieval-only smoke evaluation on the small seed set (no API key needed).

recall@k = mean over items of |gold ∩ top-k search hits| / |gold|
mrr      = mean over items of 1 / rank of the first gold hit (0 if none in top-k)
Units added by cross-reference expansion (via="ref") are not ranked and do not count.
"""

import json
from pathlib import Path

K = 8


def load_items(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def seed_metrics(items: list[dict], retriever) -> dict:
    recall = rr = 0.0
    for item in items:
        ranked = [h.id for h in retriever.search(item["q"], item["lang"], k=K) if h.via == "search"]
        gold = set(item["gold"])
        recall += len(gold & set(ranked[:K])) / len(gold)
        rr += next((1 / r for r, uid in enumerate(ranked[:K], 1) if uid in gold), 0.0)
    n = len(items)
    return {"recall@8": recall / n, "mrr": rr / n, "n": n}


UNKNOWN_ANSWER = "unknown"


def risk_seed_metrics(items: list[dict], runner) -> dict:
    """Category accuracy of the risk check on seed scenarios.

    `runner(description, answers, lang)` returns ("followup", {"questions"}) or
    ("report", report). Follow-up questions are answered with "unknown" once, so every
    scenario ends in a report.
    """
    confusion: dict[str, dict[str, int]] = {}
    correct = 0
    for item in items:
        kind, data = runner(item["description"], [], item["lang"])
        if kind == "followup":
            answers = [{"q": q, "a": UNKNOWN_ANSWER} for q in data["questions"]]
            kind, data = runner(item["description"], answers, item["lang"])
        pred = data["category"]
        row = confusion.setdefault(item["gold"], {})
        row[pred] = row.get(pred, 0) + 1
        correct += pred == item["gold"]
    return {"accuracy": correct / len(items), "n": len(items), "confusion": confusion}
