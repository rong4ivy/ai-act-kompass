from pathlib import Path

import pytest

from kompass.risk.legal import ANCHORS, category_of, dates, obligations
from kompass.risk.models import CheckResult, Facts

ROOT = Path(__file__).resolve().parents[1]
BUILT = (ROOT / "data/corpus/units.en.jsonl").exists()


@pytest.fixture(scope="module")
def real():
    from kompass.corpus import Corpus

    return Corpus.load(ROOT / "data/corpus")


def cr(check, verdict):
    return CheckResult(check=check, verdict=verdict, reasoning="", citations=["x"], assumptions=[])


def checks(scope="in_scope", prohibited="not_prohibited", high="not_high_risk", transp="none"):
    return {"scope": cr("scope", scope), "prohibited": cr("prohibited", prohibited),
            "high_risk": cr("high_risk", high), "transparency": cr("transparency", transp)}


@pytest.mark.parametrize("kw,expected", [
    ({"scope": "out_of_scope"}, "out_of_scope"),
    ({"prohibited": "prohibited"}, "prohibited"),
    ({"high": "high_risk"}, "high_risk"),
    ({"high": "derogation_possible"}, "unclear"),
    ({"scope": "unclear"}, "unclear"),
    ({"prohibited": "unclear"}, "unclear"),
    ({"transp": "applicable"}, "transparency"),
    ({}, "minimal"),
    ({"scope": "out_of_scope", "prohibited": "prohibited"}, "out_of_scope"),
    ({"prohibited": "prohibited", "high": "high_risk"}, "prohibited"),
])
def test_category_of(kw, expected):
    assert category_of(checks(**kw)) == expected


def test_category_of_with_skipped_checks():
    c = checks(prohibited="prohibited")
    c["high_risk"] = c["high_risk"].model_copy(update={"skipped": True, "verdict": "unclear"})
    assert category_of(c) == "prohibited"


def cites(items):
    return {c for group in items for it in group["items"] for c in it["citations"]}


def test_high_risk_provider_obligations():
    got = cites(obligations("high_risk", [], "provider", Facts(), "en"))
    assert {"art-16", "art-9-1", "art-43-1", "art-49-1", "art-72-1", "art-4"} <= got


def test_high_risk_deployer_fria_only_for_decisions_about_people():
    base = cites(obligations("high_risk", [], "deployer", Facts(), "de"))
    assert "art-26-1" in base and "art-27-1" not in base
    with_dec = cites(obligations("high_risk", [], "deployer", Facts(decisions_about_people=True),
                                 "de"))
    assert "art-27-1" in with_dec


@pytest.mark.parametrize("category", ["prohibited", "high_risk", "transparency", "minimal",
                                      "unclear"])
@pytest.mark.parametrize("role", ["provider", "deployer", "both", "unknown"])
def test_ai_literacy_always(category, role):
    if category == "prohibited":
        return  # nothing to comply with: the practice must stop
    assert "art-4" in cites(obligations(category, [], role, Facts(), "en"))


def test_deepfake_deployer():
    items = obligations("transparency", ["art-50-4"], "deployer", Facts(), "en")
    assert "art-50-4" in cites(items)
    assert "art-50-1" not in cites(items)


def test_prohibited_single_item():
    items = obligations("prohibited", [], "provider", Facts(), "de")
    flat = [it for g in items for it in g["items"]]
    assert len(flat) == 1 and flat[0]["citations"] == ["art-5-1"]


def test_out_of_scope_has_no_obligations():
    assert obligations("out_of_scope", [], "provider", Facts(), "en") == []


def dates_for(category, facts=None, transp=()):
    return {d["date"]: d for d in dates(category, list(transp), facts or Facts(), "en")}


def test_dates():
    hr = dates_for("high_risk")
    assert hr["2026-08-02"]["version"] == "oj-2024"
    assert "2027-08-02" in dates_for("high_risk", Facts(safety_component_or_annex_i_product=True))
    assert "2025-02-02" in dates_for("prohibited")
    assert "2026-08-02" in dates_for("transparency", transp=["art-50-1"])
    assert "2025-08-02" in dates_for("minimal", Facts(is_gpai_model=True))


@pytest.mark.skipif(not BUILT, reason="corpus not built")
def test_all_ids_exist(real):
    for name, ids in ANCHORS.items():
        assert ids, name
        for i in ids:
            assert real.exists(i), (name, i)
    for category in ["prohibited", "high_risk", "transparency", "minimal", "unclear"]:
        for role in ["provider", "deployer", "both", "unknown"]:
            f = Facts(decisions_about_people=True, is_gpai_model=True, gpai_systemic_risk=True,
                      safety_component_or_annex_i_product=True)
            for lang in ("de", "en"):
                for c in cites(obligations(category, ["art-50-1", "art-50-2", "art-50-3",
                                                      "art-50-4"], role, f, lang)):
                    assert real.exists(c), c
                for d in dates(category, ["art-50-1"], f, lang):
                    assert all(real.exists(c) for c in d["citations"])


def test_unclear_transparency_never_yields_minimal():
    checks = {"scope": CheckResult(check="scope", verdict="in_scope"),
              "prohibited": CheckResult(check="prohibited", verdict="not_prohibited"),
              "high_risk": CheckResult(check="high_risk", verdict="not_high_risk"),
              "transparency": CheckResult(check="transparency", verdict="unclear")}
    assert category_of(checks) == "unclear"
