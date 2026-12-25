"""The two parts of the evaluation plan that people have to judge (SRS 6.3).

    1. ratings.py draw     draws 30 sketches from the labelled descriptions, and 10 of them again
                           with one changed feature. About 35 minutes on a 4 GB card. It can be
                           stopped and started again.
    2. Several people open evaluation/ratings/index.html, answer the questions and save their
       answers. Put every saved file into evaluation/ratings.
    3. ratings.py score    attribute consistency in percent, refinement stability from 1 to 5

Run it with the Python of the project:
    <runtime folder>\\venv\\Scripts\\python.exe evaluation\\ratings.py draw
"""

import argparse
import csv
import html
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

HERE = Path(__file__).resolve().parent
OUT = HERE / "ratings"
sys.path.insert(0, str(HERE.parent / "backend"))

SIZE, STEPS, GUIDANCE = 512, 30, 7.5  # the standard settings of the system (SRS 5.6)
CHANGES = [("nose", "thin nose"), ("hair", "long hair"), ("eyes", "narrow eyes"), ("glasses", "add glasses"),
           ("eyebrows", "thin eyebrows"), ("lips", "full lips"), ("facial_hair", "full beard"), ("nose", "broad nose"),
           ("hair", "curly hair"), ("facial_hair", "moustache")]


# --------------------------------------------------------------------------
# 1. Draw
# --------------------------------------------------------------------------
def draw(count: int, pairs: int) -> None:
    from app.config import Settings
    from app.nlp.extractor import extract
    from app.nlp.instructions import InstructionError, apply_instruction, summarise
    from app.nlp.schema import FEATURES, describe_value
    from app.services.labels import labelled_png
    from app.services.prompts import build_prompt
    from app.worker.catalogue import IMAGE_MODELS
    from app.worker.engine import Engine
    from app.worker.finish import finish
    from app.worker.plan import plan_drawing
    from PIL import Image

    OUT.mkdir(exist_ok=True)
    engine, model = Engine(Settings().models_dir), next(iter(IMAGE_MODELS))
    print(f"{engine.device_name}, {IMAGE_MODELS[model].label}")

    def sketch(file: Path, attributes: dict, seed: int, feature=None, parent=None, before=None) -> Image.Image:
        if file.exists():  # below the sketch is the AI notice
            with Image.open(file) as image:
                return image.crop((0, 0, SIZE, SIZE)).convert("L")
        engine.load(model, True)
        started, prompt = time.perf_counter(), build_prompt(attributes)
        request = {"prompt": prompt.prompt, "negative_prompt": prompt.negative, "size": SIZE, "steps": STEPS,
                   "guidance": GUIDANCE, "front_face_guide": True, "feature": feature}
        plan = plan_drawing(request, attributes, seed, parent, before)
        image = finish(engine.draw(plan), plan, attributes)
        file.write_bytes(labelled_png(image, f"Evaluation sketch {file.stem}, seed {seed}", {}))
        print(f"{file.name}: {time.perf_counter() - started:.0f} s", flush=True)
        return image

    samples = json.loads((HERE / "labelled_descriptions.json").read_text(encoding="utf-8"))[:count]
    items, changes = [], iter(CHANGES[:pairs])
    change = next(changes, None)
    for sample in samples:
        number, attributes = sample["id"], extract(sample["text"]).attributes
        image = sketch(OUT / f"sketch_{number:02}.png", attributes, seed=1000 + number)
        items.append({"part": "consistency", "item": number, "text": sample["text"], "image": f"sketch_{number:02}.png",
                      "features": [[f.key, f"{f.label}: {describe_value(f.key, sample['labels'][f.key])}"]
                                   for f in FEATURES if sample["labels"].get(f.key)]})
        if change and not (change[0] == "facial_hair" and attributes.get("gender") != "male"):
            try:
                after = apply_instruction(*change, attributes).attributes
            except InstructionError:
                continue  # this face already has the feature, so use the change on the next one
            name = f"changed_{number:02}.png"
            sketch(OUT / name, after, 1000 + number, change[0], image, attributes)
            items.append({"part": "stability", "item": number, "text": summarise(attributes, after),
                          "before": f"sketch_{number:02}.png", "after": name, "feature": change[0]})
            change = next(changes, None)
    (OUT / "index.html").write_text(page(items), encoding="utf-8")
    print(f"Ready. Open {OUT / 'index.html'}")


def page(items: list[dict]) -> str:
    def picture(file: str, words: str) -> str:
        return f'<img src="{file}" alt="{words}" width="300" loading="lazy">'

    def question(words: str, name: str, choices: list[tuple[int, str]]) -> str:
        buttons = "".join(f'<label><input type="radio" name="{name}" value="{value}">{text}</label>'
                          for value, text in choices)
        return f"<fieldset><legend>{html.escape(words)}</legend>{buttons}</fieldset>"

    sections = {"consistency": "", "stability": ""}
    for i in items:
        part, number = i["part"], i["item"]
        if part == "consistency":
            pictures = picture(i["image"], "Sketch")
            questions = "".join(question(words, f"{part}|{number}|{key}", [(1, "Visible"), (0, "Not visible")])
                                for key, words in i["features"])
        else:
            pictures = picture(i["before"], "Before") + picture(i["after"], "After")
            questions = question("Apart from this change, how much of the face stayed the same?",
                                 f"{part}|{number}|{i['feature']}",
                                 [(1, "1 Another face"), (2, "2"), (3, "3"), (4, "4"), (5, "5 Exactly the same")])
        sections[part] += f"<section>{pictures}<div><p>{html.escape(i['text'])}</p>{questions}</div></section>\n"
    return PAGE.replace("{{consistency}}", sections["consistency"]).replace("{{stability}}", sections["stability"])


PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Forensic AI sketch ratings</title>
<style>
  body { font: 16px/1.45 system-ui, sans-serif; color: #15191d; background: #d9dee1; max-width: 1040px; margin: auto; padding: 24px 24px 110px }
  section { display: flex; flex-wrap: wrap; gap: 20px; background: #fff; padding: 20px; margin: 0 0 16px }
  section > div { flex: 1; min-width: 280px } section p { margin: 0 0 12px }
  fieldset { border: 0; border-top: 1px solid #b9c2c9; padding: 6px 0; margin: 0 } legend { float: left; width: 230px; padding: 0 }
  section:has(img + img) legend { float: none; width: auto; padding: 6px 0 }
  label { margin-right: 14px; white-space: nowrap }
  form > div { position: fixed; inset: auto 0 0; background: #15191d; color: #fff; padding: 14px 24px; display: flex; gap: 16px; align-items: center; flex-wrap: wrap }
  button, #who { font: inherit; padding: 7px 14px; border: 0 } button { background: #f6c700; font-weight: 600; cursor: pointer }
</style>
<h1>Rate the sketches</h1>
<p>A computer drew these sketches from a short text. They show nobody in particular. Judge only what you see: there are no right answers. A number is enough as your name.</p>
<form>
  <h2>1. Is each requested feature visible?</h2>
  {{consistency}}
  <h2>2. How much of the face stayed the same?</h2>
  {{stability}}
  <div><label>Name or number <input id="who" required maxlength="40"></label> <button>Save my answers</button> <span role="status"></span></div>
</form>
<script>
  const form = document.querySelector('form'), status = document.querySelector('[role=status]'), KEY = 'forensic-ai-ratings'
  const names = [...new Set([...form.querySelectorAll('[type=radio]')].map((r) => r.name))]
  const answers = JSON.parse(localStorage.getItem(KEY) || '{}')
  for (const [name, value] of Object.entries(answers)) { const r = [...form.querySelectorAll('[type=radio]')].find((r) => r.name === name && r.value === value); if (r) r.checked = true }
  const count = () => { status.textContent = names.filter((n) => answers[n]).length + ' of ' + names.length + ' answered' }
  form.addEventListener('change', (e) => { if (e.target.type === 'radio') { answers[e.target.name] = e.target.value; localStorage.setItem(KEY, JSON.stringify(answers)); count() } })
  form.addEventListener('submit', (e) => {
    e.preventDefault()
    const lines = ['part,item,feature,answer', ...names.filter((n) => answers[n]).map((n) => [...n.split('|'), answers[n]].join(','))]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([lines.join('\\n')], { type: 'text/csv' }))
    link.download = 'answers_' + document.querySelector('#who').value.replace(/[^\\w-]+/g, '_') + '.csv'
    link.click()
    localStorage.removeItem(KEY)  // the next person on this computer must not see these answers
    status.textContent = 'Saved as ' + link.download + '. Copy it into evaluation/ratings. Next person: reload the page.'
  })
  count()
</script>
"""


# --------------------------------------------------------------------------
# 3. Score
# --------------------------------------------------------------------------
def score() -> None:
    files = sorted(OUT.glob("answers_*.csv"))
    if not files:
        sys.exit(f"There are no answers yet. Put the saved files (answers_….csv) into {OUT}")
    visible, stable = defaultdict(list), []
    for file in files:
        with open(file, encoding="utf-8-sig", newline="") as lines:
            for row in csv.DictReader(lines):
                if row["part"] == "consistency":
                    visible[row["feature"]].append(int(row["answer"]))
                else:
                    stable.append(int(row["answer"]))
    print(f"{len(files)} people\n\nAttribute consistency")
    for key, answers in visible.items():
        print(f"  {key:<14}{mean(answers):>7.0%}   {len(answers)} answers")
    everything = [a for answers in visible.values() for a in answers]
    if everything:
        print(f"  {'ALL':<14}{mean(everything):>7.1%}   {len(everything)} answers")
    if stable:
        spread = f", standard deviation {stdev(stable):.2f}" if len(stable) > 1 else ""
        print(f"\nRefinement stability (1 to 5)\n  mean {mean(stable):.2f}{spread}, {len(stable)} answers")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sketches for people to rate, and the result")
    parser.add_argument("what", choices=["draw", "score"])
    parser.add_argument("--count", type=int, default=30, help="number of descriptions (SRS 6.3 asks for 30)")
    parser.add_argument("--pairs", type=int, default=10, help="number of single-feature changes")
    options = parser.parse_args()
    draw(options.count, options.pairs) if options.what == "draw" else score()


if __name__ == "__main__":
    main()
