"""M4 and M5: prompts, the queue, generation and refinement.

The worker code is the real one. Only the image model is the stand-in from conftest.py;
tests/test_gpu.py repeats the important checks with the real model.
"""

import base64
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select, update

from app.database import SessionLocal
from app.models import GenerationJob, JobStatus, ModelSettings, SketchVersion
from app.nlp.extractor import extract
from app.nlp.schema import clean_attributes
from app.services import queue, storage
from app.services.prompts import NEGATIVE, STYLE, build_prompt

from conftest import DESCRIPTION


@pytest.fixture(autouse=True)
def empty_queue(api):
    """Jobs that other tests left waiting would otherwise be drawn first."""
    with SessionLocal() as session:
        session.execute(update(GenerationJob).where(GenerationJob.status.in_(
            [JobStatus.queued, JobStatus.running])).values(status=JobStatus.cancelled))
        session.commit()


# -- prompt (FR-GEN-01) ---------------------------------------------------------
def test_tc_gen_01_prompt_matches_the_example_in_the_srs():
    """SRS 5.6, word for word."""
    built = build_prompt(extract(DESCRIPTION).attributes)
    assert built.prompt == (
        "forensic pencil sketch, police composite drawing, front view portrait, neutral expression, "
        "plain white background, monochrome graphite, adult man, about 30 years old, oval face, "
        "short curly black hair, thick eyebrows, broad nose, light stubble beard")
    assert built.negative == "colour, photo, cartoon, anime, text, watermark, blurry, side view, extra faces"


def test_tc_gen_01_every_attribute_reaches_the_prompt():
    full = clean_attributes({
        "gender": "female", "age_range": "40-50", "age": 45, "face_shape": "heart", "hair_length": "long",
        "hair_type": "wavy", "hair_colour": "grey", "hair_style": "side part", "eyebrows": ["thin", "arched"],
        "eyes": ["narrow"], "nose": ["long", "hooked"], "lips": ["full", "wide"], "facial_hair": ["moustache"],
        "ears": ["large"], "glasses": "glasses", "wrinkles": "deep wrinkles",
        "marks": [{"type": "scar", "position": "left cheek"}, {"type": "mole", "position": "chin"}]})
    built = build_prompt(full)
    assert built.prompt.startswith(STYLE) and built.negative.startswith(NEGATIVE)
    for words in ("woman", "45 years", "heart-shaped face", "long wavy grey hair", "side part",
                  "thin arched eyebrows", "narrow eyes", "long hooked nose", "full lips", "wide mouth", "moustache",
                  "large ears", "wearing glasses", "deep wrinkles", "scar on the left cheek", "mole on the chin"):
        assert words in built.prompt, words


def test_things_that_are_absent_go_into_the_negative_prompt():
    """Image models read "no glasses" as "glasses"."""
    built = build_prompt(extract("bald man, clean shaven, no glasses").attributes)
    assert "glasses" not in built.prompt and "glasses" in built.negative
    assert "beard" in built.negative and "hair on head" in built.negative


def test_a_beard_is_only_drawn_if_somebody_saw_one():
    man, woman, unknown = (build_prompt(extract(f"{who}, round face").attributes) for who in ("man", "woman", "person"))
    assert "clean-shaven" in man.prompt and "beard" in man.negative
    assert "shaven" not in woman.prompt and "beard" in woman.negative
    assert "shaven" not in unknown.prompt


