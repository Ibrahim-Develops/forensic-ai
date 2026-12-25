"""M2 and M3: descriptions, missing details and attribute extraction."""

import json
import sys
import time
from pathlib import Path

import pytest

from app.nlp.extractor import extract
from app.nlp.instructions import InstructionError, apply_instruction
from app.nlp.schema import FEATURES, clean_attributes, missing_fields
from app.services import word_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evaluation"))
from evaluate_extraction import evaluate, scores  # noqa: E402


def test_tc_desc_01_free_text_is_saved_with_the_case(investigator):
    case = investigator.new_case()["case_id"]
    words = "He was around 35 with a round face, a short beard and glasses."
    saved = investigator.describe(case, words)
    assert saved["description"]["text"] == words and saved["description"]["source"] == "free_text"
    assert saved["attributes"]["face_shape"] == "round" and saved["attributes"]["age"] == 35
    again = investigator.get(f"/attribute-sets/{saved['attribute_id']}").json()
    assert again["attributes"] == saved["attributes"]


def test_tc_desc_02_guided_form(investigator):
    case = investigator.new_case()["case_id"]
    form = {"gender": "female", "age_range": "20-30", "hair_length": "long", "hair_colour": "brown",
            "eyes": ["large"], "marks": [{"type": "mole", "position": "chin"}]}
    saved = investigator.post(f"/cases/{case}/descriptions", {"source": "form", "attributes": form}, 201).json()
    for key, value in form.items():
        assert saved["attributes"][key] == value
    assert "Hair length: long" in saved["description"]["text"]
    assert "long brown hair" in saved["prompt"]
    for wrong in ({"eyes": ["purple"]}, {"unknown": "x"}, {"age": 400}):
        investigator.post(f"/cases/{case}/descriptions", {"source": "form", "attributes": wrong}, 422)
    investigator.post(f"/cases/{case}/descriptions", {"source": "form", "attributes": {}}, 422)


def test_tc_desc_03_missing_details_are_listed_but_do_not_block(investigator):
    """The description has no nose and no eyes. Both are listed, and the user may go on."""
    words = "man around 30, oval face, short black hair, thick eyebrows, full lips, clean shaven"
    checked = investigator.post("/descriptions/check", {"text": words}).json()
    assert {"nose", "eyes"} <= set(checked["missing"])
    assert not {"gender", "age_range", "face_shape", "hair_length", "eyebrows", "lips"} & set(checked["missing"])
    case = investigator.new_case()["case_id"]
    saved = investigator.describe(case, words)
    assert {"nose", "eyes"} <= set(saved["missing_fields"])
    investigator.post(f"/cases/{case}/generate", {"attribute_id": saved["attribute_id"]}, 202)
    questions = {f["key"]: f["question"] for f in investigator.get("/attribute-schema").json()["features"]}
    assert all(questions[key].endswith("?") for key in saved["missing_fields"])


def test_unclear_words_are_pointed_out(investigator):
    found = investigator.post("/descriptions/check", {"text": "a man with a strange nose and nice eyes"}).json()
    assert {u["feature"] for u in found["unclear"]} >= {"nose", "eyes"}


@pytest.mark.parametrize("name", ["labelled_descriptions", "heldout_descriptions"])
def test_tc_nlp_01_extraction_accuracy(name):
    """Precision and recall on the labelled samples (50 development, 25 held out)."""
    result = evaluate(name)
    precision, recall, _ = scores(result["total"])
    assert result["samples"] >= 25
    assert precision >= 0.95 and recall >= 0.95, result["errors"]
    assert result["slowest_ms"] < 2000  # NFR-PERF-02


def test_tc_nlp_02_everyday_words_become_schema_values():
    attributes = extract("fat nose, no hair").attributes
    assert attributes["nose"] == ["broad"] and attributes["hair_length"] == "bald"


def test_tc_nlp_03_corrected_attributes_are_used(investigator):
    case = investigator.new_case()["case_id"]
    saved = investigator.describe(case)
    assert saved["attributes"]["nose"] == ["broad"]
    fixed = {**saved["attributes"], "nose": ["thin", "hooked"]}
    answer = investigator.call("PUT", f"/attribute-sets/{saved['attribute_id']}", 200,
                               json={"attributes": fixed}).json()
    assert answer["origin"] == "approved" and answer["attributes"]["nose"] == ["thin", "hooked"]
    assert "thin hooked nose" in answer["prompt"] and "broad" not in answer["prompt"]


