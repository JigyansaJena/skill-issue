"""Typed request/response contracts (Pydantic v2)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HANDLE_RE = r"^[A-Za-z0-9_.\-]{3,24}$"


# ---------- import payload (skill-issue/v1) ----------

class ImportProfile(BaseModel):
    handle: str = Field(pattern=HANDLE_RE)
    rating: int | None = None
    max_rating: int | None = None
    rank: str | None = Field(default=None, max_length=32)


class ImportContest(BaseModel):
    id: int
    name: str = Field(max_length=256)
    start_ts: int | None = None
    duration_s: int | None = Field(default=None, ge=0, le=60 * 60 * 24 * 30)
    phase: str = Field(default="FINISHED", max_length=32)
    rated: bool = False
    rank: int | None = None
    old_rating: int | None = None
    new_rating: int | None = None
    problem_indices: list[str] = Field(default_factory=list, max_length=40)


class ImportProblem(BaseModel):
    key: str = Field(pattern=r"^[A-Za-z0-9_\-]{1,24}:[A-Za-z0-9]{1,8}$")
    contest_id: int | None = None
    index: str = Field(max_length=8)
    name: str = Field(max_length=256)
    rating: int | None = Field(default=None, ge=0, le=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    statement: str | None = Field(default=None, max_length=16_000)
    constraints: str | None = Field(default=None, max_length=4_000)
    comparison: Literal["exact", "whitespace", "unsupported"] = "unsupported"
    synthetic: bool = False


class ImportSubmission(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_\-]{1,40}$")
    problem_key: str
    contest_id: int | None = None
    created_ts: int = Field(ge=0)
    relative_s: int | None = None
    participant_type: str = Field(default="UNKNOWN", max_length=32)
    verdict: str | None = Field(default="UNKNOWN", max_length=48)
    language: str = Field(default="", max_length=64)
    passed_tests: int | None = None
    source: str | None = Field(default=None, max_length=64_000)


class ImportPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    format: Literal["skill-issue/v1"]
    synthetic: bool = False
    profile: ImportProfile
    baseline_end_ts: int | None = None
    contests: list[ImportContest] = Field(default_factory=list, max_length=60)
    problems: list[ImportProblem] = Field(default_factory=list, max_length=2000)
    submissions: list[ImportSubmission] = Field(default_factory=list, max_length=2000)


# ---------- requests ----------

class CodeforcesImportRequest(BaseModel):
    handle: str = Field(pattern=HANDLE_RE)
    max_submissions: int = Field(default=200, ge=1, le=1000)
    max_contests: int = Field(default=10, ge=0, le=50)


class SourceAttachRequest(BaseModel):
    source: str = Field(min_length=1, max_length=64_000)
    statement: str | None = Field(default=None, max_length=16_000)
    constraints: str | None = Field(default=None, max_length=4_000)
    comparison: Literal["exact", "whitespace", "unsupported"] | None = None
    i_have_rights: bool = Field(description="User confirms the code/context are theirs or licensed for this use")

    @field_validator("i_have_rights")
    @classmethod
    def must_confirm(cls, v: bool) -> bool:
        if not v:
            raise ValueError("confirm you have the right to use this code and problem text")
        return v


class DiagnoseRequest(BaseModel):
    use_llm: bool = False
    allow_third_party: bool = False  # explicit consent to send code/context to the configured LLM provider


# ---------- responses ----------

class ErrorBody(BaseModel):
    error: str
    detail: str | None = None


class ProfileOut(BaseModel):
    id: int
    handle: str
    origin: str
    mode_label: str
    fetched_at: str
    rating: int | None
    max_rating: int | None
    rank: str | None
    scope: dict[str, Any]


class EvidenceOut(BaseModel):
    id: int
    kind: str
    test_input: str | None
    expected: str | None
    actual: str | None
    checker: str
    status: str
    detail: str | None
    run_meta: dict[str, Any]
    provenance: str
    executed: bool


class DiagnosisOut(BaseModel):
    submission_id: int
    submission_external_id: str
    category: str
    subtype: str
    lines: dict[str, int] | None
    rationale: str
    status: str
    reproduction_status: str
    evidence_source: str
    context_coverage: str
    analyzer_version: str
    concepts: list[str]
    secondary: list[dict[str, Any]]
    suggested_fix: str | None
    llm_provider_status: str
    evidence: list[EvidenceOut]
    limitations: list[str]
