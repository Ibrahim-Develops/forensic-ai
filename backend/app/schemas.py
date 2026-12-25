"""Shapes of the JSON that the API accepts and returns."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from .models import CaseStatus, JobStatus, Role

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
CaseNo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


class FromRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# -- accounts ---------------------------------------------------------------
class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=200)


class UserOut(FromRow):
    user_id: int
    name: str
    email: str
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class UserIn(BaseModel):
    name: Name
    email: EmailStr


class NewPasswordOut(BaseModel):
    user: UserOut
    temporary_password: str


# -- cases ------------------------------------------------------------------
class CaseIn(BaseModel):
    case_no: CaseNo
    title: Title
    case_date: date
    notes: LongText = ""


class CasePatch(BaseModel):
    case_no: CaseNo | None = None
    title: Title | None = None
    case_date: date | None = None
    notes: LongText | None = None
    status: CaseStatus | None = None


class CaseOut(BaseModel):
    case_id: int
    case_no: str
    title: str
    case_date: date
    status: CaseStatus
    notes: str
    created_at: datetime
    owner_id: int
    owner_name: str
    descriptions: int
    sketches: int
    final_sketch_id: int | None
    cover_sketch_id: int | None
    can_edit: bool


class CaseListOut(BaseModel):
    items: list[CaseOut]
    total: int


# -- descriptions and attributes ---------------------------------------------
class CheckIn(BaseModel):
    text: LongText


class DescriptionIn(BaseModel):
    source: Literal["free_text", "form"]
    text: LongText = ""
    attributes: dict[str, Any] | None = None


class DescriptionOut(FromRow):
    description_id: int
    case_id: int
    text: str
    source: str
    created_at: datetime


class AttributesIn(BaseModel):
    attributes: dict[str, Any]


class AttributeSetOut(FromRow):
    attribute_id: int
    description_id: int
    attributes: dict[str, Any]
    missing_fields: list[str]
    unclear: list[Any]
    unused: list[Any]
    evidence: list[Any]
    origin: str
    created_at: datetime
    description: DescriptionOut
    prompt: str = ""
    negative_prompt: str = ""


# -- sketches and jobs --------------------------------------------------------
class GenerateIn(BaseModel):
    attribute_id: int


class RefineIn(BaseModel):
    feature: str = Field(max_length=40)
    instruction: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class RegionIn(RefineIn):
    # PNG data URL from the brush; white marks the area to redraw
    mask: str = Field(max_length=4_000_000)


class FinalIn(BaseModel):
    notes: LongText = ""


class RefinementOut(BaseModel):
    from_sketch_id: int
    from_version: int
    feature: str
    feature_label: str
    instruction: str
    change: str


class SketchOut(BaseModel):
    sketch_id: int
    case_id: int
    version_no: int
    parent_id: int | None
    attribute_id: int
    attributes: dict[str, Any]
    prompt: str
    negative_prompt: str
    seed: int
    steps: int
    guidance: float
    method: str
    settings: dict[str, Any]
    is_final: bool
    reviewer_notes: str
    created_at: datetime
    refinement: RefinementOut | None


class JobOut(BaseModel):
    job_id: int
    case_id: int
    kind: str
    status: JobStatus
    progress: int
    message: str
    error: str
    jobs_ahead: int
    wait_seconds: int
    total: int
    sketch_ids: list[int]
    parent_sketch_id: int | None
    attribute_id: int
    created_at: datetime
    seconds: float | None


class ReportIn(BaseModel):
    include: list[int] = Field(default_factory=list, max_length=30)


class ReportOut(BaseModel):
    report_id: int
    case_id: int
    sketch_id: int
    version_no: int
    created_at: datetime
    prepared_by: str


# -- administration -----------------------------------------------------------
class AuditOut(BaseModel):
    log_id: int
    time: datetime
    user_name: str
    user_email: str
    action: str
    action_label: str
    target: str
    details: str


class AuditListOut(BaseModel):
    items: list[AuditOut]
    total: int


class ModelSettingsIn(BaseModel):
    image_model: str
    image_size: Literal[512, 768]
    num_variants: int = Field(ge=1, le=8)
    steps: int = Field(ge=10, le=60)
    guidance: float = Field(ge=1, le=15)
    front_face_guide: bool
