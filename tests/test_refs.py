import pytest

from kompass.refs import extract_refs

CASES = [
    ("en", "Article\xa06(2)", None, ["art-6-2"]),
    ("en", "Article\xa05(1), first subparagraph, point (g)", None, ["art-5-1-g"]),
    ("en", "Annex\xa0III, point 4(a)", None, ["annex-iii-4-a"]),
    ("en", "point 1 of Annex\xa0III", None, ["annex-iii-1"]),
    ("en", "listed in Annex\xa0I", None, ["annex-i"]),
    ("en", "Article\xa035 of Regulation (EU) 2016/679", None, []),
    ("en", "Article 16 TFEU", None, []),
    ("de", "Artikel\xa098 Absatz\xa02", None, ["art-98-2"]),
    ("de", "Artikel 5 Absatz 1 Buchstabe a", None, ["art-5-1-a"]),
    ("de", "Anhang\xa0III Nummer 4 Buchstabe a", None, ["annex-iii-4-a"]),
    ("de", "Artikels\xa031", None, ["art-31"]),
    ("de", "Artikel\xa04 Absatz\xa03 der Richtlinie (EU) 2019/790", None, []),
    ("en", "referred to in paragraph 1", 6, ["art-6-1"]),
    ("de", "nach Absatz 2", 6, ["art-6-2"]),
    ("en", "Articles 8 to 15", None, ["art-8", "art-15"]),
    ("en", "Article 2(1), point (c), of Regulation (EU) No 1025/2012", None, []),
    ("en", "Article 4 (1) of Directive (EU) 2016/680", None, []),
    ("en", "Article 57 or 60 are fulfilled", None, ["art-57", "art-60"]),
    ("de", "Artikel 57 oder 60", None, ["art-57", "art-60"]),
    ("en", "paragraphs 1 to 7", 9, ["art-9-1", "art-9-7"]),
    ("de", "in den Absätzen 1 bis 7 vorgesehenen", 9, ["art-9-1", "art-9-7"]),
    ("de", "Artikel 5 Absatz 1 Unterabsatz 1 Buchstaben d", None, ["art-5-1-d"]),
    ("de", "Artikel 5 Absätze 2 bis 7", None, ["art-5-2", "art-5-7"]),
]


@pytest.mark.parametrize("lang,text,article,expected", CASES)
def test_extract_refs(lang, text, article, expected):
    assert extract_refs(text, lang, article) == expected


def test_relative_ignored_without_article():
    assert extract_refs("referred to in paragraph 1", "en", None) == []


def test_dedup_keeps_order():
    assert extract_refs("Article 6(2) and Annex III and Article 6(2)", "en", None) == [
        "art-6-2", "annex-iii"]
