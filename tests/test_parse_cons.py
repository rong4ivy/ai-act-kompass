from pathlib import Path

import pytest

from kompass.parse import parse_consolidated

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def cons():
    return {lang: {u.id: u for u in parse_consolidated(
        (FIX / f"{lang}_cons_excerpt.xhtml").read_bytes(), lang)} for lang in ("en", "de")}


def test_inserted_prohibition(cons):
    u = cons["en"]["art-5-1-ba"]
    assert u.amended == "inserted" and u.text.startswith("the placing on the market")
    assert u.parent_id == "art-5-1" and u.version == "cons-2026-07-27"
    assert cons["de"]["art-5-1-ba"].amended == "inserted"


def test_base_marker_resets_amended(cons):
    assert cons["en"]["art-5-1-b"].amended is None
    assert cons["en"]["art-113-pt-b"].amended is None
    assert cons["en"]["art-113-pt-a"].amended == "replaced"


def test_amended_dates_and_literacy(cons):
    assert "2 December 2027" in cons["en"]["art-113-pt-c-i"].text
    assert "2 August 2028" in cons["en"]["art-113-pt-c-ii"].text
    assert "support the development" in cons["en"]["art-4-1"].text
    assert "2. Dezember 2027" in cons["de"]["art-113-pt-c-i"].text


def test_new_paragraphs_and_points(cons):
    for uid in ("art-6-1a", "art-6-1b", "art-6-1c", "art-5-1a", "art-5-1b", "art-5-1-bb",
                "art-3-pt-1", "annex-iii-4-a", "art-50-1", "annex-iii"):
        assert uid in cons["en"] and uid in cons["de"], uid
    assert cons["en"]["art-6-1a"].label == "1a."


def test_paragraph_numbers_stripped(cons):
    for lang in ("en", "de"):
        for uid in ("art-4-1", "art-6-1a", "art-50-1"):
            t = cons[lang][uid].text
            assert not t.startswith(("(1", "1.", "1a")), (lang, uid, t[:20])


def test_languages_align_and_no_empty_leaves(cons):
    assert list(cons["en"]) == list(cons["de"])
    for lang in ("en", "de"):
        parents = {u.parent_id for u in cons[lang].values()}
        for uid, u in cons[lang].items():
            assert u.text or uid in parents, (lang, uid)


def test_titles(cons):
    assert cons["en"]["art-5"].title == "Prohibited AI practices"
    assert cons["de"]["annex-iii"].label == "ANHANG III"


def test_points_after_paragraph_belong_to_it(cons):
    # Art. 6(3): points (a)-(d) follow the paragraph div as siblings in the consolidated text
    for x in "abcd":
        assert cons["en"][f"art-6-3-{x}"].parent_id == "art-6-3"
    assert cons["de"]["art-6-3-d"].text


def test_inline_numbered_annex_points(cons):
    # Annex III point 1(a) is a grid; this checks the inline style via a synthetic snippet
    from kompass.parse import parse_consolidated

    snippet = b"""<html><body><div id="anx_VII"><p class="title-annex-1">ANNEX VII</p>
    <p class="title-gr-seq-level-1">3. <span>QMS</span></p>
    <div style="margin-left: 36pt"><p class="norm">3.1. The application shall include:</p></div>
    <div class="grid-container grid-list"><div class="list grid-list-column-1"><span>(a) </span></div>
    <div class="grid-list-column-2"><p class="norm">the name;</p></div></div>
    <p class="list">A closing sentence.</p>
    <div style="margin-left: 36pt"><p class="norm">3.2. Next point.</p></div>
    </div></body></html>"""
    units = {u.id: u for u in parse_consolidated(snippet, "en")}
    assert units["annex-vii-3.1"].text == "The application shall include: A closing sentence."
    assert units["annex-vii-3.1-a"].parent_id == "annex-vii-3.1"
    assert units["annex-vii-3.2"].text == "Next point."


def test_marker_inside_unit_flags_that_unit():
    snippet = b"""<html><body><div id="art_11"><p class="title-article-norm">Article 11</p>
    <div class="norm"><span class="no-parag">1. </span><div class="norm inline-element">
    <p class="norm inline-element">First subparagraph.</p>
    <p class="modref"><a title="32026R1744: REPLACED">M1</a></p>
    <p class="norm">Replaced second subparagraph.</p>
    <p class="modref"><a title="32024R1689">B</a></p></div></div>
    <div class="norm"><span class="no-parag">2. </span><div class="norm inline-element">Two.</div></div>
    </div></body></html>"""
    units = {u.id: u for u in parse_consolidated(snippet, "en")}
    assert units["art-11-1"].amended == "replaced"
    assert units["art-11-2"].amended is None


def test_point_label_with_letter_suffix():
    snippet = b"""<html><body><div id="art_3"><p class="title-article-norm">Article 3</p>
    <p class="norm">Definitions:</p>
    <div class="grid-container grid-list"><div class="list grid-list-column-1"><span>(14a) </span></div>
    <div class="grid-list-column-2"><p class="norm">'SME' means ...;</p></div></div></div></body></html>"""
    units = {u.id: u for u in parse_consolidated(snippet, "en")}
    assert units["art-3-pt-14a"].text == "'SME' means ...;"
    assert units["art-3"].text == "Definitions:"


def test_marker_before_point_or_paragraph_does_not_flag_parent(cons):
    assert cons["en"]["art-5-1"].amended is None  # only points (ba), (bb) were inserted
    assert cons["en"]["art-5-1-ba"].amended == "inserted"
    assert cons["en"]["art-6"].amended is None and cons["en"]["art-6-1"].amended is None
    assert cons["en"]["art-6-1a"].amended == "inserted"


def test_footnote_references_removed():
    snippet = b"""<html><body><div id="art_102"><p class="title-article-norm">Article 102</p>
    <p class="norm">of the Council (<a href="#E0003" id="src.E0003"><span class="superscript">*1</span></a>),
    the requirements apply.</p>
    <p class="footnote">(<a href="#src.E0001" id="E0001"><span>1</span></a>) Regulation ...</p>
    </div></body></html>"""
    (art,) = parse_consolidated(snippet, "en")
    assert art.text == "of the Council, the requirements apply."
