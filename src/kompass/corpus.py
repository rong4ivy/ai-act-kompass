"""The bilingual corpus: units keyed by (id, lang), cross-reference edges, persistence."""

import json
from pathlib import Path

from kompass.models import Unit
from kompass.parse import parse_act, parse_consolidated
from kompass.refs import extract_refs

LANGS = ("en", "de")
RECITAL_LABEL = {"en": "Recital", "de": "Erwägungsgrund"}


class Corpus:
    def __init__(self, units: dict[tuple[str, str], Unit], ids: list[str]):
        self.units = units
        self.ids = ids
        self._id_set = set(ids)
        # DE/EN disagreements in the official amendment markers, found by `build` (EN decides
        # the badge; the disagreement is kept here and written next to the corpus).
        self.amended_conflicts: list[dict] = []
        self._children: dict[str, list[str]] = {}
        for uid in ids:
            parent = units[(uid, "en")].parent_id
            if parent:
                self._children.setdefault(parent, []).append(uid)

    # --- construction -------------------------------------------------------------------
    @classmethod
    def from_units(cls, by_lang: dict[str, list[Unit]], with_refs: bool = True) -> "Corpus":
        ids = [u.id for u in by_lang["en"]]
        for lang, units in by_lang.items():
            if [u.id for u in units] != ids:
                raise ValueError(f"unit IDs of {lang!r} do not match 'en'")
        corpus = cls({(u.id, u.lang): u for us in by_lang.values() for u in us}, ids)
        if with_refs:
            corpus._link()
        return corpus

    @classmethod
    def build(cls, raw_dir: Path) -> "Corpus":
        """Recitals from the Official Journal text; articles and annexes from the official
        consolidated version when present (it carries no recitals). Without it, the OJ text."""
        oj = {lang: parse_act((raw_dir / f"aiact_{lang}.xhtml").read_bytes(), lang)
              for lang in LANGS}
        if not all((raw_dir / f"aiact_{lang}_cons.xhtml").exists() for lang in LANGS):
            return cls.from_units(oj)
        cons = {lang: parse_consolidated((raw_dir / f"aiact_{lang}_cons.xhtml").read_bytes(), lang)
                for lang in LANGS}
        # The amendment badge must not differ between languages: EN markup is authoritative.
        amended = {u.id: u.amended for u in cons["en"]}
        conflicts = [{"id": u.id, "en": amended[u.id], "de": u.amended}
                     for u in cons["de"] if u.amended != amended[u.id]]
        by_lang = {}
        for lang in LANGS:
            recitals = [u for u in oj[lang] if u.kind == "recital"]
            body = [u.model_copy(update={"amended": amended[u.id]}) for u in cons[lang]]
            by_lang[lang] = recitals + body
        corpus = cls.from_units(by_lang)
        corpus.amended_conflicts = conflicts
        return corpus

    def _link(self) -> None:
        for (uid, lang), unit in list(self.units.items()):
            article = uid.split("-")[1] if uid.startswith("art-") else None  # "5", "4a"
            refs: list[str] = []
            for cand in extract_refs(unit.text, lang, article):
                rid = self.resolve(cand)
                if rid and rid != uid and rid not in refs:
                    refs.append(rid)
            self.units[(uid, lang)] = unit.model_copy(update={"refs": refs})

    # --- lookup ---------------------------------------------------------------------------
    def get(self, uid: str, lang: str) -> Unit:
        return self.units[(uid, lang)]

    def exists(self, uid: str) -> bool:
        return uid in self._id_set

    def children(self, uid: str, lang: str) -> list[Unit]:
        return [self.get(c, lang) for c in self._children.get(uid, [])]

    def resolve(self, candidate: str) -> str | None:
        """Trim trailing segments until an existing ID is found (art-6-1-z -> art-6-1)."""
        parts = candidate.split("-")
        while len(parts) >= 2:
            uid = "-".join(parts)
            if uid in self._id_set:
                return uid
            parts.pop()
        return None

    def indexable_ids(self) -> list[str]:
        """Units that go into the search indexes: every unit with own text. Headings-only
        containers (an article made of paragraphs) have none; intros such as Art. 113's
        "It shall apply from 2 August 2026" do, and must be searchable."""
        return [uid for uid in self.ids if self.units[(uid, "en")].text]

    def top(self, uid: str) -> Unit:
        unit = self.get(uid, "en")
        while unit.parent_id:
            unit = self.get(unit.parent_id, "en")
        return unit

    def breadcrumb(self, uid: str, lang: str) -> str:
        top = self.get(self.top(uid).id, lang)
        if top.kind == "recital":
            return f"{RECITAL_LABEL[lang]} {top.id.split('-')[1]}"
        return f"{top.label} {top.title}".strip()

    def index_text(self, uid: str, lang: str) -> str:
        """Breadcrumb + the own text of intermediate ancestors + the unit's own text."""
        unit = self.get(uid, lang)
        chain: list[str] = []
        parent = unit.parent_id
        while parent and self.get(parent, lang).parent_id:
            chain.insert(0, self.get(parent, lang).text)
            parent = self.get(parent, lang).parent_id
        parts = [self.breadcrumb(uid, lang), *chain, unit.text]
        return " ".join(p for p in parts if p)

    # --- legal lists -------------------------------------------------------------------------
    MAX_LIST_POINTS = 12
    POINT_KINDS = ("point", "annex_point")

    def _points(self, uid: str) -> list[str]:
        """All point descendants of `uid`, in document order."""
        out: list[str] = []
        for child in self.children(uid, "en"):
            if child.kind in self.POINT_KINDS:
                out.append(child.id)
                out.extend(self._points(child.id))
        return out

    def _is_list(self, uid: str) -> bool:
        """An introduction ending in ':' with point children, small enough to send whole.
        Art. 3 (81 definitions) is never one list."""
        unit = self.get(uid, "en")
        if uid == "art-3" or not unit.text.rstrip().endswith(":"):
            return False
        points = self._points(uid)
        return 0 < len(points) <= self.MAX_LIST_POINTS

    def list_of(self, uid: str) -> str | None:
        """The legal list `uid` belongs to: the outermost list introduction among `uid` and its
        ancestors that is within the size limit (None if there is none)."""
        found, cur = None, uid
        while cur:
            if self._is_list(cur):
                found = cur
            cur = self.get(cur, "en").parent_id
        return found

    def list_members(self, intro: str) -> list[str]:
        """The introduction and all its points; each keeps its own ID."""
        return [intro, *self._points(intro)]

    # --- prompt text ---------------------------------------------------------------------------
    def prompt_text(self, uid: str, lang: str, included: set[str]) -> str:
        """Text for the model: a unit whose ancestor is also in the context carries only its
        label and own text (the ancestor brings the context once); otherwise `index_text`."""
        unit = self.get(uid, lang)
        parent = unit.parent_id
        while parent:
            if parent in included:
                return f"{unit.label} {unit.text}".strip()
            parent = self.get(parent, lang).parent_id
        return self.index_text(uid, lang)

    def prompt_order(self, ids: list[str]) -> list[str]:
        """`ids` with every included ancestor moved before its descendants."""
        included, out = set(ids), []

        def emit(uid: str) -> None:
            if uid in out:
                return
            parent = self.get(uid, "en").parent_id
            while parent and parent not in included:
                parent = self.get(parent, "en").parent_id
            if parent:
                emit(parent)
            out.append(uid)

        for uid in ids:
            emit(uid)
        return out

    def full_text(self, uid: str, lang: str) -> str:
        """The unit's own text followed by every descendant, each prefixed by its label."""
        lines = [self.get(uid, lang).text] if self.get(uid, lang).text else []

        def walk(parent: str) -> None:
            for child in self.children(parent, lang):
                lines.append(f"{child.label} {child.text}".strip())
                walk(child.id)

        walk(uid)
        return "\n".join(lines)

    # --- persistence ------------------------------------------------------------------------
    def save(self, out_dir: Path) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        for lang in LANGS:
            with (out_dir / f"units.{lang}.jsonl").open("w", encoding="utf-8") as f:
                for uid in self.ids:
                    f.write(self.get(uid, lang).model_dump_json() + "\n")

    @classmethod
    def load(cls, in_dir: Path) -> "Corpus":
        by_lang = {}
        for lang in LANGS:
            with (in_dir / f"units.{lang}.jsonl").open(encoding="utf-8") as f:
                by_lang[lang] = [Unit(**json.loads(line)) for line in f]
        return cls.from_units(by_lang, with_refs=False)
