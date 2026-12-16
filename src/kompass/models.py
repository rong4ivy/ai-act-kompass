"""Data models shared across the pipeline."""

from typing import Literal

from pydantic import BaseModel

Kind = Literal["recital", "article", "paragraph", "point", "annex", "annex_point"]


class Unit(BaseModel):
    """One addressable piece of the act, in one language.

    `text` is the unit's own text only; children are separate units linked by `parent_id`.
    """

    id: str
    lang: str
    kind: Kind
    label: str
    title: str = ""
    text: str
    parent_id: str | None = None
    refs: list[str] = []
    version: str = "oj-2024"
    amended: Literal["inserted", "replaced"] | None = None  # by Regulation (EU) 2026/1744


class Hit(BaseModel):
    """A retrieved unit. `via` is "explicit", "ref", "sibling" or "rule" for units added by
    expansion."""

    id: str
    score: float
    via: Literal["search", "definition", "list", "explicit", "ref", "sibling", "rule"] = "search"


class Claim(BaseModel):
    """One statement of an answer, with the units it cites and a verbatim supporting quote."""

    text: str
    citations: list[str]
    quote: str


class Answer(BaseModel):
    question_lang: str
    text: str  # claims joined, each followed by its [unit-id] markers
    citations: list[str]
    abstained: bool
    retrieved: list[str]
    error: str | None = None
    claims: list[Claim] = []
    partial: bool = False  # some claims were dropped because their quote was not in a source
    dropped_claims: int = 0
