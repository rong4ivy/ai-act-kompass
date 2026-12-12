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


def test_indexable_ids_exclude_containers(corpus):
    ids = corpus.indexable_ids()
    assert "art-6" not in ids and "annex-iii" not in ids
    assert "art-4" in ids  # article without children is indexable
    assert "art-6-1" in ids and "recital-1" in ids


def test_save_load_roundtrip(corpus, tmp_path):
    corpus.save(tmp_path)
    assert (tmp_path / "units.en.jsonl").exists()
    again = Corpus.load(tmp_path)
    assert again.ids == corpus.ids
    assert again.get("art-50-4", "de") == corpus.get("art-50-4", "de")
