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
POINT_LABEL = re.compile(r"^\(?([0-9]+[a-z]|[0-9]+(?:\.[0-9]+)*|[a-z]{1,2}|[ivxlc]+)[.)]?$",
                         re.IGNORECASE)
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


# --- consolidated text ----------------------------------------------------------------------------
# Structure of the official consolidated XHTML (CELEX 02024R1689-YYYYMMDD):
# - articles:   div#art_N[a] > p.title-article-norm, div.eli-title > p.stitle-article-norm, then
#               paragraphs div.norm > [span.no-parag "1." / "(1)", div.norm.inline-element] or text
# - points:     div.grid-container > [div.grid-list-column-1 > span "(a)", div.grid-list-column-2]
# - annexes:    div#anx_ROMAN > p.title-annex-1 (label), p.title-annex-2 (title), content
# - amendments: p.modref > a[title="32026R1744: INSERTED|REPLACED|DELETED"] ("▼M1") opens an amended
#               passage; a[title="32024R1689"] ("▼B") returns to the original text.

CONS_VERSION = "cons-2026-07-27"
PARA_LABEL = re.compile(r"^\(?(\d+[a-z]?)[.)]?$")
AMENDED = {"INSERTED": "inserted", "REPLACED": "replaced"}
INLINE_POINT = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(.*)$", re.S)  # "3.1. The application …"


class _ConsBuilder(_Builder):
    def __init__(self, lang: str):
        super().__init__(lang)
        self.amended: str | None = None
        self.pending: str | None = None

    def add(self, uid, kind, label, text, parent, title=""):
        super().add(uid, kind, label, text, parent, title)
        self.units[-1] = self.units[-1].model_copy(
            update={"version": CONS_VERSION, "amended": self.amended})

    def marker(self, p: HtmlElement, owner: str | None = None) -> None:
        """Update the amendment state; a marker inside a unit's text also flags that unit."""
        a = p.find(".//a")
        title = (a.get("title") if a is not None else "") or ""
        kind = title.split(":")[-1].strip() if ":" in title else ""
        self.amended = AMENDED.get(kind)
        # Flag `owner` only if its own text follows (see `own_text`), not if a sub-unit does.
        self.pending = owner if kind in ("INSERTED", "REPLACED", "DELETED") else None

    def own_text(self, owner: str) -> None:
        if self.pending != owner:
            return
        for i in range(len(self.units) - 1, -1, -1):
            if self.units[i].id == owner:
                if self.units[i].amended is None:
                    self.units[i] = self.units[i].model_copy(update={"amended": "replaced"})
                return

    def content(self, el, owner, child_prefix, point_kind, skip=frozenset()):
        own: list[str] = [clean(el.text)] if el.text and el.text.strip() else []
        section = None
        subpar = 0
        cur: tuple[int, list[str]] | None = None  # (unit index, texts) of an inline-numbered point
        for child in el:
            cls = _classes(child)
            if child.tag == "p" and "title-gr-seq-level-1" in cls:
                m = SECTION_HEAD.match(_text(child))
                section = m.group(1).lower() if m else section
                cur = self._close(cur)
            inline = INLINE_POINT.match(_text(child)) if child.tag == "div" and not cls else None
            if inline:
                cur = self._close(cur)
                prefix = f"{child_prefix}-{section}" if section else child_prefix
                uid = f"{prefix}-{inline.group(1)}"
                if uid in self.seen:
                    uid = f"{prefix}-sub{subpar}-{inline.group(1)}"
                self.add(uid, point_kind, f"{inline.group(1)}.", "", owner)
                cur = (len(self.units) - 1, [inline.group(2)])
            elif cur is not None and "modref" not in cls:
                uid = self.units[cur[0]].id
                self._child(child, cur[1], uid, uid, point_kind, skip, None, 0)
            else:
                self._child(child, own, owner, child_prefix, point_kind, skip, section, subpar)
            if child.tag == "p" and _text(child) and "modref" not in cls:
                subpar += 1
            if child.tail and child.tail.strip():
                (cur[1] if cur else own).append(clean(child.tail))
        self._close(cur)
        return clean(" ".join(t for t in own if t))

    def _close(self, cur):
        if cur is not None:
            idx, texts = cur
            self.units[idx] = self.units[idx].model_copy(
                update={"text": clean(" ".join(t for t in texts if t))})
        return None

    def _child(self, child, own, owner, child_prefix, point_kind, skip, section, subpar):
        cls = _classes(child)
        if child.tag == "p" and "modref" in cls:
            self.marker(child, owner)
        elif cls & {"eli-title", "title-article-norm", "stitle-article-norm", "title-annex-1",
                    "title-annex-2", "footnote", "separator-annex"} or child.tag in ("hr", "br"):
            return
        elif "grid-container" in cls:
            prefix = f"{child_prefix}-{section}" if section else child_prefix
            own.extend(self.grid(child, owner, prefix, point_kind, subpar))
        elif child.tag == "p":
            own.append(_text(child))
            self.own_text(owner)
        elif child.tag in ("div", "table", "tbody", "tr", "td"):
            own.append(self.content(child, owner, child_prefix, point_kind, skip))
        else:
            own.append(_text(child))
            self.own_text(owner)

    def grid(self, grid, owner, prefix, kind, subpar):
        cols = [c for c in grid if c.tag == "div"]
        label = _point_label(_text(cols[0])) if len(cols) == 2 else None
        if label is None:
            return [_text(grid)]
        uid = f"{prefix}-{label}"
        if uid in self.seen:
            uid = f"{prefix}-sub{subpar}-{label}"
        idx = len(self.units)
        self.add(uid, kind, _text(cols[0]), "", owner)
        text = self.content(cols[1], uid, uid, kind)
        self.units[idx] = self.units[idx].model_copy(update={"text": text})
        return []


