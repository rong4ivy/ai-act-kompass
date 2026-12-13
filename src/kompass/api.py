"""HTTP service: the web page, unit lookup and (Task 3) streaming answers."""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from kompass.corpus import Corpus
from kompass.labels import display_label, eurlex_url

WEB = Path(__file__).parent / "web"
LANGS = ("de", "en")

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def create_app(retriever, corpus: Corpus, llm) -> FastAPI:
    app = FastAPI(title="AI Act Kompass", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.retriever, app.state.corpus, app.state.llm = retriever, corpus, llm

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/datenschutz", include_in_schema=False)
    def privacy():
        return FileResponse(WEB / "privacy.html")

    @app.get("/impressum", include_in_schema=False)
    def imprint():
        return FileResponse(WEB / "imprint.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "units": len(corpus.ids)}

    @app.get("/unit/{uid}")
    def unit(uid: str, lang: str | None = None):  # noqa: ARG001 — both languages are returned
        if not corpus.exists(uid):
            raise HTTPException(status_code=404, detail="unknown unit")
        return {
            "id": uid,
            "label": {lg: display_label(uid, lg) for lg in LANGS},
            "heading": {lg: corpus.breadcrumb(uid, lg) for lg in LANGS},
            "text": {lg: corpus.full_text(uid, lg) for lg in LANGS},
            "eurlex": {lg: eurlex_url(uid, lg) for lg in LANGS},
        }

    return app
