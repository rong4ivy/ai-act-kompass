import pytest
from fastapi.testclient import TestClient

from kompass.api import create_app
from tests.fakes import FakeLLM, FakeRetriever

NOTICE_DE = ("Sie interagieren mit einem KI-System. Die Antworten sind Informationen, keine "
             "Rechtsberatung. Ihre Fragen werden nicht gespeichert.")
NOTICE_EN = ("You are interacting with an AI system. Answers are information, not legal advice. "
             "Your questions are not stored.")
OK_REPLY = {"answer": "Deployers must disclose deep fakes [art-50-4].",
            "citations": ["art-50-4"], "unsupported": False}


def make_client(corpus, ids=("art-50-4",), reply=None):
    llm = FakeLLM(reply if reply is not None else OK_REPLY)
    return TestClient(create_app(FakeRetriever(list(ids)), corpus, llm)), llm


@pytest.fixture
def client(fixture_corpus):
    return make_client(fixture_corpus)[0]


def test_health(client, fixture_corpus):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "units": len(fixture_corpus.ids)}


def test_unit(client):
    r = client.get("/unit/art-50-4", params={"lang": "en"})
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "art-50-4"
    assert body["label"] == {"de": "Art. 50 Abs. 4", "en": "Art. 50(4)"}
    assert body["text"]["de"].startswith("Betreiber")
    assert body["heading"]["en"].startswith("Article 50 ")
    assert body["eurlex"]["de"].endswith("#art_50")


@pytest.mark.parametrize("bad", ["art-999", "ART-50", "..%2F..%2Fetc", "art-50-4%00"])
def test_unit_unknown_is_404(client, bad):
    assert client.get(f"/unit/{bad}").status_code == 404


@pytest.mark.parametrize("path", ["/", "/health", "/static/app.js", "/unit/art-4"])
def test_security_headers(client, path):
    h = client.get(path).headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert "script-src 'self'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["referrer-policy"] == "no-referrer"


def test_index_has_notices(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert NOTICE_DE in r.text and NOTICE_EN in r.text


@pytest.mark.parametrize("path", ["/datenschutz", "/impressum"])
def test_legal_pages(client, path):
    assert client.get(path).status_code == 200


def parse_sse(text):
    import json

    events = []
    for frame in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in frame.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_ask_streams_stages_then_answer(fixture_corpus):
    client, _ = make_client(fixture_corpus)
    r = client.post("/ask", json={"question": "Who must disclose deep fakes?", "lang": "en"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-store"
    events = parse_sse(r.text)
    assert [e for e, _ in events] == ["stage", "stage", "answer"]
    assert [d["stage"] for e, d in events if e == "stage"] == ["retrieving", "generating"]
    ans = events[-1][1]
    assert ans["citations"] == ["art-50-4"] and not ans["abstained"]
    assert ans["sources"] == [{
        "id": "art-50-4", "label": "Art. 50(4)",
        "heading": "Article 50 Transparency obligations for providers and deployers of certain "
                   "AI systems"}]


def test_ask_empty_retrieval_skips_generating(fixture_corpus):
    client, llm = make_client(fixture_corpus, ids=())
    events = parse_sse(client.post("/ask", json={"question": "Hallo?", "lang": "de"}).text)
    assert [d.get("stage") for e, d in events if e == "stage"] == ["retrieving"]
    assert events[-1][1]["abstained"] and llm.calls == []


def test_ask_too_long_is_422_localized(fixture_corpus):
    client, _ = make_client(fixture_corpus)
    r = client.post("/ask", json={"question": "x" * 2001, "lang": "en"})
    assert r.status_code == 422 and "at most 2000 characters" in r.json()["detail"]
    r = client.post("/ask", json={"question": "Was gilt für " + "x" * 2000, "lang": None})
    assert r.status_code == 422 and "höchstens 2000 Zeichen" in r.json()["detail"]


def test_ask_llm_error_is_200_with_error(fixture_corpus):
    from kompass.llm import LLMError

    client, _ = make_client(fixture_corpus, reply=LLMError("down"))
    events = parse_sse(client.post("/ask", json={"question": "Deep fakes?", "lang": "en"}).text)
    assert events[-1][1]["error"] == "llm_unavailable"


def test_ask_never_logs_question(fixture_corpus, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    client, _ = make_client(fixture_corpus)
    client.post("/ask", json={"question": "Ist GEHEIM-PRODUKT-42 ein Deepfake?", "lang": "de"})
    for rec in caplog.records:
        assert "GEHEIM-PRODUKT-42" not in rec.getMessage()
        assert all("GEHEIM-PRODUKT-42" not in str(v) for v in vars(rec).values())


def test_legal_text_and_brand_are_not_machine_translated(client):
    # Browser auto-translation must not rewrite the brand or the quoted legal text (the panel
    # labels each text with its language; a silent machine translation would be misleading).
    html = client.get("/").text
    assert 'class="brand" href="/" translate="no"' in html
    js = client.get("/static/app.js").text
    assert js.count(".translate = false") >= 2  # source texts and citation buttons
    assert '<div class="panel-head" translate="no">' in html
