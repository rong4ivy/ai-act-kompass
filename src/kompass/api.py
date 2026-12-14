"""HTTP service: the web page, unit lookup and (Task 3) streaming answers."""

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kompass.corpus import Corpus
from kompass.labels import display_label, eurlex_url
from kompass.limits import LIMITED_PATHS, MAX_BODY, Limits, MeteredLLM, client_ip, message, rate_key
from kompass.qa import answer_stream, prepare

WEB = Path(__file__).parent / "web"
LANGS = ("de", "en")

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # Browsers ignore HSTS over plain HTTP, so this is harmless in local use.
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


class AskRequest(BaseModel):
    question: str
    lang: str | None = None


class ClassifyRequest(BaseModel):
    description: str
    answers: list[dict] | None = None
    lang: str | None = None


def _report_labels(report: dict) -> dict[str, str]:
    ids = {c for ch in report["checks"] for c in ch["citations"]}
    ids |= {c for g in report["obligations"] for it in g["items"] for c in it["citations"]}
    ids |= {c for d in report["dates"] for c in d["citations"]}
    if report.get("gpai_note"):
        ids |= set(report["gpai_note"]["citations"])
    return {i: display_label(i, report["lang"]) for i in sorted(ids)}


def _frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


IMPRINT_PLACEHOLDER = (
    '<p lang="de">Impressum wird vor der Veröffentlichung ergänzt.</p>\n'
    '  <p lang="en">The imprint will be added before publication.</p>')


def _imprint_html() -> str:
    """The imprint page. Name, address and email come from the environment (set at deploy time
    from a git-ignored file), so personal details never enter the public repository."""
    from html import escape

    env = os.environ.get
    name, address, email = (env("KOMPASS_IMPRINT_NAME"), env("KOMPASS_IMPRINT_ADDRESS"),
                            env("KOMPASS_IMPRINT_EMAIL"))
    if not (name and address and email):
        body = IMPRINT_PLACEHOLDER
    else:
        lines = "<br>".join(escape(x.strip()) for x in address.split("|") if x.strip())
        mail = escape(email.strip(), quote=True)
        body = (
            "<h2>Angaben gemäß § 5 DDG</h2>\n"
            f"  <p>{escape(name.strip())}<br>{lines}</p>\n"
            "  <h2>Kontakt</h2>\n"
            f'  <p>E-Mail: <a href="mailto:{mail}">{mail}</a></p>\n'
            '  <h2 lang="en">Note / Hinweis</h2>\n'
            '  <p lang="de">AI Act Kompass ist ein privates, nicht-kommerzielles Projekt. Die '
            "Antworten werden automatisch erzeugt und sind keine Rechtsberatung.</p>\n"
            '  <p lang="en">AI Act Kompass is a private, non-commercial project. Answers are '
            "generated automatically and are not legal advice.</p>")
    return (WEB / "imprint.html").read_text(encoding="utf-8").replace("{{BODY}}", body)


def create_app(retriever, corpus: Corpus, llm, limits: Limits | None = None) -> FastAPI:
    """`limits=None` (tests, local use) disables rate limiting and the spend cap."""
    if limits is not None:
        llm = MeteredLLM(llm, limits.spend)
    app = FastAPI(title="AI Act Kompass", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.retriever, app.state.corpus, app.state.llm = retriever, corpus, llm

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Registered before security_headers, so its responses get the headers too.
        if request.method == "POST" and request.url.path in LIMITED_PATHS:
            lang_header = request.headers.get("accept-language")
            size = request.headers.get("content-length")
            if size is None or not size.isdigit() or int(size) > MAX_BODY:
                return JSONResponse({"detail": message("too_large", lang_header)},
                                    status_code=413)
            if limits is not None:
                over = limits.rate.hit(rate_key(client_ip(request, limits.trust_proxy)))
                if over:
                    return JSONResponse({"detail": message(over, lang_header)},
                                        status_code=429, headers={"Retry-After": "60"})
                if not limits.spend.allowed():
                    return JSONResponse({"detail": message("capacity", lang_header)},
                                        status_code=503)
        return await call_next(request)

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
        return HTMLResponse(_imprint_html())

    @app.get("/health")
    def health(request: Request):
        body = {"status": "ok", "units": len(corpus.ids) if corpus is not None else 0}
        if os.environ.get("KOMPASS_DEBUG_IP") == "1":  # one-off check of proxy headers
            body["xff"] = request.headers.get("x-forwarded-for")
            body["client"] = client_ip(request, limits.trust_proxy if limits else 0)
        return body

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
            "version": corpus.get(uid, "en").version,
            "amended": corpus.get(uid, "en").amended,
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

    @app.post("/classify")
    def classify(req: ClassifyRequest):
        from kompass.risk.graph import prepare_risk, run_stream
        from kompass.risk.nodes import Deps

        try:
            description, answers, lang = prepare_risk(req.description, req.answers, req.lang)
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=422)
        deps = Deps(retriever=retriever, corpus=corpus, llm=llm)

        def events():
            for event, data in run_stream(description, answers, lang, deps):
                if event == "report":
                    data["labels"] = _report_labels(data)
                yield _frame(event, data)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store",
                                          "X-Accel-Buffering": "no"})

    return app
