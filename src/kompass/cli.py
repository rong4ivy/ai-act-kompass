"""Command-line interface: `kompass fetch | build | ask | classify | eval-seed | eval-risk-seed |
serve`."""

import json
from pathlib import Path

import typer

from kompass.fetch import fetch_act

app = typer.Typer(no_args_is_help=True, add_completion=False)

DATA = Path("data")


@app.command()
def fetch(dest: Path = DATA / "raw") -> None:
    """Download the AI Act (EN and DE) from the Publications Office: the Official Journal text
    (for recitals) and the official consolidated version (articles and annexes)."""
    for lang in ("en", "de"):
        for consolidated in (False, True):
            path = fetch_act(lang, dest, consolidated=consolidated)
            typer.echo(f"{lang}: {path} ({path.stat().st_size:,} bytes)")


EURLEX = "https://eur-lex.europa.eu/eli/reg/2024/1689/oj"


def _load(rerank: bool):
    """(retriever, corpus) from the built data; patched in tests."""
    from kompass.retrieve import load_retriever

    retriever = load_retriever(DATA / "corpus", DATA / "index", rerank=rerank)
    return retriever, retriever.corpus


def _llm():
    from kompass.llm import MistralLLM

    return MistralLLM()


@app.command()
def ask(
    question: str,
    lang: str | None = typer.Option(None, "--lang", help="de or en (default: detected)"),
    rerank: bool = typer.Option(True, "--rerank/--no-rerank"),
    k: int = typer.Option(8, "--k"),
) -> None:
    """Answer a question about the AI Act, with citations."""
    import os

    from kompass.qa import answer

    retriever, corpus = _load(rerank)
    try:
        result = answer(question, retriever, corpus, _llm(), lang=lang, k=k)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from None
    typer.echo(result.text)
    if result.citations:
        typer.echo("")
        for uid in result.citations:
            unit = corpus.get(uid, result.question_lang)
            label = corpus.breadcrumb(uid, result.question_lang)
            typer.echo(f"{uid} — {label}: {unit.text[:120]}")
        typer.echo(f"Source: {EURLEX}")
    if result.error and not os.environ.get("MISTRAL_API_KEY"):
        typer.echo("\nSet MISTRAL_API_KEY to enable answers (see .env.example).")


@app.command("eval-seed")
def eval_seed(
    path: Path = Path("eval/seed_qa.jsonl"),
    rerank: bool = typer.Option(True, "--rerank/--no-rerank"),
) -> None:
    """Retrieval smoke test on the seed questions: recall@8 and MRR."""
    from kompass.seed_eval import load_items, seed_metrics

    retriever, _ = _load(rerank)
    m = seed_metrics(load_items(path), retriever)
    typer.echo(f"n={m['n']}  recall@8={m['recall@8']:.3f}  mrr={m['mrr']:.3f}")


