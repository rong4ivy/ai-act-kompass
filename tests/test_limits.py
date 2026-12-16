import json

import pytest
from fastapi.testclient import TestClient

from kompass.api import create_app
from kompass.limits import Limits, MeteredLLM, RateLimiter, SpendTracker, client_ip, cost_eur
from tests.fakes import FakeLLM, FakeRetriever


class Clock:
    def __init__(self, t=1_765_000_000.0):  # 2025-12-06 UTC
        self.t = t

    def __call__(self):
        return self.t


def test_rate_limiter_minute_and_day():
    clock = Clock()
    rl = RateLimiter(per_minute=10, per_day=100, clock=clock)
    assert all(rl.hit("1.2.3.4") is None for _ in range(10))
    assert rl.hit("1.2.3.4") == "minute"
    assert rl.hit("5.6.7.8") is None  # other clients unaffected
    for _ in range(9):
        clock.t += 61
        assert all(rl.hit("1.2.3.4") is None for _ in range(10))
    clock.t += 61
    assert rl.hit("1.2.3.4") == "day"  # 100 used today


def test_spend_tracker_caps_and_persists(tmp_path):
    path = tmp_path / "spend.json"
    clock = Clock()
    st = SpendTracker(daily_eur=1.0, monthly_eur=1.5, path=path, clock=clock)
    assert st.allowed()
    st.add(0.6)
    st.add(0.5)
    assert not st.allowed()  # 1.1 >= 1.0 today
    again = SpendTracker(daily_eur=1.0, monthly_eur=1.5, path=path, clock=clock)
    assert not again.allowed()  # survives a restart
    clock.t += 86_400  # next day: the daily budget resets, the monthly one does not
    assert again.allowed()
    again.add(0.5)
    assert not again.allowed()  # 1.6 >= 1.5 this month
    assert json.loads(path.read_text())["month_eur"] == pytest.approx(1.6)


def test_cost_estimate():
    assert cost_eur({"prompt_tokens": 1_000_000, "completion_tokens": 0}) == pytest.approx(0.1)
    assert cost_eur({"prompt_tokens": 0, "completion_tokens": 1_000_000}) == pytest.approx(0.3)
    assert cost_eur({}) == 0


def test_metered_llm_adds_cost(tmp_path):
    st = SpendTracker(daily_eur=1, monthly_eur=1, path=tmp_path / "s.json", clock=Clock())
    llm = MeteredLLM(FakeLLM({"answer": "x"}), st)
    llm.complete_json("s", "u")
    assert st.state["day_eur"] > 0


class Req:
    def __init__(self, xff=None, host="10.0.0.1"):
        self.headers = {"x-forwarded-for": xff} if xff else {}
        self.client = type("C", (), {"host": host})()


def test_client_ip_trusts_proxy_only_when_configured():
    assert client_ip(Req("6.6.6.6, 1.2.3.4"), trust_proxy=False) == "10.0.0.1"
    assert client_ip(Req("6.6.6.6, 1.2.3.4"), trust_proxy=True) == "1.2.3.4"
    assert client_ip(Req(None), trust_proxy=True) == "10.0.0.1"


def app_with(tmp_path, llm=None, **kw):
    limits = Limits(rate=RateLimiter(**kw.get("rate", {})),
                    spend=SpendTracker(daily_eur=kw.get("daily", 2.0), monthly_eur=20.0,
                                       path=tmp_path / "spend.json"),
                    trust_proxy=kw.get("trust", 0))
    llm = llm or FakeLLM({"answer": "x", "citations": [], "unsupported": True})
    return TestClient(create_app(FakeRetriever([]), None, llm, limits=limits)), llm