# -- generation and queue (FR-GEN-02, FR-GEN-04) ------------------------------------
def test_tc_gen_02_four_variants_with_stored_seeds(generated, run_worker, investigator, db):
    sketches = generated["sketches"]
    assert [s["version_no"] for s in sketches] == [1, 2, 3, 4]
    assert len({s["seed"] for s in sketches}) == 4
    for s in sketches:
        assert (s["steps"], s["guidance"], s["settings"]["size"], s["method"]) == (30, 7.5, 512, "generate")
        assert s["prompt"] and s["negative_prompt"] and s["settings"]["model"] and s["parent_id"] is None

    # Draw again with the stored prompt and seed: the same image
    first = db.get(SketchVersion, sketches[0]["sketch_id"])
    job = queue.enqueue(db, first.case_id, investigator.user["user_id"], "generate", {
        "attribute_id": first.attribute_id, "prompt": first.prompt, "negative_prompt": first.negative_prompt,
        "seeds": [first.seed], "model": first.settings["model"], "size": first.settings["size"],
        "steps": first.steps, "guidance": first.guidance, "front_face_guide": first.settings["front_face_guide"]})
    db.commit()
    run_worker()
    db.refresh(job)
    again = db.get(SketchVersion, job.result[0])
    assert storage.resolve(again.image_path).read_bytes() == storage.resolve(first.image_path).read_bytes()


def test_tc_gen_03_the_outline_is_centred_and_follows_the_description():
    from app.worker.guide import draw_guide

    def outline(words):
        return np.asarray(draw_guide(clean_attributes(extract(words).attributes), 512).convert("L"), dtype=int)

    plain = outline("a man")
    assert np.abs(plain - plain[:, ::-1]).mean() < 1  # the left half mirrors the right half
    for words in ("broad nose", "round face", "thick eyebrows", "large eyes", "thin lips", "protruding ears"):
        assert np.abs(outline(f"a man with a {words}") - plain).max() > 100, words


def test_tc_gen_04_jobs_wait_in_order_and_show_progress(investigator, other_investigator, run_worker, db):
    """NFR-PERF-04: at least five requests wait without being lost, from several users at once."""
    # The stand-in model draws in no time, so give the earlier jobs a realistic duration
    db.execute(update(GenerationJob).where(GenerationJob.kind == "generate").values(seconds=100))
    db.commit()
    jobs = []
    for i in range(6):
        user = (investigator, other_investigator)[i % 2]
        case = user.new_case()["case_id"]
        attributes = user.describe(case)["attribute_id"]
        jobs.append((user, user.post(f"/cases/{case}/generate", {"attribute_id": attributes}, 202).json()))
    waits = []
    for position, (user, job) in enumerate(jobs):
        now = user.get(f"/jobs/{job['job_id']}").json()
        assert now["status"] == "queued" and now["jobs_ahead"] == position
        waits.append(now["wait_seconds"])
    assert waits == [100, 200, 300, 400, 500, 600]
    assert investigator.get("/worker").json()["waiting"] == 6

    run_worker()
    finished = [db.get(GenerationJob, job["job_id"]) for _, job in jobs]
    assert all(j.status is JobStatus.done and j.progress == 100 and len(j.result) == 4 for j in finished)
    assert [j.finished_at for j in finished] == sorted(j.finished_at for j in finished)
    assert all(j.seconds is not None for j in finished)  # NFR-PERF-03: times are recorded


def test_a_job_is_never_given_to_two_workers(investigator):
    case = investigator.new_case()["case_id"]
    attributes = investigator.describe(case)["attribute_id"]
    for _ in range(2):
        investigator.post(f"/cases/{case}/generate", {"attribute_id": attributes}, 202)
    with SessionLocal() as one, SessionLocal() as two:
        waiting = select(GenerationJob).where(GenerationJob.status == JobStatus.queued).order_by(
            GenerationJob.job_id).limit(1).with_for_update(skip_locked=True)
        assert one.scalars(waiting).one().job_id != two.scalars(waiting).one().job_id
        one.rollback(), two.rollback()
        a, b, c = queue.claim_next(one), queue.claim_next(two), queue.claim_next(one)
        assert a.job_id != b.job_id and c is None
        for job, session in ((a, one), (b, two)):
            job.status = JobStatus.cancelled
            session.commit()


