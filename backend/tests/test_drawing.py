"""What is drawn without the image model: the outline, the marks and the paper."""

import io
import random

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.services.prompts import build_prompt
from app.worker.engine import Drawing
from app.worker.finish import drawn_by_hand, finish, white_paper

MIDDLE = 256


def drawing(**kw) -> Drawing:
    return Drawing(prompt="", negative="", seed=7, size=512, steps=30, guidance=7.5,
                   **{"outline": Image.new("L", (512, 512)), **kw})


def difference(marks: list[dict]) -> np.ndarray:
    paper = Image.new("L", (512, 512), 255)
    return np.argwhere(np.asarray(finish(paper, drawing(), {"marks": marks})) < 250)


@pytest.mark.parametrize("kind", ["scar", "mole", "birthmark"])
def test_left_is_the_persons_own_left(kind):
    left = difference([{"type": kind, "position": "left cheek"}])
    right = difference([{"type": kind, "position": "right cheek"}])
    assert len(left) > 30 and len(right) > 30
    assert left[:, 1].min() > MIDDLE > right[:, 1].max()  # seen from the front, his left is our right


def test_a_mark_is_never_put_at_an_invented_place():
    """The witness saw a scar but does not know where: nothing is drawn and the model is not told."""
    unknown = [{"type": "scar", "position": None}]
    assert len(difference(unknown)) == 0
    assert "scar" not in build_prompt({"gender": "male", "marks": unknown}).prompt
    assert drawn_by_hand({"marks": unknown}) == []


def test_marks_on_both_cheeks():
    both = difference([{"type": "scar", "position": "cheeks"}])
    assert (both[:, 1] < MIDDLE).any() and (both[:, 1] > MIDDLE).any()


def test_grey_paper_becomes_white_and_pencil_stays_dark():
    shade = np.tile(np.linspace(205, 235, 512), (512, 1))
    noisy = shade + np.random.default_rng(1).normal(0, 1.5, shade.shape)
    sketch = Image.fromarray(noisy.clip(0, 255).astype(np.uint8))
    ImageDraw.Draw(sketch).ellipse((150, 120, 360, 420), outline=40, width=6)
    done = np.asarray(white_paper(sketch))
    assert done[:100].min() > 240 and done[270, 151:156].max() < 90


def test_pixels_outside_the_area_are_the_parents_own():
    rng = random.Random(3)
    parent = Image.new("L", (512, 512))
    parent.putdata([rng.randrange(256) for _ in range(512 * 512)])
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).rectangle((200, 200, 300, 300), fill=255)
    new = finish(Image.new("L", (512, 512), 120), drawing(parent=parent, mask=mask), {"marks": []})
    same = np.asarray(new) == np.asarray(parent)
    assert same[np.asarray(mask) == 0].all() and not same[210:290, 210:290].all()


# -- for the interface ----------------------------------------------------------------
def test_outline_follows_the_attributes(investigator):
    def lines(**attributes) -> dict:
        return investigator.post("/outline", {"attributes": attributes}).json()

    empty = lines()
    assert {"gender", "face_shape", "nose", "eyes"} <= set(empty["missing"])
    assert {"nose", "eyes", "face_shape"} <= {line["feature"] for line in empty["outline"]}

    def width(answer: dict, feature: str) -> float:
        xs = [x for line in answer["outline"] if line["feature"] == feature for x, _ in line["points"]]
        return max(xs) - min(xs)

    assert width(lines(nose=["broad"]), "nose") > width(lines(nose=["thin"]), "nose")
    assert "glasses" in {line["feature"] for line in lines(glasses="glasses")["outline"]}
    investigator.post("/outline", {"attributes": {"nose": ["purple"]}}, 422)


def test_usual_area_of_a_feature(investigator, other_investigator, generated):
    sketch = generated["sketches"][0]["sketch_id"]

    def area(feature: str) -> np.ndarray:
        answer = investigator.get(f"/sketches/{sketch}/area", params={"feature": feature})
        return np.asarray(Image.open(io.BytesIO(answer.content)).convert("L")) > 127

    nose, hair = area("nose"), area("hair")
    size = len(nose)
    rows, columns = np.nonzero(nose)
    assert 0.35 < columns.mean() / size < 0.65 and 0.40 < rows.mean() / size < 0.70 and nose.mean() < 0.12
    assert hair[: size // 5].mean() > 0.5 and not hair[rows.max(), int(columns.mean())]
    other_investigator.get(f"/sketches/{sketch}/area", expect=403, params={"feature": "nose"})
    investigator.get(f"/sketches/{sketch}/area", expect=422, params={"feature": "horns"})
