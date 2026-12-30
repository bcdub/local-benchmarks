"""Offline academic suites: GPQA Diamond (physics), AIME 2025, IFEval.

Cases are read from the directory prepared by :func:`localbench.knowledge.prepare`.
Grading is local and deterministic: GPQA/AIME use the pinned answer regexes;
IFEval calls the vendored Google Research strict checker in-process with the
pinned punkt data, re-seeding both ``random`` and ``langdetect`` per case.
"""
from __future__ import annotations

import csv
import json
import random
import re
import threading
from itertools import islice
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GPQA = "gpqa_diamond_physics"
DEFAULT_N = 10

_lock = threading.Lock()


def _physics(root: Path):
    with (root / "gpqa_diamond.csv").open(encoding="utf8", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            if row["High-level domain"] != "Physics":
                continue
            choices = [row["Correct Answer"]] + [row[f"Incorrect Answer {j}"] for j in range(1, 4)]
            order = list(range(4))
            random.Random(f"gpqa-v1-{i}").shuffle(order)
            options = "\n".join(f"{k}. {choices[j].strip()}" for k, j in zip("ABCD", order))
            prompt = (
                row["Question"].strip()
                + "\n\n"
                + options
                + "\nEnd with a line of the form Answer: X where X is A, B, C or D."
            )
            yield dict(id=f"gpqa_p_{i:03}", suite=GPQA, prompt=prompt,
                       target="ABCD"[order.index(0)])


def _records(root: Path, name: str):
    with (root / name).open(encoding="utf8") as f:
        yield from map(json.loads, f)


def _zip_strict(*iterables):
    rows = [list(it) for it in iterables]
    if len({len(row) for row in rows}) != 1:
        raise ValueError("AIME 2025 I and II must have the same number of rows")
    return zip(*rows)


def _aime(root: Path):
    exams = [_records(root, f"aime2025-{part}.jsonl") for part in ("I", "II")]
    for i, pair in enumerate(_zip_strict(*exams), 1):
        for part, row in enumerate(pair, 1):
            prompt = (
                row["question"]
                + "\nEnd with a line of the form Answer: N where N is an integer from 0 to 999."
            )
            target = int(row["answer"].removesuffix(r"^\circ"))
            yield dict(id=f"aime25_{part}_{i:02}", suite="aime2025", prompt=prompt,
                       target=target)


def cases(data: Path, n: int = DEFAULT_N):
    """Yield the 10 GPQA physics, 10 AIME, and 10 IFEval cases."""
    root = Path(data)
    yield from islice(_physics(root), n)
    yield from islice(_aime(root), n)
    for row in islice(_records(root, "input_data.jsonl"), n):
        row = dict(row)
        yield dict(id=f"ifeval_{row['key']}", suite="ifeval",
                   prompt=row.pop("prompt"), target=row)


def _strict(case, answer):
    """Run the vendored strict IFEval checker deterministically in-process."""
    # Imported lazily so GPQA/AIME grading works without IFEval's third-party deps.
    import nltk
    import langdetect
    from .instruction_following_eval import evaluation_lib as ev

    nltk_path = str(ROOT / "instruction_following_eval" / "nltk_data")
    if nltk_path not in nltk.data.path:
        nltk.data.path.insert(0, nltk_path)

    with _lock:
        langdetect.DetectorFactory.seed = 0
        state = random.getstate()
        try:
            random.seed(0)
            example = ev.InputExample(prompt=case["prompt"], **case["target"])
            out = ev.test_instruction_following_strict(example, {example.prompt: answer})
        finally:
            random.setstate(state)
    return {
        "passed": bool(out.follow_all_instructions),
        "follow_all_instructions": bool(out.follow_all_instructions),
        "follow_instruction_list": [bool(x) for x in out.follow_instruction_list],
    }


def grade(case, answer):
    if case["suite"] == "ifeval":
        return _strict(case, answer)
    line = (answer or "").strip().split("\n")[-1].strip()
    line = re.sub(r"^(?:final +)?answer\s*:\s*", "", line, flags=re.I)
    if case["suite"] == "aime2025":
        m = re.fullmatch(r"(?:([0-9]{1,3})|\\boxed\{([0-9]{1,3})\})\.?", line)
        return {"passed": bool(m and int(m[1] or m[2]) == case["target"])}
    m = re.fullmatch(r"([A-D])\.?", line, re.I)
    return {"passed": bool(m and m[1].upper() == case["target"])}
