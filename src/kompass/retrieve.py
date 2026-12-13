"""Hybrid retrieval: BM25 (EN + DE) and dense, fused by RRF, reranked, then expanded by refs."""

from typing import Protocol

from kompass.corpus import Corpus
from kompass.models import Hit

CANDIDATES = 50   # per ranking, before fusion
RERANK_TOP = 30   # fused candidates passed to the reranker
MAX_REFS = 6      # units added by one-hop cross-reference expansion
SIBLING_TOP = 3   # top search hits whose sibling units (same parent) are added
MAX_SIBLINGS = 6  # units added by sibling expansion


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model: str = "BAAI/bge-reranker-v2-m3"):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model, max_length=512)

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, p) for p in passages],
                                                     show_progress_bar=False)]


def rrf(rankings: list[list[str]], c: int = 60) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: score(d) = sum over rankings of 1 / (c + rank), rank from 1."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, uid in enumerate(ranking, start=1):
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (c + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


class Retriever:
    def __init__(self, corpus: Corpus, bm25: dict, dense, reranker: Reranker | None = None):
        self.corpus = corpus
        self.bm25 = bm25
        self.dense = dense
        self.reranker = reranker

    def search(self, query: str, lang: str, k: int = 8) -> list[Hit]:
        rankings = [[uid for uid, _ in idx.search(query, CANDIDATES)]
                    for idx in self.bm25.values()]
        dense_ids: list[str] = []
        for uid, _, _ in self.dense.search(query, CANDIDATES):
            if uid not in dense_ids:  # both languages of a unit collapse to one ID
                dense_ids.append(uid)
        rankings.append(dense_ids)

        fused = rrf(rankings)[:RERANK_TOP]
        if self.reranker and fused:
            texts = [self.corpus.index_text(uid, lang) for uid, _ in fused]
            scored = zip([u for u, _ in fused], self.reranker.score(query, texts), strict=True)
            fused = sorted(scored, key=lambda x: -x[1])
        hits = [Hit(id=uid, score=score) for uid, score in fused[:k]]

        seen = {h.id for h in hits}
        # Sibling expansion: a hit on one paragraph pulls in the rest of its article (e.g.
        # Art. 50(4) -> Art. 50(1)), whose wording may not match the query.
        added = 0
        for h in hits[:SIBLING_TOP]:
            parent = self.corpus.get(h.id, lang).parent_id
            if parent is None:
                continue
            for sib in self.corpus.children(parent, lang):
                if added < MAX_SIBLINGS and sib.id not in seen:
                    hits.append(Hit(id=sib.id, score=0.0, via="sibling"))
                    seen.add(sib.id)
                    added += 1
        added = 0
        for h in [h for h in hits if h.via == "search"]:
            for ref in self.corpus.get(h.id, lang).refs:
                if added >= MAX_REFS:
                    break
                if ref not in seen:
                    hits.append(Hit(id=ref, score=0.0, via="ref"))
                    seen.add(ref)
                    added += 1
        return hits


def build_indexes(corpus: Corpus, index_dir, embedder) -> None:
    from kompass.bm25 import BM25Index
    from kompass.dense import DenseIndex

    for lang in ("en", "de"):
        BM25Index.build(corpus, lang).save(index_dir / f"bm25-{lang}")
    DenseIndex.build(corpus, embedder).save(index_dir / "dense")


def load_retriever(corpus_dir, index_dir, rerank: bool = True) -> Retriever:
    from kompass.bm25 import BM25Index
    from kompass.dense import DenseIndex, E5Embedder

    corpus = Corpus.load(corpus_dir)
    bm25 = {lang: BM25Index.load(index_dir / f"bm25-{lang}") for lang in ("en", "de")}
    dense = DenseIndex.load(index_dir / "dense", E5Embedder())
    return Retriever(corpus, bm25, dense, CrossEncoderReranker() if rerank else None)
