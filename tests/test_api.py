import pytest
from fastapi.testclient import TestClient

from kompass.api import create_app
from tests.fakes import FakeLLM, FakeRetriever

NOTICE_DE = ("Sie interagieren mit einem KI-System. Die Antworten sind Informationen, keine "
             "Rechtsberatung. Ihre Fragen werden nicht gespeichert.")
NOTICE_EN = ("You are interacting with an AI system. Answers are information, not legal advice. "
             "Your questions are not stored.")
OK_REPLY = {"claims": [{"text": "Deployers must disclose deep fakes.", "citations": ["art-50-4"],
                         "quote": "Deployers of an AI system that generates or manipulates image"}],
             "unsupported": False}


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
    assert h["strict-transport-security"].startswith("max-age=31536000")
    assert "camera=()" in h["permissions-policy"]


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


# --- /classify ---
from tests.fakes import RoutingLLM  # noqa: E402

RISK_REPLIES = {
    "extract": {"summary": "Chatbot", "role": "provider", "interacts_with_people": True,
                "missing": []},
    "check:scope": {"verdict": "in_scope", "reasoning": "r", "citations": ["art-3-pt-1"]},
    "check:prohibited": {"verdict": "not_prohibited", "reasoning": "r", "citations": ["art-6-2"]},
    "check:high_risk": {"verdict": "not_high_risk", "reasoning": "r", "citations": ["art-6-2"]},
    "check:transparency": {"applicable": ["art-50-1"], "reasoning": "r",
                           "citations": ["art-50-1"]},
}


def risk_client(corpus, replies=None):
    llm = RoutingLLM(replies or RISK_REPLIES)
    return TestClient(create_app(FakeRetriever(["art-6-2"]), corpus, llm))


def test_classify_stream(fixture_corpus, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    r = risk_client(fixture_corpus).post("/classify", json={
        "description": "Our GEHEIM-SYSTEM-9 chatbot answers customers.", "lang": "en"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert [e for e, _ in events][-1] == "report"
    assert [d["stage"] for e, d in events if e == "stage"] == [
        "extract", "scope", "prohibited", "high_risk", "transparency", "compile"]
    report = events[-1][1]
    assert report["category"] == "transparency"
    cited = {c for ch in report["checks"] for c in ch["citations"]}
    cited |= {c for g in report["obligations"] for it in g["items"] for c in it["citations"]}
    cited |= {c for d in report["dates"] for c in d["citations"]}
    assert cited <= set(report["labels"])
    assert report["labels"]["art-50-1"] == "Art. 50(1)"
    assert all("GEHEIM-SYSTEM-9" not in rec.getMessage() and
               all("GEHEIM-SYSTEM-9" not in str(v) for v in vars(rec).values())
               for rec in caplog.records)


def test_classify_followup_event(fixture_corpus):
    replies = dict(RISK_REPLIES)
    replies["extract"] = {**RISK_REPLIES["extract"], "missing": ["users"]}
    replies["followup"] = {"questions": ["Who uses it?"]}
    events = parse_sse(risk_client(fixture_corpus, replies).post(
        "/classify", json={"description": "A chatbot.", "lang": "en"}).text)
    assert events[-1] == ("followup", {"questions": ["Who uses it?"]})


def test_classify_validation(fixture_corpus):
    c = risk_client(fixture_corpus)
    r = c.post("/classify", json={"description": "x" * 4001, "lang": "en"})
    assert r.status_code == 422 and "4000" in r.json()["detail"]
    r = c.post("/classify", json={"description": "ok", "lang": "de",
                                  "answers": [{"q": "a", "a": "b"}] * 4})
    assert r.status_code == 422 and "Höchstens 3" in r.json()["detail"]


def test_unit_reports_version(fixture_corpus):
    c = TestClient(create_app(FakeRetriever([]), fixture_corpus, FakeLLM({})))
    body = c.get("/unit/art-6-2").json()
    assert body["version"] == "oj-2024" and body["amended"] is None


def test_imprint_comes_from_environment_and_is_escaped(client, monkeypatch):
    monkeypatch.setenv("KOMPASS_IMPRINT_NAME", "Erika <b>Muster</b>")
    monkeypatch.setenv("KOMPASS_IMPRINT_ADDRESS", "Musterstr. 1|72070 Tübingen|Deutschland")
    monkeypatch.setenv("KOMPASS_IMPRINT_EMAIL", "kontakt@example.org")
    html = client.get("/impressum").text
    assert "Angaben gemäß § 5 DDG" in html
    assert "Erika &lt;b&gt;Muster&lt;/b&gt;" in html and "<b>Muster" not in html
    assert "Musterstr. 1<br>72070 Tübingen<br>Deutschland" in html
    assert 'href="mailto:kontakt@example.org"' in html
    assert "keine Rechtsberatung" in html


def test_imprint_without_details_says_so(client, monkeypatch):
    for k in ("KOMPASS_IMPRINT_NAME", "KOMPASS_IMPRINT_ADDRESS", "KOMPASS_IMPRINT_EMAIL"):
        monkeypatch.delenv(k, raising=False)
    r = client.get("/impressum")
    assert r.status_code == 200 and "wird vor der Veröffentlichung ergänzt" in r.text