@app.command("eval")
def eval_(
    part: str = typer.Argument(..., help="retrieval | qa | risk"),
    split: str = typer.Option("dev", "--split", help="dev or test"),
    config: str = typer.Option("baseline", "--config", help="named retrieval configuration"),
    repeat: int = typer.Option(1, "--repeat"),
    yes: bool = typer.Option(False, "--yes", help="confirm the estimated LLM cost"),
    out: str = typer.Option("", "--out", help="result file (default: eval/results/...)"),
    round_: int = typer.Option(0, "--round", help="only items of this round (0 = all)"),
) -> None:
    """Evaluate on the grouped dev/test set (test: verified items only)."""
    import datetime

    from kompass import evaluate
    from kompass.evaldata import load_qa, load_risk, select

    if part not in ("retrieval", "qa", "risk") or split not in ("dev", "test") \
            or config not in evaluate.CONFIGS:
        raise typer.BadParameter(f"part/split/config; configs: {', '.join(evaluate.CONFIGS)}")
    verified_only = split == "test"
    items = select(load_risk(Path("eval/risk.jsonl")) if part == "risk"
                   else load_qa(Path("eval/qa.jsonl")), split, verified_only, round_ or None)
    if part != "retrieval":
        eur = evaluate.estimate_eur(part, len(items), repeat)
        typer.echo(f"{len(items)} items x {repeat}: estimated cost up to EUR {eur:.2f}")
        if not yes:
            typer.echo("Re-run with --yes to start (calls the Mistral API).")
            raise typer.Exit(1)
    cfg = evaluate.CONFIGS[config]
    retriever, corpus = _load(cfg.rerank)
    retriever.config = cfg
    if part == "retrieval":
        result = evaluate.retrieval_metrics(items, retriever, corpus)
    elif part == "qa":
        from kompass.llm import MistralLLM
        from kompass.qa import answer

        meter = evaluate.Meter(_llm())
        judge = evaluate.make_judge(MistralLLM(model=evaluate.JUDGE_MODEL))
        result = evaluate.answer_metrics(
            items, lambda it: answer(it.question, retriever, corpus, meter, lang=it.lang),
            judge, corpus, repeat=repeat, meter=meter)
    else:
        from kompass.risk.graph import run_stream
        from kompass.risk.nodes import Deps

        meter = evaluate.Meter(_llm())
        deps = Deps(retriever=retriever, corpus=corpus, llm=meter)
        result = evaluate.risk_metrics(
            items, lambda d, a, lang: list(run_stream(d, a, lang, deps))[-1], repeat=repeat,
            meter=meter)
    result.update(part=part, split=split, config=config, repeat=repeat, items=len(items),
                  round=round_ or "all")
    path = Path(out or f"eval/results/{datetime.date.today()}-{part}-{config}-{split}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary = {k: v for k, v in result.items() if k not in ("records", "confusion", "ci")}
    typer.echo(json.dumps(summary, ensure_ascii=False))
    typer.echo(f"-> {path}")


def _risk_runner(rerank: bool):
    from kompass.risk.graph import run_stream
    from kompass.risk.nodes import Deps

    retriever, corpus = _load(rerank)
    deps = Deps(retriever=retriever, corpus=corpus, llm=_llm())

    def run(description: str, answers: list[dict], lang: str):
        return list(run_stream(description, answers, lang, deps))[-1]

    return run, corpus


@app.command()
def classify(
    description: str,
    lang: str | None = typer.Option(None, "--lang", help="de or en (default: detected)"),
    rerank: bool = typer.Option(False, "--rerank/--no-rerank"),
) -> None:
    """Risk check: classify a described AI system under the AI Act, with citations.
    Follow-up questions are printed and treated as unanswered."""
    from kompass.labels import display_label
    from kompass.risk.graph import prepare_risk

    try:
        description, answers, lang = prepare_risk(description, None, lang)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from None
    run, _ = _risk_runner(rerank)
    kind, data = run(description, answers, lang)
    if kind == "followup":
        typer.echo("Follow-up questions (treated as unanswered):")
        for q in data["questions"]:
            typer.echo(f"  - {q}")
        kind, data = run(description, [{"q": q, "a": ""} for q in data["questions"]], lang)
    _print_report(data, display_label)


CATEGORY = {"prohibited": "Prohibited / Verboten", "high_risk": "High-risk / Hochrisiko",
            "transparency": "Transparency obligations / Transparenzpflichten",
            "minimal": "Minimal risk / Minimales Risiko",
            "out_of_scope": "Out of scope / Nicht anwendbar",
            "unclear": "Unclear / Unklar"}


def _print_report(r: dict, label) -> None:
    lang = r["lang"]

    def cites(ids):
        return ", ".join(label(i, lang) for i in ids)

    if r["error"]:
        typer.echo("The language model is unavailable. Set MISTRAL_API_KEY (see .env.example).",
                   err=True)
        raise typer.Exit(1)
    typer.echo(f"\n== {CATEGORY.get(r['category'], r['category'])} ==\n")
    for c in r["checks"]:
        verdict = "skipped" if c["skipped"] else c["verdict"]
        typer.echo(f"[{c['check']}] {verdict}" + (f"  ({cites(c['citations'])})"
                                                  if c["citations"] else ""))
        if c["reasoning"] and not c["skipped"]:
            typer.echo(f"    {c['reasoning']}")
    for g in r["obligations"]:
        typer.echo(f"\n{g['role']}:")
        for it in g["items"]:
            typer.echo(f"  - {it['text']} ({cites(it['citations'])})")
    if r["gpai_note"]:
        typer.echo(f"\n{r['gpai_note']['text']} ({cites(r['gpai_note']['citations'])})")
    if r["dates"]:
        typer.echo("")
        for d in r["dates"]:
            was = f" [previously {d['original']}]" if d.get("original") else ""
            typer.echo(f"{d['date']}{was}  {d['what']} ({cites(d['citations'])})")
    typer.echo(f"\n{r['dates_note']}")
    for a in r["assumptions"]:
        typer.echo(f"* {a}")
    typer.echo(f"\n{r['disclaimer']}")


@app.command("eval-risk-seed")
def eval_risk_seed(
    path: Path = Path("eval/risk_seed.jsonl"),
    rerank: bool = typer.Option(False, "--rerank/--no-rerank"),
) -> None:
    """Risk-check accuracy on the seed scenarios (needs MISTRAL_API_KEY)."""
    from kompass.seed_eval import load_items, risk_seed_metrics

    run, _ = _risk_runner(rerank)
    items = load_items(path)
    m = risk_seed_metrics(items, run)
    typer.echo(f"n={m['n']}  accuracy={m['accuracy']:.3f}")
    for gold, row in sorted(m["confusion"].items()):
        typer.echo(f"  {gold:<13} -> " + ", ".join(f"{p}: {n}" for p, n in sorted(row.items())))


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    rerank: bool = typer.Option(False, "--rerank/--no-rerank"),
) -> None:
    """Run the web service (default without reranker: see eval/README.md)."""
    import uvicorn

    from kompass import api
    from kompass.limits import Limits

    retriever, corpus = _load(rerank)
    app_ = api.create_app(retriever, corpus, _llm(), limits=Limits.from_env())
    # One process only: rate limits and the spend counter live in memory (tests/test_limits.py).
    uvicorn.run(app_, host=host, port=port, access_log=False,
                proxy_headers=False)  # client IPs are handled by kompass.limits.client_ip


