"""Persistence model. Every row is scoped to one Profile so demo and live data never mix."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(String(64))
    origin: Mapped[str] = mapped_column(String(16))  # live | import | demo
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rank: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scope: Mapped[dict] = mapped_column(JSON, default=dict)  # import coverage + limits
    __table_args__ = (UniqueConstraint("handle", "origin", name="uq_profile_handle_origin"),)

    contests = relationship("Contest", cascade="all, delete-orphan", back_populates="profile")
    problems = relationship("Problem", cascade="all, delete-orphan", back_populates="profile")
    submissions = relationship("Submission", cascade="all, delete-orphan", back_populates="profile")
    objectives = relationship("Objective", cascade="all, delete-orphan")


class Contest(Base):
    __tablename__ = "contests"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    external_id: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(256))
    start_ts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phase: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    rated: Mapped[bool] = mapped_column(Boolean, default=False)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    old_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    problem_set_known: Mapped[bool] = mapped_column(Boolean, default=False)
    problem_indices: Mapped[list] = mapped_column(JSON, default=list)
    profile = relationship("Profile", back_populates="contests")
    __table_args__ = (UniqueConstraint("profile_id", "external_id"),)


class Problem(Base):
    __tablename__ = "problems"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))  # "contestId:index"
    contest_external_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    index: Mapped[str] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(256))
    tags: Mapped[list] = mapped_column(JSON, default=list)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    statement: Mapped[str | None] = mapped_column(Text, nullable=True)
    constraints: Mapped[str | None] = mapped_column(Text, nullable=True)
    comparison: Mapped[str] = mapped_column(String(16), default="unsupported")  # exact|whitespace|unsupported
    url: Mapped[str | None] = mapped_column(String(256), nullable=True)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    profile = relationship("Profile", back_populates="problems")
    __table_args__ = (UniqueConstraint("profile_id", "key"),)


class Submission(Base):
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(64))
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    contest_id: Mapped[int | None] = mapped_column(ForeignKey("contests.id", ondelete="SET NULL"), nullable=True)
    created_ts: Mapped[int] = mapped_column(Integer)
    relative_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    participant_type: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    verdict: Mapped[str] = mapped_column(String(48), default="UNKNOWN")
    language: Mapped[str] = mapped_column(String(64), default="")
    passed_tests: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_origin: Mapped[str | None] = mapped_column(String(32), nullable=True)  # user_paste|json_import|demo
    profile = relationship("Profile", back_populates="submissions")
    problem = relationship("Problem")
    contest = relationship("Contest")
    diagnosis = relationship("Diagnosis", uselist=False, cascade="all, delete-orphan", back_populates="submission")
    __table_args__ = (UniqueConstraint("profile_id", "external_id"),)


class Diagnosis(Base):
    __tablename__ = "diagnoses"
    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id", ondelete="CASCADE"), unique=True)
    category: Mapped[str] = mapped_column(String(32))
    subtype: Mapped[str] = mapped_column(String(64))
    line_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    line_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rationale: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24))  # verified|suspected|insufficient_evidence|no_issue_found
    reproduction_status: Mapped[str] = mapped_column(String(24), default="unavailable")
    evidence_source: Mapped[str] = mapped_column(String(32), default="static")
    context_coverage: Mapped[str] = mapped_column(String(24), default="none")
    analyzer_version: Mapped[str] = mapped_column(String(32))
    concepts: Mapped[list] = mapped_column(JSON, default=list)
    secondary: Mapped[list] = mapped_column(JSON, default=list)
    suggested_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_provider_status: Mapped[str] = mapped_column(String(48), default="not_requested")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    submission = relationship("Submission", back_populates="diagnosis")
    evidence = relationship("Evidence", cascade="all, delete-orphan", back_populates="diagnosis")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    diagnosis_id: Mapped[int] = mapped_column(ForeignKey("diagnoses.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(24))  # counterexample|sanitizer|fix_check|regression
    test_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected: Mapped[str | None] = mapped_column(Text, nullable=True)
    actual: Mapped[str | None] = mapped_column(Text, nullable=True)
    checker: Mapped[str] = mapped_column(String(24), default="exact")
    status: Mapped[str] = mapped_column(String(24))  # reproduced|not_reproduced|unavailable|invalid_test|error|passed
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_meta: Mapped[dict] = mapped_column(JSON, default=dict)
    provenance: Mapped[str] = mapped_column(Text)
    executed: Mapped[bool] = mapped_column(Boolean, default=False)
    diagnosis = relationship("Diagnosis", back_populates="evidence")


class Objective(Base):
    __tablename__ = "objectives"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    priority: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(32))
    subtype: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ImportRun(Base):
    __tablename__ = "import_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[str] = mapped_column(String(24))
    handle: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    completeness: Mapped[dict] = mapped_column(JSON, default=dict)
    errors: Mapped[list] = mapped_column(JSON, default=list)


class ReceiptRecord(Base):
    """A validated runner receipt (executed evidence) stored for one profile's submission."""
    __tablename__ = "receipts"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    submission_external_id: Mapped[str] = mapped_column(String(64))
    source_sha256: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    origin: Mapped[str] = mapped_column(String(32))  # committed_fixture | local_runner_import
