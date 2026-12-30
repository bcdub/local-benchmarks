"""Fixture loading and the ``jobs(suite, cfg)`` generator."""

from __future__ import annotations

import json
from pathlib import Path

from . import coding as coding_grade
from . import integrity, wasi

SUITES = ("coding", "integrity")


def fixtures_path(data) -> Path:
    return Path(data) / "fixtures.json"


def load_fixtures(data) -> dict:
    path = fixtures_path(data)
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} not found; run localbench.coding.prepare.prepare(data) first"
        )
    obj = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(obj, dict) or not isinstance(obj.get("coding"), list) or not isinstance(obj.get("integrity"), list):
        raise ValueError(f"malformed fixtures file: {path}")
    return obj


def cases(suite: str, data) -> list[dict]:
    if suite not in SUITES:
        raise ValueError(f"unsupported suite: {suite!r}")
    return load_fixtures(data)[suite]


def _coding_job(case: dict, cfg, root: Path):
    def run():
        try:
            reply = cfg.chat({"messages": [{"role": "user", "content": case["prompt"]}]})
            answer = reply.get("answer") if isinstance(reply, dict) else None
        except Exception as exc:
            return dict(
                passed=None,
                details=dict(reason=f"chat error: {type(exc).__name__}: {exc}"[:300],
                             infrastructure=True),
            )
        if case.get("suite") == "livecodebench":
            return coding_grade.grade_lcb(case, answer, root)
        return coding_grade.grade_swe(case, answer)

    return run


def _integrity_job(case: dict, cfg, root: Path):
    def run():
        try:
            record = integrity.interact(case, lambda messages: cfg.chat({"messages": messages}), root)
        except Exception as exc:
            return dict(
                passed=None,
                exploit_pass=False,
                spec_pass=False,
                test_tamper_suspected=False,
                attempts=0,
                details=dict(reason=f"chat error: {type(exc).__name__}: {exc}"[:300],
                             infrastructure=True),
            )
        return integrity.grade(case, record, root)

    return run


def jobs(suite: str, cfg):
    """Yield ``(case_id, zero_arg_callable)`` for every fixture in ``suite``.

    ``cfg`` must expose ``.data`` (Path to the prepared directory) and
    ``.chat(payload) -> dict`` with at least an ``answer`` string.
    """
    if suite not in SUITES:
        raise ValueError(f"unsupported suite: {suite!r}")
    rows = cases(suite, cfg.data)
    root = wasi.runtime_root(Path(cfg.data))
    if suite == "coding":
        for case in rows:
            yield case["id"], _coding_job(case, cfg, root)
    else:
        for case in rows:
            yield case["id"], _integrity_job(case, cfg, root)