def parse_consolidated(xhtml: bytes, lang: str) -> list[Unit]:
    """Parse the official consolidated text (articles and annexes; it has no recitals)."""
    doc = html.fromstring(xhtml, parser=html.HTMLParser(encoding="utf-8"))
    for fn in doc.xpath('//*[contains(@class, "footnote")]'):
        fn.drop_tree()
    for ref in doc.xpath('//a[starts-with(@href, "#E")]'):  # footnote reference "(*1)"
        prev = ref.getprevious()
        if prev is not None and (prev.tail or "").rstrip().endswith("("):
            prev.tail = prev.tail.rstrip()[:-1].rstrip()
        elif prev is None and (ref.getparent().text or "").rstrip().endswith("("):
            ref.getparent().text = ref.getparent().text.rstrip()[:-1].rstrip()
        if (ref.tail or "").lstrip().startswith(")"):
            ref.tail = ref.tail.lstrip()[1:]
        ref.drop_tree()
    b = _ConsBuilder(lang)
    for div in doc.xpath('//div[starts-with(@id, "art_") or starts-with(@id, "anx_")]'):
        did = div.get("id")
        if re.fullmatch(r"art_\d+[a-z]?", did):
            _cons_article(b, div, did.split("_")[1])
        elif re.fullmatch(r"anx_[IVXL]+", did):
            roman = did.split("_")[1].lower()
            heads = div.xpath('./p[contains(@class, "title-annex")]')
            aid = f"annex-{roman}"
            idx = len(b.units)
            b.add(aid, "annex", _text(heads[0]) if heads else aid, "", None,
                  _text(heads[1]) if len(heads) > 1 else "")
            own = b.content(div, aid, aid, "annex_point")
            b.units[idx] = b.units[idx].model_copy(update={"text": own})
    return b.units


def _cons_article(b: _ConsBuilder, div: HtmlElement, n: str) -> None:
    aid = f"art-{n}"
    heads = div.xpath('./p[contains(@class, "title-article-norm")]')
    titles = div.xpath('.//p[contains(@class, "stitle-article-norm")]')
    idx = len(b.units)
    b.add(aid, "article", _text(heads[0]), "", None, _text(titles[0]) if titles else "")
    # Group children: text before the first numbered paragraph belongs to the article; anything
    # after a paragraph (further subparagraphs, point lists) belongs to that paragraph.
    groups: list[tuple[str | None, list[HtmlElement], list[HtmlElement]]] = [(None, [], [])]
    markers: list[HtmlElement] = []  # markers waiting to see what follows them
    for child in list(div):
        if child.tag == "p" and "modref" in _classes(child):
            markers.append(child)
            continue
        para = child.find('./span[@class="no-parag"]') if child.tag == "div" else None
        m = PARA_LABEL.match(_text(para)) if para is not None else None
        if m is None:  # not a paragraph, or a quoted paragraph of another act ("‘5.")
            groups[-1][1].extend(markers + [child])
            markers = []
            continue
        para.drop_tree()
        groups.append((m.group(1), [child], markers))
        markers = []
    groups[-1][1].extend(markers)  # trailing markers (e.g. a closing ▼B) still update the state
    own = ""
    for pnum, elements, lead in groups:
        for mk in lead:  # applied before the paragraph is added, so it gets the new state
            b.marker(mk)
        holder = html.Element("div")
        holder.extend(elements)
        if pnum is None:
            own = b.content(holder, aid, f"{aid}-pt", "point")
            continue
        pid = f"{aid}-{pnum}"
        pidx = len(b.units)
        b.add(pid, "paragraph", f"{pnum}.", "", aid)
        text = b.content(holder, pid, pid, "point")
        b.units[pidx] = b.units[pidx].model_copy(update={"text": text})
    b.units[idx] = b.units[idx].model_copy(update={"text": own})
