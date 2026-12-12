import pytest

from kompass.dense import DenseIndex
from tests.fakes import FakeEmbedder


@pytest.fixture(scope="module")
def idx(fixture_corpus):
    return DenseIndex.build(fixture_corpus, FakeEmbedder())


def test_exact_text_ranks_first(idx, fixture_corpus):
    text = fixture_corpus.index_text("art-50-4", "de")
    uid, lang, score = idx.search(text, k=3)[0]
    assert (uid, lang) == ("art-50-4", "de")
    assert score == pytest.approx(1.0, abs=1e-5)


def test_keys_cover_both_languages_and_skip_empty_containers(idx, fixture_corpus):
    langs = {lang for _, lang in idx.keys}
    assert langs == {"en", "de"}
    assert len(idx.keys) == 2 * len(fixture_corpus.indexable_ids())
    assert ("art-6", "en") not in idx.keys


def test_save_load(idx, tmp_path):
    idx.save(tmp_path / "dense")
    again = DenseIndex.load(tmp_path / "dense", FakeEmbedder())
    assert again.search("emotion recognition", k=5) == idx.search("emotion recognition", k=5)


@pytest.mark.slow
def test_e5_german_high_risk(fixture_corpus):
    from kompass.dense import E5Embedder

    idx = DenseIndex.build(fixture_corpus, E5Embedder())
    hits = idx.search("Wann gilt ein KI-System als hochriskant?", k=5)
    assert any(uid.startswith("art-6") for uid, _, _ in hits)
