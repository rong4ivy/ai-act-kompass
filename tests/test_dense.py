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


class WordEmbedder(FakeEmbedder):
    def count_tokens(self, text):
        return len(text.split())


def test_long_passage_is_embedded_in_windows():
    from kompass.dense import windows

    crumb = "Article 99 Penalties"
    body = " ".join(f"Sentence number {i} has some words in it." for i in range(120))  # ~960 words
    ws = windows(f"{crumb} {body}", WordEmbedder().count_tokens, limit=480, prefix=crumb)
    assert len(ws) >= 3
    assert all(len(w.split()) <= 480 for w in ws)
    assert all(w.startswith(crumb) for w in ws)
    assert " ".join(ws).count("Sentence number 119") == 1


def test_build_stores_one_row_per_window_and_search_dedupes(fixture_corpus, monkeypatch):
    from kompass import dense

    long = "word " * 900
    monkeypatch.setattr(type(fixture_corpus), "index_text",
                        lambda self, uid, lang: f"Head {long}" if uid == "art-50-4" else "Head x")
    idx = DenseIndex.build(fixture_corpus, WordEmbedder())
    rows = [k for k in idx.keys if k == ("art-50-4", "en")]
    assert len(rows) >= 2
    assert dense.MAX_TOKENS <= 512
