"""Per-language BM25 over the indexable units (Snowball stemming, language stopwords)."""

import json
from pathlib import Path

import bm25s
import Stemmer

from kompass.corpus import Corpus

STEMMER = {"en": "english", "de": "german"}
STOPWORDS = {"en": "en", "de": "de"}
# German compounds ("Hochrisiko-KI-System", "Emotionserkennung") are only partly handled by
# stemming; a decompounder is a candidate improvement to measure in the evaluation.


class BM25Index:
    def __init__(self, lang: str, ids: list[str], model: bm25s.BM25):
        self.lang = lang
        self.ids = ids
        self.model = model
        self.stemmer = Stemmer.Stemmer(STEMMER[lang])

    def _tokenize(self, texts: list[str]):
        return bm25s.tokenize(texts, stopwords=STOPWORDS[self.lang], stemmer=self.stemmer,
                              show_progress=False)

    @classmethod
    def build(cls, corpus: Corpus, lang: str) -> "BM25Index":
        ids = corpus.indexable_ids()
        index = cls(lang, ids, bm25s.BM25())
        index.model.index(index._tokenize([corpus.index_text(i, lang) for i in ids]),
                          show_progress=False)
        return index

    def search(self, query: str, k: int) -> list[tuple[str, float]]:
        tokens = self._tokenize([query])
        if not tokens.vocab:
            return []
        k = min(k, len(self.ids))
        docs, scores = self.model.retrieve(tokens, k=k, show_progress=False)
        return [(self.ids[int(d)], float(s)) for d, s in zip(docs[0], scores[0], strict=True)
                if s > 0]

    def save(self, path: Path) -> None:
        self.model.save(str(path), show_progress=False)
        (path / "kompass.json").write_text(json.dumps({"lang": self.lang, "ids": self.ids}))

    @classmethod
    def load(cls, path: Path) -> "BM25Index":
        meta = json.loads((path / "kompass.json").read_text())
        return cls(meta["lang"], meta["ids"], bm25s.BM25.load(str(path)))