def test_editing_attributes_never_changes_sketches_that_exist(investigator, generated):
    """NFR-REL: an old version keeps the values it was drawn with."""
    first = generated["attributes"]
    changed = {**first["attributes"], "nose": ["thin"]}
    answer = investigator.call("PUT", f"/attribute-sets/{first['attribute_id']}", 200,
                               json={"attributes": changed}).json()
    assert answer["attribute_id"] != first["attribute_id"]
    for sketch in investigator.get(f"/cases/{generated['case_id']}/sketches").json():
        assert sketch["attributes"]["nose"] == ["broad"]


def test_extraction_takes_less_than_two_seconds(investigator):
    """NFR-PERF-02."""
    text = "He was about 45, tall, with a long face, grey receding hair, thin lips and a scar on his left cheek. " * 12
    started = time.perf_counter()
    investigator.post("/descriptions/check", {"text": text})
    assert time.perf_counter() - started < 2


def test_descriptions_that_insult_a_group_are_refused_and_logged(investigator, admin):
    """SRS 4.5: abuse of protected groups is refused, ordinary descriptions of looks are not."""
    words = "a man with a beard, one of those filthy foreigners"
    case = investigator.new_case()
    assert investigator.post("/descriptions/check", {"text": words}, 422).json()["detail"] == word_filter.MESSAGE
    investigator.post(f"/cases/{case['case_id']}/descriptions", {"source": "free_text", "text": words}, 422)
    entry = admin.get("/admin/audit", params={"action": "description_rejected"}).json()["items"][0]
    assert entry["target"] == f"case {case['case_no']}" and "foreigners" not in json.dumps(entry)
    for fine in ("a Black man with dirty black hair", "an Asian woman with an ugly scar", "a foreign man, about 40"):
        investigator.post("/descriptions/check", {"text": fine}, 200)


@pytest.mark.parametrize("feature,words,key,value", [
    ("nose", "make the nose thinner", "nose", ["thin"]),
    ("hair", "longer and wavy", "hair_type", "wavy"),
    ("facial_hair", "full beard", "facial_hair", ["full beard"]),
    ("glasses", "remove the glasses", "glasses", "no glasses"),
    ("eyes", "make the eyes narrower", "eyes", ["narrow"]),
    ("age", "ten years older", "age", 40),
])
def test_refinement_instructions(feature, words, key, value):
    before = clean_attributes(extract("man around 30, broad nose, large eyes, short straight hair, stubble, "
                                      "glasses").attributes)
    assert apply_instruction(feature, words, before).attributes[key] == value


def test_an_instruction_that_means_nothing_is_explained():
    with pytest.raises(InstructionError) as error:
        apply_instruction("nose", "make it nicer somehow", clean_attributes({}))
    assert len(str(error.value)) > 20


def test_missing_fields_follow_the_schema():
    """Everything is asked for, the main features first, except what the face cannot have."""
    everything = missing_fields(clean_attributes({}))
    assert set(everything) == {f.key for f in FEATURES}
    assert everything[:sum(f.core for f in FEATURES)] == [f.key for f in FEATURES if f.core]
    assert "hair_colour" not in missing_fields(clean_attributes({"hair_length": "bald"}))
    assert "facial_hair" not in missing_fields(clean_attributes({"gender": "female"}))


def test_no_detail_disappears_without_a_word():
    woman = extract("a woman with a thin moustache and long hair")
    assert woman.attributes["facial_hair"] == ["moustache"]
    bald = extract("a bald man with curly grey hair on the sides")
    assert bald.attributes["hair_length"] == "bald"
    assert any("curly" in u["words"] for u in bald.unclear)


@pytest.mark.parametrize(("text", "key", "value"), [
    ("Scars and marks: none", "marks", []),
    ("Scars: a cut above the right eyebrow", "marks", [{"type": "scar", "position": "right eyebrow"}]),
    ("Wrinkles: deep", "wrinkles", "deep wrinkles"),
    ("Glasses: none", "glasses", "no glasses"),
    ("Facial hair: none", "facial_hair", ["clean-shaven"]),
    ("Hair type: curly", "hair_type", "curly"),
])
def test_notes_in_the_style_of_a_form_are_understood(text, key, value):
    """The interface adds such labels when the user answers a question about a missing detail."""
    assert extract(text).attributes[key] == value


def test_a_vague_word_is_settled_by_a_later_answer():
    assert [u["feature"] for u in extract("He had a normal nose.").unclear] == ["nose"]
    later = extract("He had a normal nose.\nNose: broad")
    assert later.unclear == [] and later.attributes["nose"] == ["broad"]
