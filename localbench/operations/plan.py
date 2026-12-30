"""Preparation entry point: download, verify and describe both suites."""

from __future__ import annotations

import hashlib
from pathlib import Path

from . import datasets, inventory, part12

EXPECTED_OPERATIONS_CASES = 89
EXPECTED_OPERATIONS_REQUESTS = 121
EXPECTED_INVENTORY_CASES = 12
EXPECTED_INVENTORY_SHIFTS = 3
EXPECTED_INVENTORY_STEPS = 12


def prepare(data: Path) -> dict:
    """Fetch and verify both pinned Niceley archives under ``data``.

    Returns a JSON-serializable plan describing the archives, the scored case
    counts and the pinned log trims.  No model is contacted.
    """
    data = Path(data).expanduser()
    archives = {}
    roots = {}
    for name in ("part-12", "inventory-12"):
        root = datasets.ensure(name, data)
        roots[name] = root
        spec = datasets.PINNED[name]
        archive = data / f"{name}.zip"
        archives[name] = {
            "url": spec["url"],
            "sha256": spec["sha256"],
            "archive_bytes": archive.stat().st_size if archive.is_file() else None,
        }

    questions = datasets.read_json(roots["part-12"] / "questions.json")
    task = datasets.read_json(roots["inventory-12"] / "task.json")
    official_questions = (
        datasets.sha256_file(roots["part-12"] / "questions.json")
        == datasets.OFFICIAL_QUESTIONS_SHA256
    )
    official_inventory = (
        datasets.sha256_file(roots["inventory-12"] / "task.json")
        == datasets.OFFICIAL_TASK_SHA256
    )

    ops_cases = part12.tasks(questions)
    ops_requests = part12.request_keys(questions)
    trims = {}
    for key in part12.TRIM_KEYS:
        if key not in questions:
            continue
        text = part12.trimmed_prompt(questions, key)["messages"][0]["content"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        if official_questions and digest != part12.TRIM_SHA256[key]:
            raise ValueError(f"{key} trimmed prompt digest {digest} != {part12.TRIM_SHA256[key]}")
        trims[key] = {
            "step": part12.TRIM_STEPS[key],
            "lines": len(text.splitlines()),
            "chars": len(text),
            "sha256": digest,
        }

    blocks = inventory.shifts(task)
    if official_questions:
        if len(ops_cases) != EXPECTED_OPERATIONS_CASES:
            raise ValueError(f"expected {EXPECTED_OPERATIONS_CASES} operations cases, found {len(ops_cases)}")
        if len(ops_requests) != EXPECTED_OPERATIONS_REQUESTS:
            raise ValueError(f"expected {EXPECTED_OPERATIONS_REQUESTS} operations requests, found {len(ops_requests)}")
    if official_inventory:
        if len(blocks) != EXPECTED_INVENTORY_SHIFTS:
            raise ValueError(f"expected {EXPECTED_INVENTORY_SHIFTS} inventory shifts, found {len(blocks)}")
        if len(task["rows"]) != EXPECTED_INVENTORY_STEPS:
            raise ValueError(f"expected {EXPECTED_INVENTORY_STEPS} inventory steps, found {len(task['rows'])}")
        if len(task["rows"]) != EXPECTED_INVENTORY_CASES:
            raise ValueError(f"expected {EXPECTED_INVENTORY_CASES} inventory cases, found {len(task['rows'])}")

    return {
        "data": str(data),
        "archives": archives,
        "suites": {
            "operations": {
                "source": "part-12",
                "cases": len(ops_cases),
                "requests": len(ops_requests),
                "groups": list(part12.groups(questions)),
            },
            "inventory": {
                "source": "inventory-12",
                "cases": len(task["rows"]),
                "shifts": len(blocks),
                "steps": len(task["rows"]),
                "steps_per_shift": inventory.STEPS_PER_SHIFT,
            },
        },
        "trims": trims,
        "expected": {
            "operations_cases": EXPECTED_OPERATIONS_CASES,
            "operations_requests": EXPECTED_OPERATIONS_REQUESTS,
            "inventory_cases": EXPECTED_INVENTORY_CASES,
            "inventory_shifts": EXPECTED_INVENTORY_SHIFTS,
            "inventory_steps": EXPECTED_INVENTORY_STEPS,
        },
        "settings": {
            "temperature": part12.TEMPERATURE,
            "seed": part12.SEED,
            "operations_max_tokens": part12.DEFAULT_MAX_TOKENS,
            "long3_max_tokens": part12.LONG3_MAX_TOKENS,
            "inventory_max_tokens": inventory.MAX_TOKENS,
        },
    }
