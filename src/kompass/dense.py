"""Dense multilingual retrieval: both languages in one matrix, cosine similarity."""

import json
from pathlib import Path
from typing import Protocol

import numpy as np

from kompass.corpus import LANGS, Corpus


class Embedder(Protocol):
    def embed_queries(self, texts: list[str]) -> np.ndarray: ...
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...


class E5Embedder:
    """multilingual-e5 models expect "query: " / "passage: " prefixes. Runs locally, so query
    text is not sent to any extra service (spec 6: prefer local embeddings)."""

    def __init__(self, model: str = "intfloat/multilingual-e5-small", batch_size: int = 32):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model)
        self.batch_size = batch_size

    def _embed(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 show_progress_bar=False, convert_to_numpy=True)

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"query: {t}" for t in texts])

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"passage: {t}" for t in texts])


class DenseIndex:
    def __init__(self, keys: list[tuple[str, str]], matrix: np.ndarray, embedder: Embedder):
        self.keys = keys
        self.matrix = matrix.astype(np.float32)
        self.embedder = embedder

    @classmethod
    def build(cls, corpus: Corpus, embedder: Embedder) -> "DenseIndex":
        keys = [(uid, lang) for lang in LANGS for uid in corpus.indexable_ids()]
        matrix = embedder.embed_passages([corpus.index_text(u, lang) for u, lang in keys])
        return cls(keys, matrix, embedder)

    def search(self, query: str, k: int) -> list[tuple[str, str, float]]:
        q = self.embedder.embed_queries([query])[0].astype(np.float32)
        scores = self.matrix @ q
        top = np.argsort(-scores, kind="stable")[: min(k, len(self.keys))]
        return [(*self.keys[i], float(scores[i])) for i in top]

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        np.save(path / "matrix.npy", self.matrix)
        (path / "keys.json").write_text(json.dumps(self.keys))

    @classmethod
    def load(cls, path: Path, embedder: Embedder) -> "DenseIndex":
        keys = [tuple(k) for k in json.loads((path / "keys.json").read_text())]
        return cls(keys, np.load(path / "matrix.npy"), embedder)
