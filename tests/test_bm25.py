import pytest

from kompass.bm25 import BM25Index


@pytest.fixture(scope="module")
def idx(fixture_corpus):
    return {lang: BM25Index.build(fixture_corpus, lang) for lang in ("en", "de")}


def test_en_query(idx):
    ids = [i for i, _ in idx["en"].search("emotion recognition", k=3)]
    assert "annex-iii-1-c" in ids


def test_de_query_stemmed(idx):
    ids = [i for i, _ in idx["de"].search("Emotionserkennung", k=3)]
    assert "annex-iii-1-c" in ids


def test_containers_never_returned(idx):
    ids = [i for i, _ in idx["en"].search("classification rules high-risk AI systems", k=50)]
    assert "art-6" not in ids and "annex-iii" not in ids


def test_sorted_desc(idx):
    scores = [s for _, s in idx["en"].search("high-risk", k=10)]
    assert scores == sorted(scores, reverse=True)


def test_k_larger_than_corpus_and_no_match(idx):
    assert idx["en"].search("zzzqqq", k=5) == []
    assert len(idx["en"].search("AI", k=10_000)) <= len(idx["en"].ids)


def test_save_load(idx, tmp_path):
    idx["de"].save(tmp_path / "bm25-de")
    again = BM25Index.load(tmp_path / "bm25-de")
    assert again.search("Emotionserkennung", k=3) == idx["de"].search("Emotionserkennung", k=3)
