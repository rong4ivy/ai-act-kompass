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
