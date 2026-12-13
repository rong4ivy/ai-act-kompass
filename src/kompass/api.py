"""HTTP service: the web page, unit lookup and (Task 3) streaming answers."""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kompass.corpus import Corpus
from kompass.labels import display_label, eurlex_url
from kompass.qa import answer_stream, prepare

WEB = Path(__file__).parent / "web"
LANGS = ("de", "en")

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class AskRequest(BaseModel):
    question: str
    lang: str | None = None


def _frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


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

    @app.post("/ask")
    def ask(req: AskRequest):
        try:
            question, lang = prepare(req.question, req.lang)
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=422)

        def events():
            for event, data in answer_stream(question, retriever, corpus, llm, lang):
                if event == "answer":
                    al = data["question_lang"]
                    data["sources"] = [{"id": c, "label": display_label(c, al),
                                        "heading": corpus.breadcrumb(c, al)}
                                       for c in data["citations"]]
                yield _frame(event, data)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store",
                                          "X-Accel-Buffering": "no"})

    return app
