from pathlib import Path

import pytest

from kompass.labels import display_label, eurlex_url

ROOT = Path(__file__).resolve().parents[1]

CASES = [
    ("art-50-4", "Art. 50 Abs. 4", "Art. 50(4)"),
    ("art-6-1-a", "Art. 6 Abs. 1 lit. a", "Art. 6(1)(a)"),
    ("art-5-1-h-iii", "Art. 5 Abs. 1 lit. h Ziff. iii", "Art. 5(1)(h)(iii)"),
    ("art-3-pt-12", "Art. 3 Nr. 12", "Art. 3(12)"),
    ("art-113-pt-a", "Art. 113 lit. a", "Art. 113(a)"),
    ("art-4", "Art. 4", "Art. 4"),
    ("art-43-1-sub2-a", "Art. 43 Abs. 1 UAbs. 2 lit. a", "Art. 43(1), second subparagraph, (a)"),
    ("annex-iii-4-a", "Anhang III Nr. 4 lit. a", "Annex III, point 4(a)"),
    ("annex-iii", "Anhang III", "Annex III"),
    ("annex-i-a-1", "Anhang I Abschnitt A Nr. 1", "Annex I, Section A, point 1"),
    ("annex-vii-3.1-a", "Anhang VII Nr. 3.1 lit. a", "Annex VII, point 3.1(a)"),
    ("recital-27", "ErwG 27", "Recital 27"),
]


@pytest.mark.parametrize("uid,de,en", CASES)
def test_display_label(uid, de, en):
    assert display_label(uid, "de") == de
    assert display_label(uid, "en") == en


CONS = "?uri=CELEX:02024R1689-20260727"


def test_eurlex_url():
    assert eurlex_url("annex-iii-4-a", "de").endswith(f"/DE/TXT/{CONS}#anx_III")
    assert eurlex_url("art-50-4", "en").endswith(f"/EN/TXT/{CONS}#art_50")
    assert eurlex_url("recital-27", "en").endswith("#rct_27")


@pytest.mark.skipif(not (ROOT / "data/corpus/units.en.jsonl").exists(), reason="corpus not built")
def test_every_real_id_has_a_label():
    from kompass.corpus import Corpus

    c = Corpus.load(ROOT / "data/corpus")
    for uid in c.ids:
        for lang in ("de", "en"):
            label = display_label(uid, lang)
            assert label and "None" not in label, uid


def test_eurlex_links_point_to_served_version():
    from kompass.labels import eurlex_url

    assert "CELEX:02024R1689-20260727" in eurlex_url("art-5-1-ba", "de")
    assert eurlex_url("art-5-1-ba", "de").endswith("#art_5")
    assert "CELEX:32024R1689" in eurlex_url("recital-27", "en")
