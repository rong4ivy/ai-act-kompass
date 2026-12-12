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


@app.callback()
def main() -> None:
    """AI Act Kompass."""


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
