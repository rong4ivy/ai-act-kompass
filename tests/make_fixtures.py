"""Cut a small excerpt of the real act into tests/fixtures (run once after `kompass fetch`)."""

from pathlib import Path

from lxml import etree, html

IDS = ["rct_1", "rct_27", "art_3", "art_4", "art_6", "art_50", "anx_III"]
CONS_IDS = ["art_3", "art_4", "art_5", "art_6", "art_50", "art_113", "anx_III"]
ROOT = Path(__file__).resolve().parents[1]


def cut(src: Path, ids: list[str], dest: Path) -> None:
    doc = html.fromstring(src.read_bytes(), parser=html.HTMLParser(encoding="utf-8"))
    parts = []
    for i in ids:
        (el,) = doc.xpath(f'//*[@id="{i}"]')
        parts.append(etree.tostring(el, encoding="unicode"))
    out = "<html><body>\n" + "\n".join(parts) + "\n</body></html>\n"
    dest.write_text(out, encoding="utf-8")


def main() -> None:
    for lang in ("en", "de"):
        cut(ROOT / f"data/raw/aiact_{lang}.xhtml", IDS,
            ROOT / f"tests/fixtures/{lang}_excerpt.xhtml")
        cut(ROOT / f"data/raw/aiact_{lang}_cons.xhtml", CONS_IDS,
            ROOT / f"tests/fixtures/{lang}_cons_excerpt.xhtml")


if __name__ == "__main__":
    main()