def test_a_failed_job_keeps_finished_sketches_and_can_be_retried(investigator, admin, run_worker, fake_engine):
    """NFR-REL: the third of four sketches fails. Two are kept, and the retry draws only the missing two."""
    case = investigator.new_case()
    attributes = investigator.describe(case["case_id"])["attribute_id"]
    job = investigator.post(f"/cases/{case['case_id']}/generate", {"attribute_id": attributes}, 202).json()
    fake_engine.fail_on = 3
    run_worker()
    failed = investigator.get(f"/jobs/{job['job_id']}").json()
    assert failed["status"] == "failed" and len(failed["sketch_ids"]) == 2
    assert "simulated" not in failed["error"] and "Try again" in failed["error"]
    assert [j["job_id"] for j in investigator.get(f"/cases/{case['case_id']}/jobs").json()] == [job["job_id"]]
    entry = admin.get("/admin/audit", params={"action": "generation_failed"}).json()["items"][0]
    assert entry["target"] == f"case {case['case_no']}" and "Kept: Versions 1 to 2" in entry["details"]

    fake_engine.fail_on = None
    investigator.post(f"/jobs/{job['job_id']}/retry")
    run_worker()
    sketches = investigator.get(f"/cases/{case['case_id']}/sketches").json()
    assert [s["version_no"] for s in sketches] == [1, 2, 3, 4]
    assert len({s["seed"] for s in sketches}) == 4
    assert [s["sketch_id"] for s in sketches][:2] == failed["sketch_ids"]


def test_cancelling_stops_the_drawing(investigator, run_worker, fake_engine):
    case = investigator.new_case()["case_id"]
    attributes = investigator.describe(case)["attribute_id"]
    job = investigator.post(f"/cases/{case}/generate", {"attribute_id": attributes}, 202).json()["job_id"]
    draw = fake_engine.draw

    def cancelled_while_drawing(drawing, on_step):
        if len(fake_engine.drawn) == 1:
            investigator.post(f"/jobs/{job}/cancel")
        return draw(drawing, on_step)

    fake_engine.draw = cancelled_while_drawing
    run_worker()
    assert investigator.get(f"/jobs/{job}").json()["status"] == "cancelled"
    assert len(investigator.get(f"/cases/{case}/sketches").json()) == 1
    investigator.post(f"/jobs/{job}/cancel", expect=409)


def test_interrupted_jobs_return_to_the_queue(investigator, run_worker, db):
    """The power fails while a job is being drawn. After the restart it is drawn."""
    case = investigator.new_case()["case_id"]
    attributes = investigator.describe(case)["attribute_id"]
    job = investigator.post(f"/cases/{case}/generate", {"attribute_id": attributes}, 202).json()["job_id"]
    assert queue.claim_next(db).job_id == job
    assert queue.return_interrupted_jobs(db) == 1
    run_worker()
    assert investigator.get(f"/jobs/{job}").json()["status"] == "done"


# -- refinement (FR-REF-01 to FR-REF-03) -------------------------------------------------
def refine(user, sketch, run_worker, feature, instruction):
    user.post(f"/sketches/{sketch['sketch_id']}/refine", {"feature": feature, "instruction": instruction}, 202)
    run_worker()
    return user.get(f"/cases/{sketch['case_id']}/sketches").json()[-1]


def test_tc_ref_01_change_only_the_nose(investigator, generated, run_worker, fake_engine):
    parent = generated["sketches"][1]
    child = refine(investigator, parent, run_worker, "nose", "make the nose thinner")
    assert child["parent_id"] == parent["sketch_id"] and child["seed"] == parent["seed"]
    changed = {k for k in child["attributes"] if child["attributes"][k] != parent["attributes"][k]}
    assert changed == {"nose"} and child["attributes"]["nose"] == ["thin"]
    assert child["prompt"] == parent["prompt"].replace("broad nose", "thin nose")
    assert child["refinement"]["from_version"] == 2 and child["refinement"]["feature"] == "nose"

    # The engine was told to change the area of the nose and nothing else
    drawing = fake_engine.drawn[-1]
    mask = np.asarray(drawing.mask)
    assert mask[300, 256] == 255 and mask[:150].max() == 0 and mask[450:].max() == 0 and mask[:, :100].max() == 0
    assert drawing.emphasis == ("thin nose",)


