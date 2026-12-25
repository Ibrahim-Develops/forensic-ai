"""M2 and M3: witness descriptions and the attributes read from them."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import exists, select

from ..access import open_attribute_set, open_case
from ..models import AttributeSet, Description, SketchVersion
from ..nlp.extractor import extract
from ..nlp.instructions import refine_features_as_dict
from ..nlp.schema import (
    FEATURES, AttributeError_, clean_attributes, describe_value, is_empty, missing_fields,
    schema_as_dict,
)
from ..schemas import AttributeSetOut, AttributesIn, CheckIn, DescriptionIn
from ..security import CurrentUser, Db, Investigator
from ..services import word_filter
from ..services.audit import record
from ..services.face_outline import outline_as_dict
from ..services.prompts import build_prompt

router = APIRouter(prefix="/api", tags=["M2 Description, M3 Attributes"])


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _out(attribute_set: AttributeSet) -> AttributeSetOut:
    out = AttributeSetOut.model_validate(attribute_set)
    built = build_prompt(attribute_set.attributes)
    out.prompt, out.negative_prompt = built.prompt, built.negative
    return out


def _clean(raw: dict) -> dict:
    try:
        return clean_attributes(raw)
    except AttributeError_ as error:
        raise _unprocessable(str(error)) from None


@router.get("/attribute-schema")
def attribute_schema(user: CurrentUser):
    """Features and allowed values, used to draw the guided form and the review screen."""
    return {**schema_as_dict(), "refine_features": refine_features_as_dict()}


@router.post("/descriptions/check")
def check_description(body: CheckIn, user: Investigator):
    """Extract without saving, so gaps can be shown while the text is being typed (FR-DESC-03)."""
    if word_filter.is_abusive(body.text):
        raise _unprocessable(word_filter.MESSAGE)
    found = extract(body.text)
    return {**found.as_dict(), "outline": outline_as_dict(found.attributes)}


@router.post("/outline")
def face_outline(body: AttributesIn, user: CurrentUser):
    """The line drawing and the missing fields for these attributes, without saving anything."""
    attributes = _clean(body.attributes)
    return {"attributes": attributes, "missing": missing_fields(attributes),
            "outline": outline_as_dict(attributes)}


@router.post("/cases/{case_id}/descriptions", response_model=AttributeSetOut,
             status_code=status.HTTP_201_CREATED)
def add_description(case_id: int, body: DescriptionIn, user: Investigator, db: Db):
    """Save a description, typed (FR-DESC-01) or from the guided form (FR-DESC-02)."""
    case = open_case(db, user, case_id)
    if body.source == "free_text":
        if len(body.text) < 3:
            raise _unprocessable("Write what the witness said about the face.")
        if word_filter.is_abusive(body.text):
            record(db, user, "description_rejected", f"case {case.case_no}", "Abusive language")
            db.commit()
            raise _unprocessable(word_filter.MESSAGE)
        found = extract(body.text)
        text, attributes = body.text, found.attributes
        extra = {"unclear": found.unclear, "unused": found.unused, "evidence": found.evidence}
        missing = found.missing
    else:
        attributes = _clean(body.attributes or {})
        chosen = [f"{f.label}: {describe_value(f.key, attributes[f.key])}"
                  for f in FEATURES if not is_empty(attributes[f.key])]
        if not chosen:
            raise _unprocessable("Choose at least one feature.")
        if attributes["age"]:
            chosen.append(f"Approximate age: {attributes['age']}")
        text = "; ".join(chosen)
        extra = {"unclear": [], "unused": [], "evidence": []}
        missing = missing_fields(attributes)

    description = Description(case_id=case_id, text=text, source=body.source)
    db.add(description)
    db.flush()
    attribute_set = AttributeSet(description_id=description.description_id, attributes=attributes,
                                 missing_fields=missing, origin="extracted", **extra)
    db.add(attribute_set)
    record(db, user, "description_created", f"case {case.case_no}",
           "Typed description" if body.source == "free_text" else "Guided form")
    db.commit()
    db.refresh(attribute_set)
    return _out(attribute_set)


@router.get("/attribute-sets/{attribute_id}", response_model=AttributeSetOut)
def get_attribute_set(attribute_id: int, user: CurrentUser, db: Db):
    return _out(open_attribute_set(db, user, attribute_id)[0])


@router.put("/attribute-sets/{attribute_id}", response_model=AttributeSetOut)
def approve_attributes(attribute_id: int, body: AttributesIn, user: Investigator, db: Db):
    """Save the attributes as corrected by the user (FR-NLP-03)."""
    attribute_set, case = open_attribute_set(db, user, attribute_id)
    attributes = _clean(body.attributes)
    used = db.scalar(select(exists().where(SketchVersion.attribute_id == attribute_id)))
    if used:
        if attributes == attribute_set.attributes:
            return _out(attribute_set)
        # Sketches already drawn from this set must keep the values they were drawn with
        attribute_set = AttributeSet(
            description_id=attribute_set.description_id, unclear=attribute_set.unclear,
            unused=attribute_set.unused, evidence=attribute_set.evidence, attributes={},
            missing_fields=[])
        db.add(attribute_set)
    attribute_set.attributes = attributes
    attribute_set.missing_fields = missing_fields(attributes)
    attribute_set.origin = "approved"
    record(db, user, "attributes_approved", f"case {case.case_no}")
    db.commit()
    db.refresh(attribute_set)
    return _out(attribute_set)
