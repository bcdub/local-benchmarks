"""BFCL simple subset plus deterministic multi-turn tool simulations.

BFCL source: gorilla-llm/Berkeley-Function-Calling-Leaderboard at pinned revision
61fc0608cfd831fcfbbaa676ebdfef0ed963eeda (Apache-2.0).  The 10 selected simple
records are joined by id to possible_answer/BFCL_v3_simple.json.  Schema
conversion is OpenAI-only; grading is the local argument checker, not official
BFCL leaderboard scoring.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import simulation
from .simulation import strict_object as _strict_object

BFCL_IDS = (
    "simple_0", "simple_1", "simple_2", "simple_5", "simple_7",
    "simple_13", "simple_15", "simple_4", "simple_18", "simple_19",
)


def _jsonl(path: Path):
    with path.open(encoding="utf-8") as f:
        return {row["id"]: row for row in (json.loads(line) for line in f if line.strip())}


def _bfcl(data: Path):
    root = Path(data)
    questions = _jsonl(root / "BFCL_v3_simple.json")
    answers = _jsonl(root / "BFCL_v3_simple_answer.json")
    for rid in BFCL_IDS:
        record = questions[rid]
        record["ground_truth"] = answers[rid]["ground_truth"]
        function = record["function"][0]
        name = function["name"]
        function["name"] = name.replace(".", "_")
        schema = function["parameters"]
        schema["type"] = "object"
        for field in schema["properties"].values():
            if field.get("items") == {"type": "float"}:
                field["items"]["type"] = "number"
        yield {
            "id": "bfcl_" + record["id"],
            "suite": "bfcl",
            "prompt": record["question"][0][0]["content"],
            "tools": [{"type": "function", "function": function}],
            "target": record["ground_truth"][0][name],
        }


def cases(data: Path):
    yield from _bfcl(data)
    yield from simulation.cases()


def interact(case, ask):
    if case["suite"] == "agent_sim":
        return simulation.interact(case, ask)
    response = ask([{"role": "user", "content": case["prompt"]}], tools=case["tools"])
    raw = response.get("tool_calls") or []
    if not isinstance(raw, list) or len(raw) != 1:
        return "[]"
    try:
        fn = raw[0]["function"]
        args = fn["arguments"]
        if isinstance(args, str):
            args = json.loads(args, object_pairs_hook=_strict_object)
        return json.dumps([dict(name=fn["name"], arguments=args)], allow_nan=False)
    except (TypeError, KeyError, ValueError, RecursionError):
        return "[]"


def _correct_call(case, call):
    fn = case["tools"][0]["function"]
    params = fn["parameters"]
    args = call["arguments"]
    if call["name"] != fn["name"] or not args.keys() <= case["target"].keys():
        return False
    for key, allowed in case["target"].items():
        if key not in args:
            # BFCL uses an empty string as an omission marker, not a literal value.
            if key in params["required"] or "" not in allowed:
                return False
            continue
        value = args[key]
        kind = params["properties"][key]["type"]
        if type(value) is not {"integer": int, "string": str, "array": list}[kind]:
            return False
        if kind == "array" and any(type(n) not in (int, float) for n in value):
            return False
        if value == "" or value not in allowed:
            return False
    return True


def grade(case, answer):
    try:
        trace = json.loads(answer, object_pairs_hook=_strict_object)
    except (ValueError, TypeError, RecursionError):
        return {"passed": False}
    if not isinstance(trace, list) or not all(
        isinstance(cmd, dict) and set(cmd) == {"name", "arguments"}
        and isinstance(cmd["name"], str) and isinstance(cmd["arguments"], dict)
        for cmd in trace
    ):
        return {"passed": False}
    if case["suite"] == "agent_sim":
        return {"passed": simulation.replay(case, trace)}
    return {"passed": len(trace) == 1 and _correct_call(case, trace[0])}
