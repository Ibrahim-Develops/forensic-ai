"""Database tables.

The first eight follow the ERD and data dictionary in SRS 5.4 and 5.8, with the same
column names. Columns and tables that the SRS does not list are marked "added" with
the requirement they serve.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Role(str, enum.Enum):
    investigator = "investigator"
    admin = "admin"


class CaseStatus(str, enum.Enum):
    open = "open"
    in_review = "in_review"
    closed = "closed"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"
    cancelled = "cancelled"


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


# --------------------------------------------------------------------------
# Tables from the SRS
# --------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[Role] = mapped_column(_enum(Role, "user_role"), default=Role.investigator)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # added: a new account starts with a temporary password (FR-AUTH-03)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    # added: raising this number cancels every token issued before (FR-ADM-01)
    token_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = _now()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        # The same reference may be reused once the old case has been deleted
        Index("uq_case_no_per_owner", "created_by", "case_no", unique=True,
              postgresql_where=text("deleted_at IS NULL")),
        Index("ix_cases_owner_created", "created_by", "created_at"),
    )

    case_id: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    case_no: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    case_date: Mapped[date] = mapped_column(Date)
    status: Mapped[CaseStatus] = mapped_column(_enum(CaseStatus, "case_status"), default=CaseStatus.open)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _now()
    # added: deleting hides a case but keeps its records, so nothing is ever lost
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User] = relationship()


class Description(Base):
    __tablename__ = "descriptions"

    description_id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20))  # "free_text" or "form"
    created_at: Mapped[datetime] = _now()


class AttributeSet(Base):
    """The facial attributes behind one or more sketches.

    A refinement changes an attribute, and older sketches must keep showing the values
    they were drawn with. Each refinement therefore writes a new set that points to the
    same description instead of editing the old one.
    """

    __tablename__ = "attribute_sets"

    attribute_id: Mapped[int] = mapped_column(primary_key=True)
    description_id: Mapped[int] = mapped_column(
        ForeignKey("descriptions.description_id"), index=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSONB)
    missing_fields: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # added: ambiguous words and the text behind each value (FR-DESC-03)
    unclear: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    unused: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    evidence: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    # added: "extracted", then "approved" by the user, or "refined" (FR-NLP-03)
    origin: Mapped[str] = mapped_column(String(20), default="extracted")
    created_at: Mapped[datetime] = _now()

    description: Mapped[Description] = relationship()


class SketchVersion(Base):
    __tablename__ = "sketch_versions"
    __table_args__ = (
        UniqueConstraint("case_id", "version_no"),
        # The database itself guarantees a single final sketch per case (FR-VER-02)
        Index("uq_one_final_per_case", "case_id", unique=True, postgresql_where=text("is_final")),
    )

    sketch_id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), index=True)
    attribute_id: Mapped[int] = mapped_column(ForeignKey("attribute_sets.attribute_id"))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("sketch_versions.sketch_id"))
    prompt: Mapped[str] = mapped_column(Text)
    negative_prompt: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(BigInteger)
    steps: Mapped[int] = mapped_column(Integer)
    guidance: Mapped[float] = mapped_column(Float)
    image_path: Mapped[str] = mapped_column(String(255))
    is_final: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now()
    # added: version number within the case, shown to the user
    version_no: Mapped[int] = mapped_column(Integer)
    # added: the rest of what is needed to reproduce the image (FR-GEN-02)
    method: Mapped[str] = mapped_column(String(20))  # "generate", "seed_reuse" or "inpaint"
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # added: optional notes when marked final (FR-VER-02)
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    finalised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    attribute_set: Mapped[AttributeSet] = relationship()


class Refinement(Base):
    __tablename__ = "refinements"

    refinement_id: Mapped[int] = mapped_column(primary_key=True)
    sketch_id: Mapped[int] = mapped_column(ForeignKey("sketch_versions.sketch_id"), index=True)
    new_sketch_id: Mapped[int] = mapped_column(ForeignKey("sketch_versions.sketch_id"), unique=True)
    feature: Mapped[str] = mapped_column(String(40))
    instruction: Mapped[str] = mapped_column(Text)
    mask_path: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = _now()


class Report(Base):
    __tablename__ = "reports"

    report_id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), index=True)
    sketch_id: Mapped[int] = mapped_column(ForeignKey("sketch_versions.sketch_id"))
    pdf_path: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = _now()
    # added: the report names the user who prepared it (FR-REP-01)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.user_id"))


class AuditLog(Base):
    """Append-only. The application has no code path that edits or removes an entry."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_time", "time"),)

    log_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    action: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(255))
    time: Mapped[datetime] = _now()
    # added: one readable line about what happened
    details: Mapped[str] = mapped_column(Text, default="")

    user: Mapped[User | None] = relationship()


# --------------------------------------------------------------------------
# Added tables
# --------------------------------------------------------------------------
class GenerationJob(Base):
    """added: the queue between the web backend and the GPU worker (FR-GEN-04)."""

    __tablename__ = "generation_jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)

    job_id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    kind: Mapped[str] = mapped_column(String(20))  # "generate", "seed_reuse" or "inpaint"
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus, "job_status"), default=JobStatus.queued)
    request: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[list[int]] = mapped_column(JSONB, default=list)  # new sketch ids
    progress: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(String(255), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _now()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # NFR-PERF-03: time spent drawing, without model loading or waiting in the queue
    seconds: Mapped[float | None] = mapped_column(Float)


class ModelSettings(Base):
    """added: one row holding the generation settings (FR-ADM-03)."""

    __tablename__ = "model_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    image_model: Mapped[str] = mapped_column(String(120))
    image_size: Mapped[int] = mapped_column(Integer, default=512)
    num_variants: Mapped[int] = mapped_column(Integer, default=4)
    steps: Mapped[int] = mapped_column(Integer, default=30)
    guidance: Mapped[float] = mapped_column(Float, default=7.5)
    front_face_guide: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class WorkerStatus(Base):
    """added: lets the interface say whether a GPU worker is running."""

    __tablename__ = "worker_status"

    worker_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    device: Mapped[str] = mapped_column(String(120), default="")
    state: Mapped[str] = mapped_column(String(120), default="")
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
