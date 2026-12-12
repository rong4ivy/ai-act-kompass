"""Download the AI Act from the Publications Office Cellar API.

eur-lex.europa.eu sits behind a bot challenge, so we use the official Cellar
content-negotiation endpoint, which serves the same Official Journal XHTML.
"""

from pathlib import Path
from typing import Literal

import httpx

CELLAR_URL = "https://publications.europa.eu/resource/celex/32024R1689"
LANG_HEADER = {"en": "eng", "de": "deu"}


def fetch_act(
    lang: Literal["en", "de"], dest_dir: Path, client: httpx.Client | None = None
) -> Path:
    """Fetch the act in one language and write it to dest_dir/aiact_{lang}.xhtml."""
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=60)
    try:
        resp = client.get(
            CELLAR_URL,
            headers={"Accept": "application/xhtml+xml", "Accept-Language": LANG_HEADER[lang]},
        )
        resp.raise_for_status()
    finally:
        if own:
            client.close()
    ctype = resp.headers.get("content-type", "")
    if "application/xhtml+xml" not in ctype:
        raise ValueError(f"Expected XHTML from Cellar, got {ctype!r}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / f"aiact_{lang}.xhtml"
    path.write_bytes(resp.content)
    return path
