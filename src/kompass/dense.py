"""Dense multilingual retrieval: both languages in one matrix, cosine similarity."""

import json
import re
from pathlib import Path
from typing import Protocol

import numpy as np

from kompass.corpus import LANGS, Corpus

MAX_TOKENS = 500  # e5 reads at most 512 tokens; longer passages are embedded in windows

SENTENCE_END = re.compile(r"(?<=[.;:])\s+")


class Embedder(Protocol):
    def embed_queries(self, texts: list[str]) -> np.ndarray: ...
    def embed_passages(self, texts: list[str]) -> np.ndarray: ...
    def count_tokens(self, text: str) -> int: ...


def windows(text: str, count, limit: int = MAX_TOKENS, prefix: str = "") -> list[str]:
    """Split `text` into pieces of at most `limit` tokens (by `count`) at sentence ends; every
    piece after the first starts with `prefix` (the breadcrumb), so it keeps its context."""
    if count(text) <= limit:
        return [text]
    body = text[len(prefix):].strip() if prefix and text.startswith(prefix) else text
    pieces: list[str] = []
    for sentence in SENTENCE_END.split(body):
        words = sentence.split()
        while words:  # a single over-long sentence is cut by words
            n = len(words)
            while n > 1 and count(f"{prefix} {' '.join(words[:n])}") > limit:
                n = max(1, n * 3 // 4)
            pieces.append(" ".join(words[:n]))
            words = words[n:]
    out: list[str] = []
    for piece in pieces:
        candidate = f"{out[-1]} {piece}" if out else f"{prefix} {piece}".strip()
        if out and count(candidate) <= limit:
            out[-1] = candidate
        else:
            out.append(f"{prefix} {piece}".strip())
    return out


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

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(f"passage: {text}")["input_ids"])


class DenseIndex:
    def __init__(self, keys: list[tuple[str, str]], matrix: np.ndarray, embedder: Embedder):
        self.keys = keys
        self.matrix = matrix.astype(np.float32)
        self.embedder = embedder

    @classmethod
    def build(cls, corpus: Corpus, embedder: Embedder) -> "DenseIndex":
        keys: list[tuple[str, str]] = []
        texts: list[str] = []
        for lang in LANGS:
            for uid in corpus.indexable_ids():
                for piece in windows(corpus.index_text(uid, lang), embedder.count_tokens,
                                     prefix=corpus.breadcrumb(uid, lang)):
                    keys.append((uid, lang))
                    texts.append(piece)
        return cls(keys, embedder.embed_passages(texts), embedder)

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
