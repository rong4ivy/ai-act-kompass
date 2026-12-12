"""Deterministic stand-ins for ML models, for fast unit tests."""

import hashlib
import re

import numpy as np


class FakeEmbedder:
    """Hashed bag-of-words embedding, L2-normalised."""

    dim = 256

    def _one(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        for tok in re.findall(r"\w+", text.lower()):
            v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_queries(self, texts):
        return np.stack([self._one(t) for t in texts])

    def embed_passages(self, texts):
        return np.stack([self._one(t) for t in texts])
