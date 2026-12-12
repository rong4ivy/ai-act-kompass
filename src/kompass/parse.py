"""Parse the Official Journal XHTML of the AI Act into `Unit`s with stable IDs.

Structure of the source (Cellar XHTML, "CONVEX" converter):
- recitals:   div#rct_N > table > tr > [td label "(N)", td text]
- articles:   div#art_N > p.oj-ti-art, div.eli-title > p.oj-sti-art, then either
              paragraph divs (id "006.001") or the article text directly
- points:     table > tbody > tr > [td label "(a)" / "4." / "(12)", td text + nested tables]
- annexes:    div#anx_ROMAN > p.oj-doc-ti (label), p.oj-doc-ti (title), content

IDs are language-independent, so EN and DE units align one-to-one.
"""

import re
import unicodedata

from lxml import html
from lxml.html import HtmlElement

from kompass.models import Kind, Unit

PARA_ID = re.compile(r"^(\d{3})\.(\d{3})$")
POINT_LABEL = re.compile(r"^\(?([0-9]+(?:\.[0-9]+)*|[a-z]{1,2}|[ivxlc]+)[.)]?$", re.IGNORECASE)
SECTION_HEAD = re.compile(r"^(?:Section|Abschnitt)\s+([A-Z])\b")


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def _text(el: HtmlElement) -> str:
    return clean(" ".join(el.itertext()))


def _classes(el: HtmlElement) -> set[str]:
    return set((el.get("class") or "").split())


def _strip_notes(doc: HtmlElement) -> None:
    """Remove footnote markers and footnote bodies; keep surrounding text."""
    for span in doc.xpath('//span[contains(@class, "oj-note-tag")]'):
        anchor = span.getparent()
        (anchor if anchor is not None and anchor.tag == "a" else span).drop_tree()
    for note in doc.xpath('//*[contains(@class, "oj-note")]'):
        note.drop_tree()


def _point_label(raw: str) -> str | None:
    m = POINT_LABEL.match(raw.strip())
    return m.group(1).lower() if m else None


def _rows(table: HtmlElement) -> list[HtmlElement]:
    body = table.find("tbody")
    return list((body if body is not None else table).findall("tr"))


class _Builder:
    def __init__(self, lang: str):
        self.lang = lang
        self.units: list[Unit] = []
        self.seen: set[str] = set()

    def add(self, uid: str, kind: Kind, label: str, text: str,
            parent: str | None, title: str = "") -> None:
        if uid in self.seen:
            raise ValueError(f"duplicate unit id {uid!r} ({self.lang})")
        self.seen.add(uid)
        self.units.append(Unit(id=uid, lang=self.lang, kind=kind, label=label,
                               title=title, text=text, parent_id=parent))

    def content(self, el: HtmlElement, owner: str, child_prefix: str,
                point_kind: Kind, skip: set[str] = frozenset()) -> str:
        """Collect `el`'s own text; emit points (tables) as child units of `owner`.

        Returns the own text (paragraphs joined by a space).
        """
        own: list[str] = []
        section = None
        subpar = 0  # counts text subparagraphs, to disambiguate restarted point lists
        for child in el:
            if child.get("id") in skip or "eli-title" in _classes(child):
                continue
            if child.tag == "p":
                cls = _classes(child)
                if cls & {"oj-ti-art", "oj-sti-art", "oj-doc-ti"}:
                    continue
                t = _text(child)
                m = SECTION_HEAD.match(t) if "oj-ti-grseq-1" in cls else None
                if m:
                    section = m.group(1).lower()
                if t:
                    own.append(t)
                    subpar += 1
            elif child.tag == "table":
                prefix = f"{child_prefix}-{section}" if section else child_prefix
                own.extend(self.table(child, owner, prefix, point_kind, subpar))
            elif child.tag == "div":
                own.append(self.content(child, owner, child_prefix, point_kind, skip))
            else:  # inline content such as a bare <span> inside a table cell
                own.append(_text(child))
        return clean(" ".join(t for t in own if t))

    def table(self, table: HtmlElement, owner: str, prefix: str, kind: Kind,
              subpar: int = 0) -> list[str]:
        """Emit each labelled row as a point unit. Unlabelled rows are returned as text.

        A list that restarts in a later subparagraph ("Article 43(1), second subparagraph,
        point (a)") would collide with the first list; it gets `-sub<N>` in its ID.
        """
        loose: list[str] = []
        for tr in _rows(table):
            cells = tr.findall("td")
            while len(cells) > 2 and not _text(cells[0]):
                cells = cells[1:]  # some lists are indented with an empty first column
            label = _point_label(_text(cells[0])) if len(cells) == 2 else None
            if label is None:
                loose.append(_text(tr))
                continue
            uid = f"{prefix}-{label}"
            if uid in self.seen:
                uid = f"{prefix}-sub{subpar}-{label}"
            # Reserve the slot so the point precedes its sub-points in document order.
            idx = len(self.units)
            self.add(uid, kind, _text(cells[0]), "", owner)
            text = self.content(cells[1], uid, uid, kind)
            self.units[idx] = self.units[idx].model_copy(update={"text": text})
        return loose


