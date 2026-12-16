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

    def count_tokens(self, text):
        return len(text.split())


class FakeLLM:
    """Returns a scripted reply (or raises it, if it is an exception); records calls."""

    def __init__(self, reply):
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply, {"prompt_tokens": 100, "completion_tokens": 20}


class FakeRetriever:
    def __init__(self, ids):
        self.ids = ids
        self.calls = []

    def search(self, query, lang, k=8):
        from kompass.models import Hit

        self.calls.append((query, lang, k))
        return [Hit(id=i, score=1.0) for i in self.ids]


class RoutingLLM:
    """Picks the scripted reply by the `TASK: <name>` line at the start of the system prompt.
    A reply may be an exception (raised). Records (task, system, user) per call."""

    def __init__(self, replies: dict):
        self.replies = replies
        self.calls: list[tuple[str, str, str]] = []

    def complete_json(self, system, user):
        task = system.split("\n", 1)[0].removeprefix("TASK: ").strip()
        self.calls.append((task, system, user))
        reply = self.replies[task]
        if isinstance(reply, Exception):
            raise reply
        return reply, {"prompt_tokens": 50, "completion_tokens": 10}

    def tasks(self):
        return [t for t, _, _ in self.calls]