@app.callback()
def main() -> None:
    """AI Act Kompass."""
    from kompass.envfile import load_env

    load_env()


@app.command()
def build(
    raw: Path = DATA / "raw",
    corpus_dir: Path = DATA / "corpus",
    index_dir: Path = DATA / "index",
    corpus_only: bool = typer.Option(False, "--corpus-only"),
) -> None:
    """Parse the raw act into the corpus (and build the search indexes)."""
    from kompass.corpus import Corpus

    corpus = Corpus.build(raw)
    corpus.save(corpus_dir)
    (corpus_dir / "amended_conflicts.json").write_text(
        json.dumps(corpus.amended_conflicts, indent=1) + "\n", encoding="utf-8")
    edges = {lang: sum(len(corpus.get(i, lang).refs) for i in corpus.ids) for lang in ("en", "de")}
    typer.echo(f"corpus: {len(corpus.ids)} units per language, edges en={edges['en']} "
               f"de={edges['de']} -> {corpus_dir}")
    if corpus_only:
        return
    _build_indexes(corpus, index_dir)


@app.command()
def index(corpus_dir: Path = DATA / "corpus", index_dir: Path = DATA / "index") -> None:
    """Build the search indexes from an existing corpus (no raw download needed)."""
    from kompass.corpus import Corpus

    _build_indexes(Corpus.load(corpus_dir), index_dir)


def _build_indexes(corpus, index_dir: Path) -> None:
    from kompass.dense import E5Embedder
    from kompass.retrieve import build_indexes

    build_indexes(corpus, index_dir, E5Embedder())
    typer.echo(f"indexes -> {index_dir}")
