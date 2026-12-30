"""Local-89 (Niceley part-12) prompt handling, grading and job definitions."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from . import datasets

QUIZ_GROUPS = frozenset(("Applied reasoning", "Programming"))
TOOL_GROUPS = frozenset(("Forced call", "Tool selection", "Additional UTC calls"))
TRIM_KEYS = ("long1", "long2", "long3")

# The two long Recall logs exceed the 65,536 token context window.  The ported
# run shortened only filler lines, keeping the first and last line, every
# RECORD line and every 1-in-step block.  The resulting line counts are pinned
# here so the exact same prompts are rebuilt without a tokenizer.
TRIM_STEPS = {"long1": 1, "long2": 54, "long3": 55}
TRIM_LINES = {"long1": 255, "long2": 989, "long3": 1841}
TRIM_SHA256 = {
    "long1": "e29958494e6ab37002f4605643142a505552d342be4cd69b9c7160ad503b93e7",
    "long2": "213328bdc99539c98db765018d0a7fc4167064ab6dc3feeb6dd9453f5de879a5",
    "long3": "07130872e71f70759d25fadc50645310a364e97fd189835c037b78f39ae584cf",
}

DEFAULT_MAX_TOKENS = 16384
LONG3_MAX_TOKENS = 3100
TEMPERATURE = 0
SEED = 42
CALL_ID_PLACEHOLDER = "__REPLY_CALL_ID__"


# ---------------------------------------------------------------------------
# Dataset helpers


def load_questions(data: Path) -> dict:
    return datasets.load_questions(data)


def tasks(questions: dict) -> list[str]:
    """Scored task keys: skip follow-ups and the second quiz order."""
    return [
        key
        for key, question in questions.items()
        if not question.get("requires")
        and not (question["group"] in QUIZ_GROUPS and key.endswith("b"))
    ]


def groups(questions: dict) -> dict:
    return dict.fromkeys(questions[key]["group"] for key in tasks(questions))


def pair(questions: dict, key: str) -> list[str]:
    """All request keys needed for one scored task."""
    question = questions[key]
    if question["group"] in QUIZ_GROUPS:
        return [key, key[:-1] + "b"]
    if key.startswith("call"):
        return [key, "follow" + key[4:]]
    return [key]


def request_keys(questions: dict) -> list[str]:
    seen = {}
    for key in tasks(questions):
        for member in pair(questions, key):
            seen[member] = None
    return list(seen)


# ---------------------------------------------------------------------------
# Prompt reconstruction


def trim_prompt_text(text: str, step: int) -> str:
    lines = text.splitlines(True)
    kept = [
        line
        for index, line in enumerate(lines)
        if index in (0, len(lines) - 1)
        or "RECORD " in line
        or index % 100 < 101 - step
    ]
    return "".join(kept)


def trimmed_prompt(questions: dict, key: str) -> dict:
    """Deep copy of a question prompt with the pinned log trim applied."""
    prompt = copy.deepcopy(questions[key]["prompt"])
    if key in TRIM_STEPS:
        message = prompt["messages"][0]
        text = trim_prompt_text(message["content"], TRIM_STEPS[key])
        count = len(text.splitlines())
        if count != TRIM_LINES[key]:
            raise ValueError(
                f"{key} trimmed prompt has {count} lines, expected {TRIM_LINES[key]}"
            )
        message["content"] = text
    return prompt


def _replace_call_id(prompt: dict, call_id: str) -> dict:
    escaped = json.dumps(call_id)[1:-1]
    return json.loads(json.dumps(prompt).replace(CALL_ID_PLACEHOLDER, escaped))


# ---------------------------------------------------------------------------
# Grading


def _unique_pairs(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate JSON object key: {name!r}")
        result[name] = value
    return result


def same(text: str, expected) -> bool:
    """Structural JSON equality: key order ignored, duplicate keys rejected."""
    return json.dumps(json.loads(text, object_pairs_hook=_unique_pairs), sort_keys=True) == json.dumps(
        expected, sort_keys=True
    )


def invok(text: str, expected) -> bool:
    """Inventory reply validity: ASCII, at most 1024 characters, same JSON."""
    if not isinstance(text, str) or not text.isascii() or len(text) > 1024:
        return False
    try:
        return same(text, expected)
    except (ValueError, TypeError):
        return False


def tool_call_view(call) -> dict:
    """Normalize an OpenAI tool call (or the ported flat shape) for grading."""
    if not isinstance(call, dict):
        return {"id": None, "name": "", "arguments": "", "has_id": False}
    function = call.get("function") if isinstance(call.get("function"), dict) else None
    if function is not None:
        name = function.get("name") or ""
        arguments = function.get("arguments")
        has_id = bool(call.get("id"))
    else:
        name = call.get("name") or ""
        arguments = call.get("arguments")
        has_id = bool(call.get("has_id") or call.get("id"))
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments, sort_keys=True) if arguments is not None else ""
    return {"id": call.get("id"), "name": name, "arguments": arguments, "has_id": has_id}


def normalize_response(response) -> dict:
    if not isinstance(response, dict):
        response = {}
    answer = response.get("answer")
    if answer is None:
        answer = response.get("content")
    if answer is None:
        answer = ""
    calls = response.get("tool_calls") or []
    finish = response.get("finish")
    if finish is None:
        finish = response.get("finish_reason")
    return {
        "answer": answer if isinstance(answer, str) else str(answer),
        "tool_calls": list(calls),
        "finish": finish,
        "usage": response.get("usage") or {},
        "first": response.get("first"),
        "visible": response.get("visible"),
        "elapsed": response.get("elapsed"),
        "reason_chars": response.get("reason_chars"),
        "stream_tps": response.get("stream_tps"),
        "error": response.get("error"),
    }


def grade(questions: dict, key: str, response) -> tuple[bool, bool]:
    """Return ``(strict_pass, format_relaxed_pass)`` for one reply."""
    question = questions[key]
    group = question["group"]
    goal = question["expected"]
    reply = normalize_response(response)
    text = reply["answer"].strip()
    calls = [tool_call_view(call) for call in reply["tool_calls"]]
    stop = reply["finish"]

    if stop not in ("stop", "tool_calls"):
        return False, False

    if group in TOOL_GROUPS:
        if len(calls) != 1:
            return False, False
        call = calls[0]
        ok = call["name"] == goal["name"] and same(call["arguments"], goal["arguments"])
        strict = bool(ok and not text and stop == "tool_calls" and call["has_id"])
        return strict, bool(ok)

    if group in QUIZ_GROUPS:
        strict = text == goal
        relaxed = text.strip(" *`.") == goal
    elif group == "Title":
        strict = (
            1 <= len(text.split()) <= 8
            and not any(char in text for char in '\n"`#*')
            and any(word in text.lower() for word in goal)
        )
        relaxed = strict
    else:
        try:
            strict = relaxed = same(text, goal)
        except (ValueError, TypeError):
            strict = False
            stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
            try:
                relaxed = same(stripped, goal)
            except (ValueError, TypeError):
                relaxed = False

    return bool(strict and not calls), bool(relaxed and not calls)


def evaluate(questions: dict, key: str, responses: dict) -> tuple[bool, bool]:
    try:
        results = [grade(questions, member, responses[member]) for member in pair(questions, key)]
    except (KeyError, ValueError, TypeError):
        return False, False
    return all(strict for strict, _ in results), all(relaxed for _, relaxed in results)


def totals(scores, seconds: float) -> dict:
    passed = sum(strict for strict, _ in scores)
    return {
        "tasks": len(scores),
        "strict": passed,
        "format_relaxed": sum(relaxed for _, relaxed in scores),
        "total_s": seconds,
        "seconds_per_correct": seconds / passed if passed else None,
    }


# ---------------------------------------------------------------------------
# Jobs


def _request(cfg, key: str, prompt: dict) -> dict:
    payload = dict(prompt)
    payload.pop("id_slot", None)
    payload["temperature"] = TEMPERATURE
    payload["seed"] = SEED
    payload["max_tokens"] = LONG3_MAX_TOKENS if key == "long3" else DEFAULT_MAX_TOKENS
    try:
        response = cfg.chat(payload)
    except Exception as exc:  # one failed request must not abort the suite
        response = {
            "answer": "",
            "finish": "error",
            "tool_calls": [],
            "error": str(exc)[:240],
        }
    return normalize_response(response)


def _call_id(response: dict) -> str:
    for call in response.get("tool_calls") or []:
        view = tool_call_view(call)
        if view["has_id"] and view["id"]:
            return str(view["id"])
    return "missing-call"


def _run_case(questions: dict, key: str, cfg) -> dict:
    rows: dict = {}
    members = []
    keys = pair(questions, key)
    for member in keys:
        prompt = trimmed_prompt(questions, member)
        if questions[member].get("requires"):
            prompt = _replace_call_id(prompt, _call_id(rows[questions[member]["requires"]]))
        response = _request(cfg, member, prompt)
        rows[member] = response
        strict, relaxed = grade(questions, member, response)
        members.append(
            {
                "key": member,
                "response": response,
                "strict": strict,
                "format_relaxed": relaxed,
            }
        )
    passed = all(item["strict"] for item in members)
    relaxed = all(item["format_relaxed"] for item in members)
    result = {
        "passed": passed,
        "details": {
            "suite": "operations",
            "case": key,
            "group": questions[key]["group"],
            "members": members,
            "strict": passed,
            "format_relaxed": relaxed,
        },
    }
    if len(keys) > 1:
        result["correct"] = sum(1 for item in members if item["strict"])
        result["total"] = len(keys)
    return result


def iter_jobs(questions: dict, cfg):
    for group in groups(questions):
        for key in tasks(questions):
            if questions[key]["group"] != group:
                continue

            def make(key=key):
                cache = {}

                def run():
                    if "result" not in cache:
                        cache["result"] = _run_case(questions, key, cfg)
                    return cache["result"]

                return run

            yield key, make()
