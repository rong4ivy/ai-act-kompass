import httpx
import pytest

from kompass.fetch import CELLAR_URL, fetch_act


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_sends_cellar_headers(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == CELLAR_URL
        assert "application/xhtml+xml" in request.headers["accept"]
        assert request.headers["accept-language"] == "deu"
        return httpx.Response(
            200, content=b"<html>ok</html>",
            headers={"content-type": "application/xhtml+xml;charset=UTF-8"},
        )

    path = fetch_act("de", tmp_path, client=_client(handler))
    assert path.name == "aiact_de.xhtml"
    assert path.read_bytes() == b"<html>ok</html>"


def test_fetch_rejects_non_xhtml(tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"<html>challenge</html>",
                              headers={"content-type": "text/html"})

    with pytest.raises(ValueError):
        fetch_act("en", tmp_path, client=_client(handler))


def test_cellar_url_uses_https():
    assert CELLAR_URL.startswith("https://")


def test_fetch_consolidated_version(tmp_path):
    from kompass.fetch import CONSOLIDATED_URL

    def handler(request):
        assert str(request.url) == CONSOLIDATED_URL
        return httpx.Response(200, content=b"<html>c</html>",
                              headers={"content-type": "application/xhtml+xml"})

    path = fetch_act("en", tmp_path, client=_client(handler), consolidated=True)
    assert path.name == "aiact_en_cons.xhtml"
    assert CONSOLIDATED_URL.endswith("/02024R1689-20260727")
