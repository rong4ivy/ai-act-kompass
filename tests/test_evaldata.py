"""The evaluation set: valid items, grouped splits without leakage, frozen test split."""

from pathlib import Path

import pytest

from kompass.evaldata import CATEGORIES, freeze_hashes, load_qa, load_risk, select, split_of

ROOT = Path(__file__).resolve().parents[1]
QA, RISK = ROOT / "eval/qa.jsonl", ROOT / "eval/risk.jsonl"
BUILT = (ROOT / "data/corpus/units.en.jsonl").exists()


@pytest.fixture(scope="module")
def corpus():
    from kompass.corpus import Corpus

    return Corpus.load(ROOT / "data/corpus")


@pytest.mark.skipif(not BUILT, reason="corpus not built")
def test_items_validate(corpus):
    qa, risk = load_qa(QA), load_risk(RISK)
    assert len(qa) >= 90 and len(risk) >= 35
    assert len({i.id for i in qa}) == len(qa) and len({i.id for i in risk}) == len(risk)
    for item in qa:
        for evidence_set in item.evidence:
            assert evidence_set, item.id
            for uid in evidence_set:
                assert corpus.exists(uid), (item.id, uid)
        assert (item.kind == "unanswerable") == (not item.evidence), item.id
    for item in risk:
        assert item.gold_category in CATEGORIES and set(item.acceptable) <= CATEGORIES
        for uid in item.key_provisions:
            assert corpus.exists(uid), (item.id, uid)


def test_every_language_and_kind_is_covered():
    qa, risk = load_qa(QA), load_risk(RISK)
    assert {i.lang for i in qa} == {"de", "en"} == {i.lang for i in risk}
    assert {i.kind for i in qa} == {"answerable", "unanswerable", "adversarial"}
    assert {i.variant for i in risk} == {"full", "partial", "unknown", "contradictory"}
    assert {i.gold_category for i in risk} >= CATEGORIES - {"unclear"}


def test_groups_never_cross_splits():
    for items in (load_qa(QA), load_risk(RISK)):
        by_group: dict[str, set[str]] = {}
        for item in items:
            by_group.setdefault(item.group, set()).add(split_of(item))
        assert all(len(s) == 1 for s in by_group.values())
        assert {s for v in by_group.values() for s in v} == {"dev", "test"}


def test_seed_items_are_dev_only():
    for items in (load_qa(QA), load_risk(RISK)):
        seeds = [i for i in items if i.source == "seed"]
        assert seeds and all(split_of(i) == "dev" for i in seeds)


def test_split_is_deterministic_by_group():
    qa = load_qa(QA)
    assert [split_of(i) for i in qa] == [split_of(i) for i in load_qa(QA)]


def test_select_filters_split_and_verification():
    qa = load_qa(QA)
    dev = select(qa, "dev", verified_only=False)
    assert dev and all(split_of(i) == "dev" for i in dev)
    assert all(i.verified for i in select(qa, "test", verified_only=True))


def test_test_split_is_frozen():
    recorded = dict(line.split() for line in
                    (ROOT / "eval/FROZEN.sha256").read_text().splitlines() if line.strip())
    assert freeze_hashes(load_qa(QA), load_risk(RISK)) == recorded, \
        "test split changed: re-freeze deliberately with `python eval/split.py --freeze`"


def test_explicit_split_overrides_the_hash():
    from kompass.evaldata import QAItem

    test_group = next(i.group for i in load_qa(QA) if split_of(i) == "test")
    item = QAItem(id="x", group=test_group, lang="en", question="q", kind="answerable",
                  evidence=[["art-4-1"]], source="new", split="dev", round=2)
    assert split_of(item) == "dev"


def test_round_two_is_frozen_separately():
    from kompass.evaldata import QAItem

    qa = load_qa(QA)
    base = freeze_hashes(qa, load_risk(RISK))
    extra = QAItem(id="r2", group="r2-g", lang="en", question="q", kind="answerable",
                   evidence=[["art-4-1"]], source="new", split="test", round=2)
    with_r2 = freeze_hashes(qa + [extra], load_risk(RISK))
    assert with_r2["qa"] == base["qa"] and with_r2["risk"] == base["risk"]  # round 1 untouched
    assert with_r2["qa_r2"] != base.get("qa_r2")  # a new round-2 test item changes round 2 only


def test_item_types_are_valid():
    assert {i.type for i in load_qa(QA)} <= {"definition", "list", "other"}
    assert any(i.type == "definition" and i.split == "dev" for i in load_qa(QA))
    assert any(i.type == "list" and i.split == "dev" for i in load_qa(QA))


def test_select_can_restrict_to_a_round():
    qa = load_qa(QA)
    r2 = select(qa, "test", verified_only=False, round_=2)
    assert r2 and all(i.round == 2 for i in r2)
    assert len(select(qa, "test", verified_only=False)) > len(r2)
