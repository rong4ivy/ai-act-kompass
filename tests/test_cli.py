from typer.testing import CliRunner

from kompass import cli
from tests.fakes import FakeLLM, FakeRetriever

runner = CliRunner()


def patch(monkeypatch, fixture_corpus, llm):
    monkeypatch.setattr(cli, "_load", lambda rerank: (FakeRetriever(["art-50-4"]), fixture_corpus))
    monkeypatch.setattr(cli, "_llm", lambda: llm)


def test_ask_prints_answer_and_sources(monkeypatch, fixture_corpus):
    patch(monkeypatch, fixture_corpus, FakeLLM(
        {"claims": [{"text": "Deployers must disclose deep fakes.", "citations": ["art-50-4"],
                         "quote": "Deployers of an AI system that generates or manipulates image"}],
             "unsupported": False}))
    res = runner.invoke(cli.app, ["ask", "Who must disclose deep fakes?", "--lang", "en"])
    assert res.exit_code == 0, res.output
    assert "Deployers must disclose deep fakes" in res.output
    assert any(line.startswith("art-50-4 — ") for line in res.output.splitlines())
    assert "eur-lex.europa.eu/eli/reg/2024/1689/oj" in res.output


def test_ask_without_key_is_friendly(monkeypatch, fixture_corpus):
    from kompass.llm import MistralLLM

    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    patch(monkeypatch, fixture_corpus, MistralLLM())
    res = runner.invoke(cli.app, ["ask", "Wann gilt Artikel 50?"])
    assert res.exit_code == 0, res.output
    assert "KI-Verordnung keine ausreichend belegte Antwort" in res.output
    assert "Set MISTRAL_API_KEY" in res.output
    assert "Traceback" not in res.output


def test_ask_rejects_long_input(monkeypatch, fixture_corpus):
    patch(monkeypatch, fixture_corpus, FakeLLM({}))
    res = runner.invoke(cli.app, ["ask", "x" * 2001, "--lang", "en"])
    assert res.exit_code == 2
    assert "at most 2000 characters" in res.output


def test_classify_command(monkeypatch, fixture_corpus):
    from tests.fakes import RoutingLLM
    from tests.test_api import RISK_REPLIES

    monkeypatch.setattr(cli, "_load", lambda rerank: (FakeRetriever(["art-6-2"]), fixture_corpus))
    monkeypatch.setattr(cli, "_llm", lambda: RoutingLLM(RISK_REPLIES))
    r = CliRunner().invoke(cli.app, ["classify", "A chatbot answers customers.", "--lang", "en"])
    assert r.exit_code == 0, r.output
    assert "Transparency obligations" in r.output
    assert "Art. 50(1)" in r.output and "Digital Omnibus" in r.output


def test_classify_command_rejects_empty(monkeypatch, fixture_corpus):
    monkeypatch.setattr(cli, "_load", lambda rerank: (FakeRetriever([]), fixture_corpus))
    monkeypatch.setattr(cli, "_llm", lambda: None)
    r = CliRunner().invoke(cli.app, ["classify", "  ", "--lang", "en"])
    assert r.exit_code == 2


def test_index_builds_from_committed_corpus(monkeypatch, tmp_path, fixture_corpus):
    seen = {}
    fixture_corpus.save(tmp_path / "corpus")
    monkeypatch.setattr(cli, "_build_indexes", lambda corpus, index_dir: seen.update(
        n=len(corpus.ids), dir=index_dir))
    r = CliRunner().invoke(cli.app, ["index", "--corpus-dir", str(tmp_path / "corpus"),
                                     "--index-dir", str(tmp_path / "idx")])
    assert r.exit_code == 0, r.output
    assert seen == {"n": len(fixture_corpus.ids), "dir": tmp_path / "idx"}
