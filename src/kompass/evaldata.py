"""The evaluation set: item schemas, grouped dev/test split, and the freeze of the test split.

Items that paraphrase each other (DE/EN versions, scenario variants) share a `group`; a group is
entirely in dev or entirely in test, so no test item has a near-copy in dev. Seed items shaped
the retrieval rules during development, so they are always dev.
"""

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

CATEGORIES = {"prohibited", "high_risk", "transparency", "minimal", "out_of_scope", "unclear"}
TEST_SHARE = 4  # groups with sha256(group) % 10 < 4 are test (about 40 %)


class QAItem(BaseModel):
    id: str
    group: str
    lang: Literal["de", "en"]
    question: str
    kind: Literal["answerable", "unanswerable", "adversarial"]
    evidence: list[list[str]]  # alternative sufficient evidence sets; empty if unanswerable
    key_points: list[str] = []
    source: Literal["seed", "new"]
    verified: bool = False
    type: Literal["definition", "list", "other"] = "other"  # what kind of evidence it needs
    round: int = 1  # 1 = Plan 5 set; 2 = items added in Plan 6
    split: Literal["dev", "test"] | None = None  # explicit split (round 2); else by group hash


class RiskItem(BaseModel):
    id: str
    group: str
    lang: Literal["de", "en"]
    description: str
    answers: list[dict] = []  # follow-up answers, used in order for whatever is asked
    variant: Literal["full", "partial", "unknown", "contradictory"]
    gold_category: str
    acceptable: list[str] = []  # other defensible categories
    key_provisions: list[str] = []
    note: str = ""  # what exactly is graded, where a separate finding could be confused with it
    source: Literal["seed", "new"]
    verified: bool = False
    round: int = 1
    split: Literal["dev", "test"] | None = None


def _load(path: Path, model):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [model(**json.loads(line)) for line in lines if line.strip()]


def load_qa(path) -> list[QAItem]:
    return _load(path, QAItem)


def load_risk(path) -> list[RiskItem]:
    return _load(path, RiskItem)


def split_of(item: QAItem | RiskItem) -> Literal["dev", "test"]:
    if item.split is not None:
        return item.split
    if item.source == "seed":
        return "dev"
    h = int(hashlib.sha256(item.group.encode()).hexdigest(), 16)
    return "test" if h % 10 < TEST_SHARE else "dev"


def select(items: list, split: str, verified_only: bool, round_: int | None = None) -> list:
    return [i for i in items if split_of(i) == split and (i.verified or not verified_only)
            and (round_ is None or i.round == round_)]


# Fields that do not change what an item tests (bookkeeping added after the round-1 freeze).
UNHASHED = {"verified", "type", "round", "split"}


def _digest(items: list) -> str:
    """sha256 of the test items' content. `verified` is excluded: marking an item as checked
    does not change it; editing a label does, and then requires a deliberate re-freeze."""
    rows = sorted((i.model_dump(exclude=UNHASHED) for i in items if split_of(i) == "test"),
                  key=lambda r: r["id"])
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def freeze_hashes(qa: list[QAItem], risk: list[RiskItem]) -> dict[str, str]:
    """One fingerprint per round's test split; round 2 appears once it has test items."""
    out = {"qa": _digest([i for i in qa if i.round == 1]),
           "risk": _digest([i for i in risk if i.round == 1])}
    for name, items in (("qa_r2", qa), ("risk_r2", risk)):
        r2 = [i for i in items if i.round == 2 and split_of(i) == "test"]
        if r2:
            out[name] = _digest(r2)
    return out
