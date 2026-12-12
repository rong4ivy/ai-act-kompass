import pytest

from kompass.parse import parse_act
from tests.conftest import RAW


def by_id(units):
    return {u.id: u for u in units}


def test_article_paragraph_point(units_en):
    u = by_id(units_en)
    assert u["art-6-1-a"].text.startswith(
        "the AI system is intended to be used as a safety component")
    assert u["art-6-1-a"].kind == "point"
    assert u["art-6-1-a"].parent_id == "art-6-1"
    assert u["art-6-1"].parent_id == "art-6"
    assert u["art-6"].title == "Classification rules for high-risk AI systems"
    assert u["art-6"].label == "Article 6"


def test_paragraph_text_excludes_children(units_en):
    t = by_id(units_en)["art-6-3"].text
    assert "By derogation from paragraph 2" in t
    assert "narrow procedural task" not in t


def test_paragraph_number_stripped_in_both_languages(units_en, units_de):
    assert by_id(units_en)["art-6-3"].text.startswith("By derogation")
    assert by_id(units_de)["art-6-3"].text.startswith("Abweichend von Absatz 2")


def test_definitions_as_points(units_en):
    u = by_id(units_en)
    assert u["art-3-pt-1"].text.startswith("‘AI system’ means")
    assert u["art-3-pt-1"].parent_id == "art-3"


def test_single_text_article(units_en):
    u = by_id(units_en)
    assert u["art-4"].kind == "article"
    assert "AI literacy" in u["art-4"].text
    assert not [x for x in units_en if x.parent_id == "art-4"]


def test_annex_points(units_en):
    u = by_id(units_en)
    a = u["annex-iii-1-a"]
    assert a.text.startswith("remote biometric identification systems")
    assert "This shall not include" in a.text
    assert a.parent_id == "annex-iii-1"
    assert u["annex-iii"].kind == "annex"
    assert u["annex-iii"].title == "High-risk AI systems referred to in Article 6(2)"


def test_recital(units_en):
    assert by_id(units_en)["recital-1"].text.startswith("The purpose of this Regulation")


def test_en_de_ids_identical(units_en, units_de):
    assert [u.id for u in units_en] == [u.id for u in units_de]
    assert by_id(units_de)["art-6"].label == "Artikel 6"


def test_whitespace_normalised(units_en, units_de):
    for u in units_en + units_de:
        assert "\xa0" not in u.text
        assert "  " not in u.text
        assert u.text == u.text.strip()
        if u.kind in ("point", "annex_point"):
            assert not u.text.startswith("(")


@pytest.mark.skipif(not (RAW / "aiact_en.xhtml").exists(), reason="run `kompass fetch` first")
def test_full_document_counts():
    ids = {}
    for lang in ("en", "de"):
        units = parse_act((RAW / f"aiact_{lang}.xhtml").read_bytes(), lang)
        kinds = [u.kind for u in units]
        assert kinds.count("article") == 113
        assert kinds.count("recital") == 180
        assert kinds.count("annex") == 13
        ids[lang] = [u.id for u in units]
        assert len(ids[lang]) == len(set(ids[lang]))
        assert "art-50-4" in ids[lang] and "annex-iii-4-a" in ids[lang]
    assert ids["en"] == ids["de"]
