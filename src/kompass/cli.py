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
