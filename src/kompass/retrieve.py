"""Hybrid retrieval: BM25 (EN + DE) and dense, fused by RRF, reranked, then expanded by refs."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from kompass.corpus import Corpus
from kompass.models import Hit

CANDIDATES = 50   # per ranking, before fusion
RERANK_TOP = 30   # fused candidates passed to the reranker
MAX_REFS = 6      # units added by one-hop cross-reference expansion
SIBLING_TOP = 3   # top search hits whose sibling units (same parent) are added
MAX_SIBLINGS = 6  # units added by sibling expansion
# Questions about timing always see the provisions on application dates (Art. 113, Art. 111):
# their wording ("shall apply from") rarely matches how people ask.
DATE_QUERY = re.compile(
    r"\b(ab wann|bis wann|wann gilt|wann gelten|wann muss|frist|fristen|stichtag|geltungsbeginn|"
    r"from when|until when|when do|when does|when will|deadline|deadlines|apply from|"
    r"transition period|übergangsfrist|ab welchem datum|seit wann|in kraft|inkrafttreten|by when|"
    r"take effect|takes effect|in force|effective from|effective date|schon jetzt|already apply|"
    r"übergang)\w*",
    re.IGNORECASE)
DATE_UNITS = ("art-113", "art-111")
MAX_EXPLICIT = 8  # units added for provisions the question names ("Art. 5 Abs. 1 lit. f")

# Abbreviated citation styles people type, rewritten to the long forms `refs.extract_refs` parses.
_ABBREV = {
    "de": [(r"\bArt\.\s*", "Artikel "), (r"\bAbs\.\s*", "Absatz "), (r"\blit\.\s*", "Buchstabe "),
           (r"\bNr\.\s*", "Nummer "), (r"\bAnh\.\s*", "Anhang ")],
    "en": [(r"\bArt\.\s*", "Article "),
           (r"\bArticle\s+(\d+)\s?\((\d+)\)\s?\(([a-z]{1,2})\)", r"point (\3) of Article \1(\2)")],
}


def explicit_refs(query: str, corpus: Corpus) -> list[str]:
    """Units the question names explicitly, in DE or EN citation style (absolute references)."""
    from kompass.refs import extract_refs

    found: list[str] = []
    for lang, rules in _ABBREV.items():
        text = query
        for pattern, repl in rules:
            text = re.sub(pattern, repl, text)
        for cand in extract_refs(text, lang, None):
            uid = corpus.resolve(cand)
            if uid and uid not in found:
                found.append(uid)
    # A broader match from the other language's pattern ("Article 5") must not pull in the whole
    # article when a more specific unit ("art-5-1-f") was named.
    return [u for u in found if not any(o != u and o.startswith(f"{u}-") for o in found)]


# Production expansions. "list" (complete legal lists) is implemented but off: on dev it raised
# evidence coverage by only 0.9 points (Plan 6, below the pre-set 3-point threshold).
DEFAULT_EXPANSIONS = frozenset({"definition", "rule", "explicit", "sibling", "ref"})
EXPANSIONS = DEFAULT_EXPANSIONS | {"list"}
LIST_TOP = 5  # search hits whose legal list is completed


@dataclass(frozen=True)
class RetrievalConfig:
    """Switches for ablations. Defaults are the production behaviour."""

    recital_weight: float = 1.0  # multiplies the fused (RRF) score of recitals
    routing: Literal["all", "own"] = "all"  # BM25 in both languages, or the question's only
    expansions: frozenset[str] = field(default_factory=lambda: DEFAULT_EXPANSIONS)
    rerank: bool = False
    context_chars: int = 16000  # budget for the passages given to the model (Q&A)
    # Children of an included parent sent with their own text only. Off: it cut context by 12 %
    # on dev without changing coverage, and its effect on answers is not yet measured.
    compact: bool = False


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model: str = "BAAI/bge-reranker-v2-m3"):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model, max_length=512)

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, p) for p in passages],
                                                     show_progress_bar=False)]


def rrf(rankings: list[list[str]], c: int = 60,
        weight: Callable[[str], float] = lambda _: 1.0) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: score(d) = weight(d) * sum over rankings of 1 / (c + rank)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, uid in enumerate(ranking, start=1):
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (c + rank)
    return sorted(((u, s * weight(u)) for u, s in scores.items()), key=lambda x: -x[1])


def budget(hits: list[Hit], corpus: Corpus, lang: str, chars: int,
           compact: bool = False) -> list[Hit]:
    """The longest prefix of `hits` whose passages fit in `chars` (at least one hit). With
    `compact`, a unit whose ancestor is already kept counts with its compact prompt text."""
    kept: list[Hit] = []
    used = 0
    for h in hits:
        size = len(corpus.prompt_text(h.id, lang, {k.id for k in kept}) if compact
                   else corpus.index_text(h.id, lang))
        if kept and used + size > chars:
            break
        kept.append(h)
        used += size
    return kept


class Retriever:
    def __init__(self, corpus: Corpus, bm25: dict, dense, reranker: Reranker | None = None,
                 config: RetrievalConfig | None = None):
        self.corpus = corpus
        self.bm25 = bm25
        self.dense = dense
        self.reranker = reranker
        self.config = config or RetrievalConfig(rerank=reranker is not None)
        self._terms = None  # definition dictionary, built on first use

    def _subtree(self, uid: str) -> list[str]:
        """`uid` and all its descendants with text, in document order (empty if unknown)."""
        if not self.corpus.exists(uid):
            return []
        out, stack = [], [uid]
        while stack:
            cur = stack.pop(0)
            if self.corpus.get(cur, "en").text:
                out.append(cur)
            stack[:0] = [c.id for c in self.corpus.children(cur, "en")]
        return out

    def search(self, query: str, lang: str, k: int = 8) -> list[Hit]:
        cfg = self.config
        indexes = [self.bm25[lang]] if cfg.routing == "own" and lang in self.bm25 \
            else list(self.bm25.values())
        rankings = [[uid for uid, _ in idx.search(query, CANDIDATES)] for idx in indexes]
        dense_ids: list[str] = []
        # Each unit has a row per language (and per window), so fetch extra rows until
        # CANDIDATES distinct units are collected.
        for uid, _, _ in self.dense.search(query, 2 * CANDIDATES):
            if uid not in dense_ids:
                dense_ids.append(uid)
            if len(dense_ids) == CANDIDATES:
                break
        rankings.append(dense_ids)

        fused = rrf(rankings, weight=lambda uid: cfg.recital_weight
                    if uid.startswith("recital-") else 1.0)[:RERANK_TOP]
        if self.reranker and cfg.rerank and fused:
            texts = [self.corpus.index_text(uid, lang) for uid, _ in fused]
            scored = zip([u for u, _ in fused], self.reranker.score(query, texts), strict=True)
            fused = sorted(scored, key=lambda x: -x[1])
        hits = [Hit(id=uid, score=score) for uid, score in fused[:k]]

        seen = {h.id for h in hits}
        if "definition" in cfg.expansions:
            from kompass.definitions import build_terms, lookup

            if self._terms is None:
                self._terms = build_terms(self.corpus)
            for uid in lookup(query, self._terms):
                if uid not in seen:
                    hits.append(Hit(id=uid, score=0.0, via="definition"))
                    seen.add(uid)
        if "list" in cfg.expansions:
            for h in [h for h in hits if h.via == "search"][:LIST_TOP]:
                intro = self.corpus.list_of(h.id)
                for uid in self.corpus.list_members(intro) if intro else []:
                    if uid not in seen:
                        hits.append(Hit(id=uid, score=0.0, via="list"))
                        seen.add(uid)
        added = 0
        for top in explicit_refs(query, self.corpus) if "explicit" in cfg.expansions else []:
            for uid in self._subtree(top) or [top]:
                if added < MAX_EXPLICIT and uid not in seen:
                    hits.append(Hit(id=uid, score=0.0, via="explicit"))
                    seen.add(uid)
                    added += 1
        if "rule" in cfg.expansions and DATE_QUERY.search(query):
            for top in DATE_UNITS:
                for uid in self._subtree(top):
                    if uid not in seen:
                        hits.append(Hit(id=uid, score=0.0, via="rule"))
                        seen.add(uid)
        # Sibling expansion: a hit on one paragraph pulls in the rest of its article (e.g.
        # Art. 50(4) -> Art. 50(1)), whose wording may not match the query.
        added = 0
        for h in hits[:SIBLING_TOP] if "sibling" in cfg.expansions else []:
            parent = self.corpus.get(h.id, lang).parent_id
            if parent is None:
                continue
            for sib in self.corpus.children(parent, lang):
                if added < MAX_SIBLINGS and sib.id not in seen:
                    hits.append(Hit(id=sib.id, score=0.0, via="sibling"))
                    seen.add(sib.id)
                    added += 1
        added = 0
        for h in [h for h in hits if h.via == "search" and "ref" in cfg.expansions]:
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
