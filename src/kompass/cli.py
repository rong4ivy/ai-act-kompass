"""Command-line interface: `kompass fetch | build | ask | eval-seed`."""

from pathlib import Path

import typer

from kompass.fetch import fetch_act

app = typer.Typer(no_args_is_help=True, add_completion=False)

DATA = Path("data")


@app.command()
def fetch(dest: Path = DATA / "raw") -> None:
    """Download the AI Act (EN and DE) from the Publications Office."""
    for lang in ("en", "de"):
        path = fetch_act(lang, dest)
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


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    rerank: bool = typer.Option(False, "--rerank/--no-rerank"),
) -> None:
    """Run the web service (default without reranker: see eval/README.md)."""
    import uvicorn

    from kompass.api import create_app

    retriever, corpus = _load(rerank)
    uvicorn.run(create_app(retriever, corpus, _llm()), host=host, port=port, access_log=False)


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
    edges = {lang: sum(len(corpus.get(i, lang).refs) for i in corpus.ids) for lang in ("en", "de")}
    typer.echo(f"corpus: {len(corpus.ids)} units per language, edges en={edges['en']} "
               f"de={edges['de']} -> {corpus_dir}")
    if corpus_only:
        return
    _build_indexes(corpus, index_dir)


def _build_indexes(corpus, index_dir: Path) -> None:
    from kompass.dense import E5Embedder
    from kompass.retrieve import build_indexes

    build_indexes(corpus, index_dir, E5Embedder())
    typer.echo(f"indexes -> {index_dir}")
