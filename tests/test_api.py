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
