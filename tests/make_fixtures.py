"""Cut a small excerpt of the real act into tests/fixtures (run once after `kompass fetch`)."""

from pathlib import Path

from lxml import etree, html

IDS = ["rct_1", "rct_27", "art_3", "art_4", "art_6", "art_50", "anx_III"]
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for lang in ("en", "de"):
        doc = html.fromstring((ROOT / f"data/raw/aiact_{lang}.xhtml").read_bytes(),
                              parser=html.HTMLParser(encoding="utf-8"))
        parts = []
        for i in IDS:
            (el,) = doc.xpath(f'//*[@id="{i}"]')
            parts.append(etree.tostring(el, encoding="unicode"))
        out = "<html><body>\n" + "\n".join(parts) + "\n</body></html>\n"
        (ROOT / f"tests/fixtures/{lang}_excerpt.xhtml").write_text(out, encoding="utf-8")


if __name__ == "__main__":
    main()