def parse_act(xhtml: bytes, lang: str) -> list[Unit]:
    """Parse the act (or an excerpt of it) into units in document order."""
    doc = html.fromstring(xhtml, parser=html.HTMLParser(encoding="utf-8"))
    _strip_notes(doc)
    b = _Builder(lang)
    for div in doc.xpath('//div[starts-with(@id, "rct_") or starts-with(@id, "art_") '
                         'or starts-with(@id, "anx_")]'):
        did = div.get("id")
        if re.fullmatch(r"rct_\d+", did):
            n = did.split("_")[1]
            cells = div.xpath(".//td")
            b.add(f"recital-{n}", "recital", f"({n})", _text(cells[1]), None)
        elif re.fullmatch(r"art_\d+", did):
            _article(b, div, int(did.split("_")[1]))
        elif re.fullmatch(r"anx_[IVXL]+", did):
            _annex(b, div, did.split("_")[1].lower())
    return b.units


def _article(b: _Builder, div: HtmlElement, n: int) -> None:
    aid = f"art-{n}"
    label = _text(div.xpath('./p[contains(@class, "oj-ti-art")]')[0])
    titles = div.xpath('.//p[contains(@class, "oj-sti-art")]')
    title = _text(titles[0]) if titles else ""
    paras = [d for d in div if d.tag == "div" and PARA_ID.match(d.get("id") or "")]
    idx = len(b.units)
    b.add(aid, "article", label, "", None, title)
    if paras:
        for p in paras:
            pnum = int(PARA_ID.match(p.get("id")).group(2))
            pid = f"{aid}-{pnum}"
            pidx = len(b.units)
            b.add(pid, "paragraph", f"{pnum}.", "", aid)
            # EN numbers paragraphs "1. …", DE "(1) …"
            text = re.sub(rf"^\(?{pnum}[.)]\s*", "", b.content(p, pid, pid, "point"))
            b.units[pidx] = b.units[pidx].model_copy(update={"text": text})
        own = ""
    else:
        own = b.content(div, aid, f"{aid}-pt", "point")
    b.units[idx] = b.units[idx].model_copy(update={"text": own})


def _annex(b: _Builder, div: HtmlElement, roman: str) -> None:
    aid = f"annex-{roman}"
    heads = div.xpath('./p[contains(@class, "oj-doc-ti")]')
    label = _text(heads[0]) if heads else aid
    title = _text(heads[1]) if len(heads) > 1 else ""
    idx = len(b.units)
    b.add(aid, "annex", label, "", None, title)
    own = b.content(div, aid, aid, "annex_point")
    b.units[idx] = b.units[idx].model_copy(update={"text": own})
