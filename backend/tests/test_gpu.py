"""The real image model, from the description to the finished drawing (TC-GEN-02, TC-REF-01, TC-REF-02).

These tests draw on the graphics card and take several minutes, so they only run on request:

    cd backend
    <runtime folder>\\venv\\Scripts\\python.exe -m pytest tests/test_gpu.py --gpu -s

They measure what a program can measure: size, seeds, and which pixels changed. Whether a
sketch fits its description is for people to judge (SRS 6.3).
"""

import base64
import io

import numpy as np
import pytest
from conftest import REAL, SessionLocal
from PIL import Image, ImageDraw, ImageFilter

from app.models import SketchVersion
from app.services import queue, storage

pytestmark = pytest.mark.gpu
WITNESS = ("He was a man around 30 with an oval face, short curly black hair, thick eyebrows, a broad nose "
           "and a light beard. He had a scar on his left cheek.")


@pytest.fixture(scope="module")
def worker(api):
    from app.worker.engine import Engine
    from app.worker.run import Worker
    worker = Worker(Engine(REAL.models_dir))
    print(f"\n{worker.engine.device_name}")
    yield worker
    worker.engine.unload()


@pytest.fixture(scope="module")
def draw(worker):
    """Finish every job in the queue, and say how long each one took."""
    def run() -> None:
        with SessionLocal() as db:
            while job := queue.claim_next(db):
                worker.process(db, job)
                db.refresh(job)
                assert job.status.value == "done", job.error
                print(f"{job.kind}: {len(job.result)} sketch(es) in {job.seconds:.0f} s")
    return run


@pytest.fixture(scope="module")
def drawn(admin, investigator, draw):
    """Four variants of one face, drawn with fewer steps than usual to save time."""
    before = admin.get("/admin/settings").json()
    keys = ("image_model", "image_size", "num_variants", "steps", "guidance", "front_face_guide")
    admin.call("PUT", "/admin/settings", 200, json={**{k: before[k] for k in keys}, "steps": 16})
    case = investigator.new_case(title="Drawn with the real model")
    attributes = investigator.describe(case["case_id"], WITNESS)
    investigator.post(f"/cases/{case['case_id']}/generate", {"attribute_id": attributes["attribute_id"]}, 202)
    draw()
    yield {"case_id": case["case_id"],
           "sketches": investigator.get(f"/cases/{case['case_id']}/sketches").json()}
    admin.call("PUT", "/admin/settings", 200, json={k: before[k] for k in keys})


def pixels(sketch_id: int) -> np.ndarray:
    with SessionLocal() as db:
        return np.asarray(Image.open(storage.resolve(db.get(SketchVersion, sketch_id).image_path)), dtype=int)


def newest(investigator, case_id: int) -> dict:
    return investigator.get(f"/cases/{case_id}/sketches").json()[-1]


def test_tc_gen_02_four_different_pencil_sketches(drawn):
    pictures = [pixels(s["sketch_id"]) for s in drawn["sketches"]]
    assert len(pictures) == 4 and len({s["seed"] for s in drawn["sketches"]}) == 4
    for picture in pictures:
        assert picture.shape == (512, 512)  # one channel: black and white
        corners = np.concatenate([picture[:30, :30].ravel(), picture[:30, -30:].ravel()])
        assert corners.min() > 235  # white paper
        face = picture[110:400, 130:380]
        assert (face < 110).mean() > 0.02  # lines and shading in the middle, where the face belongs
    for i, one in enumerate(pictures):
        assert all(np.abs(one - other).mean() > 4 for other in pictures[i + 1:])


def test_the_same_seed_gives_the_same_sketch(drawn, worker):
    first = drawn["sketches"][0]
    with SessionLocal() as db:
        from app.models import GenerationJob
        from app.worker.finish import finish
        job = db.get(GenerationJob, db.get(SketchVersion, first["sketch_id"]).settings["job_id"])
        drawing, attributes = worker._drawing(db, job, first["seed"])
        again = finish(worker.engine.draw(drawing), drawing, attributes)
    assert np.abs(np.asarray(again, dtype=int) - pixels(first["sketch_id"])).max() <= 2


def test_tc_ref_01_only_the_nose_changes(drawn, investigator, draw):
    parent = drawn["sketches"][0]
    area = investigator.get(f"/sketches/{parent['sketch_id']}/area", params={"feature": "nose"}).content
    near = Image.open(io.BytesIO(area)).convert("L").resize((512, 512)).filter(ImageFilter.MaxFilter(61))
    investigator.post(f"/sketches/{parent['sketch_id']}/refine", {"feature": "nose", "instruction": "thin nose"}, 202)
    draw()
    child = newest(investigator, drawn["case_id"])
    assert child["seed"] == parent["seed"] and child["parent_id"] == parent["sketch_id"]
    change = np.abs(pixels(child["sketch_id"]) - pixels(parent["sketch_id"]))
    print(f"{(change == 0).mean():.1%} of the sketch is untouched")
    assert (change == 0).mean() > 0.80  # hair, eyes, mouth and outline are the same pixels
    assert not change[np.asarray(near) == 0].any()
    assert change.max() > 40  # and the nose is really drawn anew


def test_tc_ref_02_only_the_marked_area_changes(drawn, investigator, draw):
    parent = drawn["sketches"][1]
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).ellipse((150, 330, 362, 470), fill=255)
    buffer = io.BytesIO()
    mask.save(buffer, "PNG")
    investigator.post(f"/sketches/{parent['sketch_id']}/region", {
        "feature": "facial_hair", "instruction": "full beard",
        "mask": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()}, 202)
    draw()
    child = newest(investigator, drawn["case_id"])
    inside = np.asarray(mask) > 0
    old, new = pixels(parent["sketch_id"]), pixels(child["sketch_id"])
    assert not (old != new)[~inside].any()
    assert new[inside].mean() < old[inside].mean()  # a full beard is darker than a light one


def test_the_scar_is_on_the_correct_side(drawn, worker):
    """ "His left cheek" is on the right of the picture. Compared with the same face without the scar."""
    from app.models import GenerationJob
    from app.worker.finish import finish
    first = drawn["sketches"][0]
    with SessionLocal() as db:
        job = db.get(GenerationJob, db.get(SketchVersion, first["sketch_id"]).settings["job_id"])
        drawing, attributes = worker._drawing(db, job, first["seed"])
        raw = worker.engine.draw(drawing)
        without = finish(raw, drawing, {**attributes, "marks": []})
    changed = np.argwhere(np.asarray(without, dtype=int) != pixels(first["sketch_id"]))
    assert len(changed) > 50
    y, x = changed.mean(axis=0)
    assert 300 < x < 400 and 240 < y < 370