def brush(size=512, box=(150, 330, 360, 440)) -> str:
    image = Image.new("L", (size, size), 0)
    ImageDraw.Draw(image).ellipse(box, fill=255)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def pixels(db, sketch):
    return np.asarray(Image.open(storage.resolve(db.get(SketchVersion, sketch["sketch_id"]).image_path)), dtype=int)


def test_tc_ref_02_only_the_marked_area_changes(investigator, generated, run_worker, db):
    parent = generated["sketches"][0]
    investigator.post(f"/sketches/{parent['sketch_id']}/region",
                      {"feature": "facial_hair", "instruction": "full beard", "mask": brush()}, 202)
    run_worker()
    child = investigator.get(f"/cases/{generated['case_id']}/sketches").json()[-1]
    assert child["method"] == "inpaint" and child["attributes"]["facial_hair"] == ["full beard"]
    inside = np.asarray(Image.open(io.BytesIO(base64.b64decode(brush().split(",")[1])))) > 0
    changed = pixels(db, parent) != pixels(db, child)
    assert changed[inside].mean() > 0.5
    assert not changed[~inside].any()


def test_marked_area_must_make_sense(investigator, generated):
    path = f"/sketches/{generated['sketches'][0]['sketch_id']}/region"
    body = {"feature": "hair", "instruction": ""}
    empty, everything = brush(box=(0, 0, 1, 1)), brush(box=(-300, -300, 900, 900))
    for mask, words in ((empty, "Mark the area"), (everything, "Almost the whole"), ("data:,nonsense", "Mark it again")):
        assert words in investigator.post(path, {**body, "mask": mask}, 422).json()["detail"]


def test_tc_ref_03_three_refinements_make_a_chain_of_four(investigator, generated, run_worker, db):
    chain = [generated["sketches"][0]]
    before = pixels(db, chain[0])
    for feature, words in (("nose", "thinner"), ("hair", "longer"), ("glasses", "add glasses")):
        chain.append(refine(investigator, chain[-1], run_worker, feature, words))
    for parent, child in zip(chain, chain[1:]):
        assert child["parent_id"] == parent["sketch_id"]
    assert len({s["sketch_id"] for s in chain}) == 4
    last = chain[-1]["attributes"]
    assert last["nose"] == ["thin"] and last["hair_length"] == "medium" and last["glasses"] == "glasses"
    assert (pixels(db, chain[0]) == before).all()  # nothing was overwritten
    assert chain[0]["attributes"]["nose"] == ["broad"]
    # Going back: a second branch from the first version is possible
    branch = refine(investigator, chain[0], run_worker, "nose", "longer")
    assert branch["parent_id"] == chain[0]["sketch_id"]


def test_settings_changed_later_do_not_change_a_refinement(investigator, generated, run_worker, db):
    row = db.get(ModelSettings, 1)
    row.steps = 12
    db.commit()
    try:
        child = refine(investigator, generated["sketches"][0], run_worker, "nose", "thinner")
        assert child["steps"] == 30
    finally:
        row.steps = 30
        db.commit()


@pytest.mark.parametrize("feature,instruction", [("nose", "make it nicer"), ("horns", "bigger"), ("nose", "")])
def test_instructions_that_cannot_be_followed_are_explained(investigator, generated, feature, instruction):
    answer = investigator.post(f"/sketches/{generated['sketches'][0]['sketch_id']}/refine",
                               {"feature": feature, "instruction": instruction}, 422)
    assert len(answer.json()["detail"]) > 15
