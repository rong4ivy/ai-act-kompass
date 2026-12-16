from pathlib import Path

import pytest

from kompass.corpus import Corpus


@pytest.fixture(scope="module")
def corpus(units_en, units_de):
    return Corpus.from_units({"en": units_en, "de": units_de})


def test_resolve(corpus):
    assert corpus.resolve("art-6-1-z") == "art-6-1"
    assert corpus.resolve("art-6-1-a") == "art-6-1-a"
    assert corpus.resolve("art-999") is None


def test_refs_resolved_and_internal(corpus):
    refs = corpus.get("art-6-2", "en").refs
    assert "annex-iii" in refs
    assert "annex-i" not in corpus.get("art-6-1-a", "en").refs  # not in the fixture
    assert "art-6-2" not in refs  # no self-reference


def test_refs_agree_across_languages(corpus):
    assert corpus.get("art-6-2", "en").refs == corpus.get("art-6-2", "de").refs


def test_index_text(corpus):
    t = corpus.index_text("art-6-1-a", "en")
    assert t.startswith("Article 6 Classification rules for high-risk AI systems")
    assert "that AI system shall be considered to be high-risk" in t  # paragraph intro
    assert t.endswith(corpus.get("art-6-1-a", "en").text)


def test_indexable_ids_are_units_with_own_text(corpus):
    ids = corpus.indexable_ids()
    assert "art-6" not in ids  # no own text: it is only a heading over paragraphs
    assert "annex-iii" in ids  # its intro sentence carries meaning
    assert "art-3" in ids
    assert "art-4" in ids  # article without children is indexable
    assert "art-6-1" in ids and "recital-1" in ids


def test_save_load_roundtrip(corpus, tmp_path):
    corpus.save(tmp_path)
    assert (tmp_path / "units.en.jsonl").exists()
    again = Corpus.load(tmp_path)
    assert again.ids == corpus.ids
    assert again.get("art-50-4", "de") == corpus.get("art-50-4", "de")


def test_full_text_includes_descendants(corpus):
    t = corpus.full_text("art-6-1", "en")
    assert t.startswith(corpus.get("art-6-1", "en").text)
    assert "\n(a) the AI system is intended" in t and "\n(b) " in t
    assert corpus.full_text("art-4", "en") == corpus.get("art-4", "en").text


def _raw_dir(tmp_path):
    import shutil

    from tests.conftest import FIX

    for lang in ("en", "de"):
        shutil.copy(FIX / f"{lang}_excerpt.xhtml", tmp_path / f"aiact_{lang}.xhtml")
        shutil.copy(FIX / f"{lang}_cons_excerpt.xhtml", tmp_path / f"aiact_{lang}_cons.xhtml")
    return tmp_path


def test_build_merges_recitals_and_consolidated(tmp_path):
    from kompass.corpus import Corpus

    c = Corpus.build(_raw_dir(tmp_path))
    assert c.get("recital-1", "en").version == "oj-2024"
    u = c.get("art-5-1-ba", "de")
    assert u.version == "cons-2026-07-27" and u.amended == "inserted"
    assert c.ids.index("recital-27") < c.ids.index("art-3")
    for uid in c.ids:  # badges are the same in both languages (EN is authoritative)
        assert c.get(uid, "en").amended == c.get(uid, "de").amended
    assert "art-6-2" in c.get("art-6-3", "en").refs  # "By derogation from paragraph 2"


def test_build_without_consolidated_falls_back(tmp_path):
    from kompass.corpus import Corpus

    raw = _raw_dir(tmp_path)
    for lang in ("en", "de"):
        (raw / f"aiact_{lang}_cons.xhtml").unlink()
    c = Corpus.build(raw)
    assert not c.exists("art-5-1-ba") and c.get("art-6-2", "en").version == "oj-2024"


def test_link_handles_lettered_articles():
    from kompass.corpus import Corpus
    from kompass.models import Unit

    by_lang = {lg: [Unit(id="art-4a", lang=lg, kind="article", label="Article 4a", text=""),
                    Unit(id="art-4a-1", lang=lg, kind="paragraph", label="1.", parent_id="art-4a",
                         text="as referred to in paragraph 2"),
                    Unit(id="art-4a-2", lang=lg, kind="paragraph", label="2.", parent_id="art-4a",
                         text="x")] for lg in ("en", "de")}
    c = Corpus.from_units(by_lang)
    assert c.get("art-4a-1", "en").refs == ["art-4a-2"]


REAL = Path(__file__).resolve().parents[1] / "data/corpus"


@pytest.mark.skipif(not (REAL / "units.en.jsonl").exists(), reason="corpus not built")
def test_real_corpus_is_consolidated():
    from kompass.corpus import Corpus

    c = Corpus.load(REAL)
    assert sum(i.startswith("recital-") for i in c.ids) == 180
    assert c.exists("art-5-1-ba") and c.exists("art-4a") and not c.exists("art-10-5")
    assert c.get("art-5-1-ba", "en").amended == "inserted"
    assert "2 December 2027" in c.get("art-113-pt-c-i", "en").text


def test_amendment_conflicts_are_recorded(tmp_path):
    from kompass.corpus import Corpus

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    base = Corpus.build(_raw_dir(tmp_path / "a")).amended_conflicts
    raw = _raw_dir(tmp_path / "b")
    de = raw / "aiact_de_cons.xhtml"
    de.write_bytes(de.read_bytes().replace(b'title="32026R1744: REPLACED"', b'title="x"', 1))
    c = Corpus.build(raw)
    new = [x for x in c.amended_conflicts if x not in base]
    assert new, "the removed DE marker must be reported"
    for conflict in new:
        assert conflict["en"] == "replaced" and conflict["de"] is None
        assert c.get(conflict["id"], "de").amended == "replaced"  # EN still decides the badge


def test_real_conflicts_in_the_official_text_are_reported(tmp_path):
    from kompass.corpus import Corpus

    conflicts = Corpus.build(_raw_dir(tmp_path)).amended_conflicts
    assert {"id": "art-3-pt-40", "en": None, "de": "replaced"} in conflicts
