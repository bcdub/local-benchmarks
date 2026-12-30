"""Coding suite grading: LiveCodeBench (WASI execution) and SWE localization."""

from __future__ import annotations

import re
from pathlib import Path

from . import wasi

MAX_ANSWER = 32768
MEMORY = 128 << 20
FUEL = 2_000_000_000
STDOUT_LIMIT = 65536

_FENCE = re.compile(r"```(?:python3?|py)?[ \t]*\r?\n(.*?)```", re.S | re.I)


def valid_answer(answer) -> bool:
    return (
        isinstance(answer, str)
        and 0 < len(answer) <= MAX_ANSWER
        and "\0" not in answer
    )


def extract_code(answer: str) -> str:
    block = _FENCE.search(answer)
    return block.group(1) if block else answer


def grade_swe(case: dict, answer) -> dict:
    if not valid_answer(answer):
        return dict(passed=False, details="invalid answer")
    ok = answer.strip() == case["target"]["path"]
    return dict(passed=ok, details="exact path @1")


def grade_lcb(case: dict, answer, root: Path) -> dict:
    if not valid_answer(answer):
        return dict(passed=False, details="invalid answer")
    code = extract_code(answer)
    tests = case["target"]["tests"]
    total = len(tests)
    for i, pair in enumerate(tests):
        data, expected = pair[0], pair[1]
        result = wasi.execute(
            root,
            code,
            stdin=data,
            memory=MEMORY,
            fuel=FUEL,
            stdout_limit=STDOUT_LIMIT,
            capture_stderr=False,
        )
        if result["infrastructure"]:
            return dict(
                passed=None,
                details=dict(
                    reason=result["reason"] or "WASI infrastructure error",
                    infrastructure=True,
                    correct=i,
                    total=total,
                ),
            )
        error = result["reason"]
        if error is None:
            if result["truncated"]:
                error = "output limit"
            elif result["stdout"].split() != expected.encode("utf8").split():
                error = "wrong answer"
        if error:
            return dict(
                passed=False,
                details=dict(reason=error, correct=i, total=total),
            )
    return dict(passed=True, details=dict(correct=total, total=total))


def grade(case: dict, answer, root: Path | None = None) -> dict:
    suite = case.get("suite")
    if suite == "swebench_verified_localization":
        return grade_swe(case, answer)
    if suite == "livecodebench":
        if root is None:
            root = wasi.runtime_root()
        return grade_lcb(case, answer, root)
    return dict(passed=False, details="unsupported suite")
