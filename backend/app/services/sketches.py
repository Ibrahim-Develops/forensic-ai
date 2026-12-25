"""Starting generations and refinements (M4, M5)."""

import base64
import binascii
import io
import secrets
from typing import Any

from fastapi import HTTPException, status
from PIL import Image
from sqlalchemy.orm import Session

from ..models import AttributeSet, Case, GenerationJob, ModelSettings, SketchVersion, User
from ..nlp.instructions import REFINE_BY_KEY, InstructionError, apply_instruction
from ..nlp.schema import missing_fields
from . import queue, storage
from .prompts import build_prompt

MAX_SEED = 2**31 - 1  # fits the INT column of the data dictionary


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def new_seed() -> int:
    return secrets.randbelow(MAX_SEED) + 1


def current_settings(db: Session) -> ModelSettings:
    return db.get(ModelSettings, 1)


def start_generation(db: Session, user: User, case: Case, attribute_set: AttributeSet) -> GenerationJob:
    """FR-GEN-02: several variants of one description, each with its own stored seed."""
    s = current_settings(db)
    built = build_prompt(attribute_set.attributes)
    request = {
        "attribute_id": attribute_set.attribute_id,
        "prompt": built.prompt, "negative_prompt": built.negative,
        "seeds": [new_seed() for _ in range(s.num_variants)],
        "model": s.image_model, "size": s.image_size, "steps": s.steps, "guidance": s.guidance,
        "front_face_guide": s.front_face_guide,
    }
    return queue.enqueue(db, case.case_id, user.user_id, "generate", request)


def _changed_set(db: Session, parent: SketchVersion, attributes: dict[str, Any]) -> AttributeSet:
    old = parent.attribute_set
    new = AttributeSet(description_id=old.description_id, attributes=attributes,
                       missing_fields=missing_fields(attributes), origin="refined")
    db.add(new)
    db.flush()
    return new


def _request_from(parent: SketchVersion, attribute_id: int, attributes: dict[str, Any], seed: int,
                  feature: str, instruction: str) -> dict[str, Any]:
    """Everything except the changed feature is copied from the parent version."""
    built = build_prompt(attributes)
    return {
        "attribute_id": attribute_id, "parent_sketch_id": parent.sketch_id,
        "feature": feature, "instruction": instruction,
        "prompt": built.prompt, "negative_prompt": built.negative, "seeds": [seed],
        "model": parent.settings["model"], "size": parent.settings["size"],
        "steps": parent.steps, "guidance": parent.guidance,
        "front_face_guide": parent.settings["front_face_guide"],
    }


def start_refinement(db: Session, user: User, parent: SketchVersion, feature: str,
                     instruction: str) -> GenerationJob:
    """FR-REF-01: change one attribute and redraw with the same seed."""
    try:
        change = apply_instruction(feature, instruction, parent.attribute_set.attributes)
    except InstructionError as error:
        raise _unprocessable(str(error)) from None
    attribute_set = _changed_set(db, parent, change.attributes)
    request = _request_from(parent, attribute_set.attribute_id, change.attributes, parent.seed,
                            feature, instruction)
    return queue.enqueue(db, parent.case_id, user.user_id, "seed_reuse", request)


def start_region_edit(db: Session, user: User, parent: SketchVersion, feature: str,
                      instruction: str, mask_data: str) -> GenerationJob:
    """FR-REF-02: redraw only the area the user marked.

    With no instruction the area is simply drawn again, which repairs a badly drawn spot.
    """
    if feature not in REFINE_BY_KEY:
        raise _unprocessable("Choose one of the listed features.")
    attributes, attribute_id, seed = parent.attribute_set.attributes, parent.attribute_id, new_seed()
    if instruction:
        try:
            change = apply_instruction(feature, instruction, attributes)
        except InstructionError as error:
            raise _unprocessable(str(error)) from None
        attributes = change.attributes
        attribute_id = _changed_set(db, parent, attributes).attribute_id
        seed = parent.seed

    mask = _read_mask(mask_data, parent.settings["size"])
    request = _request_from(parent, attribute_id, attributes, seed, feature, instruction)
    job = queue.enqueue(db, parent.case_id, user.user_id, "inpaint", request)
    path = storage.mask_file(parent.case_id, job.job_id)
    mask.save(storage.new_file(path))
    job.request = {**request, "mask_path": path}
    return job


def _read_mask(data: str, size: int) -> Image.Image:
    """Decode the brush drawing into a black and white mask the size of the sketch."""
    try:
        raw = base64.b64decode(data.split(",", 1)[-1], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
            if image.width > 2048 or image.height > 2048:
                raise ValueError("mask too large")
            mask = image.convert("L")
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError):
        raise _unprocessable("The marked area could not be read. Mark it again.") from None
    mask = mask.resize((size, size), Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    marked = mask.histogram()[255] / (size * size)
    if marked < 0.001:
        raise _unprocessable("Mark the area to redraw with the brush first.")
    if marked > 0.8:
        raise _unprocessable("Almost the whole sketch is marked. Mark only the part to change.")
    return mask
