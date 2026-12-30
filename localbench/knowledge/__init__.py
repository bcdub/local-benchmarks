"""Portable LocalBench knowledge suite: 64 cases (61 automatic, 3 manual).

Public API
----------
``prepare(data)``
    Download and SHA-256 verify the pinned public datasets under ``data``.

``jobs(suite, cfg)``
    Yield ``(case_id, zero_arg_callable)`` pairs for ``suite`` (``knowledge``,
    or the group aliases ``academics``, ``agents``, ``rudy``).  Each callable
    sends its requests through ``cfg.chat`` and returns ``{"passed": bool|None,
    "manual": bool, "details": {...}}``.  Manual Rudy code items return
    ``passed=None`` and must not be counted as completed.

Groups: academics (GPQA Diamond physics, AIME 2025, IFEval), agents (BFCL v3
simple subset + deterministic tool simulations), rudy (Rudy battery v2 plus
six BBH multistep smoke items).
"""
from __future__ import annotations

from pathlib import Path

from . import academics, agents, rudy
from ._data import prepare

SUITES = ("knowledge",)
GROUPS = ("academics", "agents", "rudy")
ALIASES = {
    "knowledge": GROUPS,
    "academics": ("academics",),
    "agents": ("agents",),
    "rudy": ("rudy",),
}

MAX_TOKENS = 8192
SEED = 42


def _root(cfg) -> Path:
    base = Path(cfg.data)
    prepared = base / "knowledge"
    if (prepared / "CASES-v2.json").is_file():
        return prepared
    if (base / "CASES-v2.json").is_file():
        return base
    raise FileNotFoundError(f"knowledge data not prepared under {base}; run prepare(cfg.data)")


def _group_cases(group: str, root: Path):
    if group == "academics":
        yield from academics.cases(root)
    elif group == "agents":
        yield from agents.cases(root)
    elif group == "rudy":
        yield from rudy.cases(root)
    else:
        raise ValueError(group)


def _ask(cfg, transcript):
    def ask(messages, tools=None):
        payload = {
            "messages": messages,
            "temperature": 0,
            "seed": SEED,
            "max_tokens": MAX_TOKENS,
        }
        if tools is not None:
            payload["tools"] = tools
        response = cfg.chat(payload)
        response = dict(response or {})
        response.setdefault("answer", "")
        response.setdefault("tool_calls", [])
        transcript.append({
            "answer": response.get("answer", ""),
            "tool_calls": response.get("tool_calls") or [],
            "finish": response.get("finish"),
            "usage": response.get("usage") or {},
            "first": response.get("first"),
            "visible": response.get("visible"),
            "elapsed": response.get("elapsed"),
            "reason_chars": response.get("reason_chars"),
            "stream_tps": response.get("stream_tps"),
        })
        return response
    return ask


def _job(group: str, case: dict, cfg):
    transcript = []
    ask = _ask(cfg, transcript)
    if group == "agents":
        answer = agents.interact(case, ask)
        grade = agents.grade(case, answer)
    elif group == "rudy":
        messages = [
            {"role": "system", "content": rudy.SYSTEM},
            {"role": "user", "content": case["prompt"]},
        ]
        answer = ask(messages).get("answer", "")
        grade = rudy.grade(case, answer)
    else:
        answer = ask([{"role": "user", "content": case["prompt"]}]).get("answer", "")
        grade = academics.grade(case, answer)

    passed = grade.get("passed")
    manual = passed is None
    details = {
        "suite": case.get("suite"),
        "case": case["id"],
        "group": group,
        "answer": answer,
        "grade": grade,
        "responses": transcript,
    }
    if manual:
        details["manual_review"] = grade.get("manual_review")
        details["rubric"] = grade.get("rubric")
        details["score"] = grade.get("score")
    return {"passed": passed, "manual": manual, "details": details}


def jobs(suite, cfg):
    """Yield ``(case_id, zero_arg_callable)`` for every knowledge case."""
    groups = ALIASES.get(suite)
    if groups is None:
        raise ValueError(f"unknown suite {suite!r}; expected one of {sorted(ALIASES)}")
    root = _root(cfg)
    seen = set()
    for group in groups:
        for case in _group_cases(group, root):
            cid = case["id"]
            if cid in seen:
                raise ValueError(f"duplicate case id {cid}")
            seen.add(cid)
            yield cid, (lambda case=case, group=group: _job(group, case, cfg))


__all__ = ["prepare", "jobs", "SUITES", "GROUPS"]