def test_body_too_large(tmp_path, fixture_corpus):
    c, _ = app_with(tmp_path)
    r = c.post("/ask", content=b'{"question": "' + b"x" * 17_000 + b'"}',
               headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_rate_limited_localized(tmp_path):
    c, _ = app_with(tmp_path, rate={"per_minute": 1, "per_day": 100})
    c.post("/classify", json={"description": "", "lang": "de"})
    r = c.post("/classify", json={"description": "x", "lang": "de"},
               headers={"accept-language": "de"})
    assert r.status_code == 429 and "Anfragen" in r.json()["detail"]
    r = c.post("/classify", json={"description": "x"}, headers={"accept-language": "en-GB"})
    assert r.status_code == 429 and "requests" in r.json()["detail"]


def test_spend_cap_refuses_before_llm_call(tmp_path):
    llm = FakeLLM({"answer": "x"})
    c, _ = app_with(tmp_path, llm=llm, daily=0.0)
    r = c.post("/ask", json={"question": "Was ist ein KI-System?"},
               headers={"accept-language": "de"})
    assert r.status_code == 503 and "Kapazität" in r.json()["detail"]
    assert llm.calls == []


def test_unit_and_health_not_rate_limited(tmp_path, fixture_corpus):
    limits = Limits(rate=RateLimiter(per_minute=1, per_day=1),
                    spend=SpendTracker(1, 1, tmp_path / "s.json"), trust_proxy=False)
    c = TestClient(create_app(FakeRetriever([]), fixture_corpus, FakeLLM({}), limits=limits))
    assert all(c.get("/health").status_code == 200 for _ in range(3))
    assert all(c.get("/unit/art-6-2").status_code == 200 for _ in range(3))


def test_limit_responses_carry_security_headers(tmp_path):
    c, _ = app_with(tmp_path, daily=0.0)
    r = c.post("/ask", json={"question": "x"})
    assert r.status_code == 503 and "Content-Security-Policy" in r.headers


def test_serve_enables_limits(monkeypatch):
    from typer.testing import CliRunner

    from kompass import cli

    seen = {}
    monkeypatch.setattr(cli, "_load", lambda rerank: (FakeRetriever([]), None))
    monkeypatch.setattr(cli, "_llm", lambda: FakeLLM({}))
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: seen.update(app=app, **kw))
    monkeypatch.setenv("KOMPASS_SPEND_FILE", "/nonexistent-dir-for-test/spend.json")
    import kompass.api

    created = {}
    real = kompass.api.create_app
    monkeypatch.setattr(kompass.api, "create_app",
                        lambda *a, **kw: created.update(kw) or real(*a, **kw))
    CliRunner().invoke(cli.app, ["serve"])
    assert isinstance(created.get("limits"), Limits)


def test_client_ip_counts_trusted_proxy_hops():
    # Two trusted hops (e.g. Google's front end appends client and its own address).
    assert client_ip(Req("6.6.6.6, 1.2.3.4, 35.1.1.1"), trust_proxy=2) == "1.2.3.4"
    # Fewer entries than hops: fall back to the leftmost, never crash.
    assert client_ip(Req("1.2.3.4"), trust_proxy=2) == "1.2.3.4"


def test_limits_from_env_reads_proxy_hops(monkeypatch, tmp_path):
    monkeypatch.setenv("KOMPASS_SPEND_FILE", str(tmp_path / "s.json"))
    monkeypatch.setenv("KOMPASS_TRUST_PROXY", "2")
    assert Limits.from_env().trust_proxy == 2
    monkeypatch.delenv("KOMPASS_TRUST_PROXY")
    assert Limits.from_env().trust_proxy == 0


def test_health_shows_forwarding_only_when_debug_enabled(monkeypatch, tmp_path):
    c, _ = app_with(tmp_path)
    assert "xff" not in c.get("/health").json()
    monkeypatch.setenv("KOMPASS_DEBUG_IP", "1")
    body = c.get("/health", headers={"X-Forwarded-For": "6.6.6.6, 1.2.3.4"}).json()
    assert body["xff"] == "6.6.6.6, 1.2.3.4" and body["client"] == "testclient"


def test_ipv6_clients_are_limited_per_64_block():
    from kompass.limits import rate_key

    assert rate_key("2a02:8070:8a83:f80:18d2:74a7:ff81:6be9") == rate_key("2a02:8070:8a83:f80::1")
    assert rate_key("2a02:8070:8a83:f80::1") != rate_key("2a02:8070:8a83:f81::1")
    assert rate_key("1.2.3.4") == "1.2.3.4"
    assert rate_key("unknown") == "unknown"


def test_rotating_ipv6_addresses_hit_the_limit(tmp_path):
    c, _ = app_with(tmp_path, rate={"per_minute": 2}, trust=1)
    codes = [c.post("/ask", json={"question": "x"},
                    headers={"X-Forwarded-For": f"2a02:8070:8a83:f80::{i}"}).status_code
             for i in range(3)]
    assert codes == [200, 200, 429]


def test_rate_limiter_forgets_addresses_after_the_day():
    now = [1_800_000_000.0]
    r = RateLimiter(clock=lambda: now[0])
    r.hit("1.2.3.4")
    now[0] += 86_400
    r.hit("5.6.7.8")
    assert "1.2.3.4" not in r._day and "1.2.3.4" not in r._minute


def test_serve_runs_a_single_process(monkeypatch):
    """Rate limits and the spend counter live in memory: several workers would multiply them."""
    from typer.testing import CliRunner

    from kompass import cli

    seen = {}
    monkeypatch.setattr(cli, "_load", lambda rerank: (FakeRetriever([]), None))
    monkeypatch.setattr(cli, "_llm", lambda: FakeLLM({}))
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: seen.update(kw))
    CliRunner().invoke(cli.app, ["serve"])
    assert seen and seen.get("workers", 1) == 1
