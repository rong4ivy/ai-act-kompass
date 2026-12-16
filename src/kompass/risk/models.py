"""Data models for the risk check."""

from typing import Literal

from pydantic import BaseModel

Role = Literal["provider", "deployer", "both", "unknown"]


class Facts(BaseModel):
    """Structured facts about the described system. None means "unknown"."""

    summary: str = ""
    purpose: str = ""
    role: Role = "unknown"
    used_in_eu: bool | None = None
    military_only: bool | None = None
    research_only: bool | None = None
    personal_non_professional: bool | None = None
    interacts_with_people: bool | None = None
    generates_synthetic_content: bool | None = None
    deep_fake: bool | None = None
    emotion_recognition: bool | None = None
    biometric_identification: bool | None = None
    biometric_categorisation: bool | None = None
    safety_component_or_annex_i_product: bool | None = None
    decisions_about_people: bool | None = None
    profiling: bool | None = None
    is_gpai_model: bool | None = None
    gpai_systemic_risk: bool | None = None
    missing: list[str] = []


class CheckResult(BaseModel):
    check: str
    verdict: str
    reasoning: str = ""
    citations: list[str] = []
    assumptions: list[str] = []
    applicable: list[str] = []  # transparency only: applicable Art. 50 paragraphs
    skipped: bool = False


class Report(BaseModel):
    lang: str
    category: str
    facts: Facts
    checks: list[CheckResult]
    obligations: list[dict]
    dates: list[dict]
    dates_note: str
    gpai_note: dict | None = None
    incomplete: list[str] = []  # checks without a decision that the category must not hide
    assumptions: list[str]
    disclaimer: str
    error: str | None = None
