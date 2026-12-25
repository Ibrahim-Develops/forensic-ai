"""Precision and recall of the NLP extractor, per attribute (TC-NLP-01, SRS 6.3).

    python evaluation/evaluate_extraction.py                        the 50 labelled samples
    python evaluation/evaluate_extraction.py heldout_descriptions   the held-out samples
    python evaluation/evaluate_extraction.py --errors               also list every mistake

Every value counts separately: for "broad flat nose" with labels [broad, flat] there are
two values to find. A wrong value counts against precision (it was reported but is not
true) and against recall (the true value was not reported).
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.nlp.extractor import extract  # noqa: E402
from app.nlp.schema import FEATURES, describe_mark  # noqa: E402


def as_values(value) -> set[str]:
    if value in (None, []):
        return set()
    if isinstance(value, list):
        return {describe_mark(v) if isinstance(v, dict) else v for v in value}
    return {value}


def evaluate(name: str = "labelled_descriptions") -> dict:
    samples = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
    counts = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    errors, slowest, perfect = [], 0.0, 0
    extract("warm up")  # load the language model before timing
    for sample in samples:
        started = time.perf_counter()
        got = extract(sample["text"]).attributes
        slowest = max(slowest, time.perf_counter() - started)
        clean = True
        for feature in FEATURES:
            want = as_values(sample["labels"].get(feature.key))
            have = as_values(got.get(feature.key))
            c = counts[feature.key]
            c["tp"] += len(want & have)
            c["fp"] += len(have - want)
            c["fn"] += len(want - have)
            if want != have:
                clean = False
                errors.append((sample["id"], feature.key, sorted(want), sorted(have), sample["text"]))
        perfect += clean
    total = {k: sum(c[k] for c in counts.values()) for k in ("tp", "fp", "fn")}
    return {"samples": len(samples), "perfect": perfect, "counts": dict(counts), "total": total,
            "errors": errors, "slowest_ms": slowest * 1000}


def scores(c: dict) -> tuple[float, float, float]:
    precision = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else float("nan")
    recall = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else float("nan")
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def main() -> None:
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or ["labelled_descriptions"]
    for name in names:
        r = evaluate(name)
        print(f"\n{name}: {r['samples']} descriptions")
        print(f"{'attribute':<14}{'labels':>7}{'precision':>11}{'recall':>9}{'F1':>7}")
        for feature in FEATURES:
            c = r["counts"][feature.key]
            p, rec, f1 = scores(c)
            print(f"{feature.key:<14}{c['tp'] + c['fn']:>7}{p:>11.2f}{rec:>9.2f}{f1:>7.2f}")
        p, rec, f1 = scores(r["total"])
        print(f"{'ALL':<14}{r['total']['tp'] + r['total']['fn']:>7}{p:>11.3f}{rec:>9.3f}{f1:>7.3f}")
        print(f"descriptions with every attribute right: {r['perfect']} of {r['samples']}")
        print(f"slowest extraction: {r['slowest_ms']:.0f} ms (NFR-PERF-02 allows 2000 ms)")
        if "--errors" in sys.argv:
            for sample_id, key, want, have, text in r["errors"]:
                print(f"\n  #{sample_id} {key}: expected {want}, got {have}\n     {text}")


if __name__ == "__main__":
    main()
