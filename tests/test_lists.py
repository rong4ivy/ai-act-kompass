"""Complete legal lists (C) and the compact prompt (D)."""

from pathlib import Path

import pytest

from kompass.models import Hit

ROOT = Path(__file__).resolve().parents[1]
BUILT = (ROOT / "data/corpus/units.en.jsonl").exists()


@pytest.fixture(scope="module")
def real():
    from kompass.corpus import Corpus

    return Corpus.load(ROOT / "data/corpus")


@pytest.mark.skipif(not BUILT, reason="corpus not built")
@pytest.mark.parametrize("uid,expected", [
    ("art-53-1-c", "art-53-1"),
    ("art-53-1-b-i", "art-53-1"),      # outermost list within the size limit
    ("art-53-1", "art-53-1"),          # the introduction itself
    ("annex-iii-4-a", "annex-iii-4"),  # not all of Annex III (too many points)
    ("art-3-pt-49-a", "art-3-pt-49"),  # never all of Art. 3
    ("art-3-pt-3", None),              # a single definition is no list
    ("art-50-1", None),
])
def test_list_of(real, uid, expected):
    assert real.list_of(uid) == expected


@pytest.mark.skipif(not BUILT, reason="corpus not built")
def test_list_members_keep_their_ids(real):
    assert real.list_members("art-53-1") == ["art-53-1", "art-53-1-a", "art-53-1-b",
                                             "art-53-1-b-i", "art-53-1-b-ii", "art-53-1-c",
                                             "art-53-1-d"]


def _small():
    from kompass.corpus import Corpus
    from kompass.models import Unit

    def units(lg):
        return [Unit(id="art-9", lang=lg, kind="article", label="Article 9", title="Duties",
                     text=""),
                Unit(id="art-9-1", lang=lg, kind="paragraph", label="1.", parent_id="art-9",
                     text="Providers shall:"),
                Unit(id="art-9-1-a", lang=lg, kind="point", label="(a)", parent_id="art-9-1",
                     text="keep logs;"),
                Unit(id="art-9-1-b", lang=lg, kind="point", label="(b)", parent_id="art-9-1",
                     text="report serious incidents to the authority."),
                Unit(id="art-8", lang=lg, kind="article", label="Article 8", text="other")]
    return Corpus.from_units({"en": units("en"), "de": units("de")})


def test_retriever_completes_the_list_of_a_top_hit():
    from kompass.retrieve import EXPANSIONS, RetrievalConfig, Retriever
    from tests.test_retrieve import FixedBM25, FixedDense

    c = _small()
    r = Retriever(c, {"en": FixedBM25(["art-9-1-b"]), "de": FixedBM25([])}, FixedDense([]),
                  config=RetrievalConfig(expansions=EXPANSIONS))
    hits = {h.id: h.via for h in r.search("incidents", "en", k=1)}
    assert hits["art-9-1-b"] == "search"
    assert hits["art-9-1"] == "list" and hits["art-9-1-a"] == "list"


def test_compact_prompt_sends_the_introduction_once():
    c = _small()
    ids = ["art-9-1", "art-9-1-a", "art-9-1-b"]
    texts = [c.prompt_text(u, "en", set(ids)) for u in ids]
    assert texts[0] == c.index_text("art-9-1", "en")      # parent: full context
    assert texts[1] == "(a) keep logs;"                   # child: own text only
    assert sum(t.count("Providers shall:") for t in texts) == 1


def test_child_without_its_parent_keeps_full_text():
    c = _small()
    assert c.prompt_text("art-9-1-a", "en", {"art-9-1-a"}) == c.index_text("art-9-1-a", "en")


def test_build_prompt_puts_parents_first_and_keeps_ids():
    from kompass.qa import build_prompt

    _, user = build_prompt("q", ["art-9-1-b", "art-9-1"], _small(), "en", compact=True)
    assert user.index('id="art-9-1"') < user.index('id="art-9-1-b"')
    assert user.count("Providers shall:") == 1


def test_compact_budget_counts_children_compactly():
    from kompass.retrieve import budget

    c = _small()
    hits = [Hit(id=u, score=0) for u in ("art-9-1", "art-9-1-a", "art-9-1-b")]
    full = sum(len(c.index_text(h.id, "en")) for h in hits)
    compact = len(c.index_text("art-9-1", "en")) + len("(a) keep logs;") + \
        len("(b) report serious incidents to the authority.")
    assert compact < full
    assert len(budget(hits, c, "en", compact, compact=True)) == 3
    assert len(budget(hits, c, "en", compact, compact=False)) < 3


def test_quote_from_the_introduction_verifies_a_point_citation():
    from kompass.qa import quote_found

    c = _small()
    quote = "Providers shall: report serious incidents to the authority."
    assert quote_found(quote, [c.index_text("art-9-1-b", "en")])


def test_production_default_keeps_lists_and_compact_off():
    from kompass.retrieve import RetrievalConfig

    cfg = RetrievalConfig()
    assert "list" not in cfg.expansions and "definition" in cfg.expansions and not cfg.compact
