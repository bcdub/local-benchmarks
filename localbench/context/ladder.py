"""Portable RULER ladder suite (niah_single_1 and vt, sizes 8..256)."""
from __future__ import annotations

from . import fixtures
from .fixtures import LIMIT, TEMPLATE

DEFAULT_SIZES = fixtures.SIZES


def _tokenizer(cfg):
    spec = getattr(cfg, "tokenizer", None)
    if not spec:
        return None
    try:
        return fixtures.load_tokenizer(str(spec))
    except ImportError as exc:
        raise RuntimeError("cfg.tokenizer requires the pinned 'tokenizers' package") from exc


def _request(cfg, prompt: str) -> dict:
    payload = dict(
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=LIMIT,
        stream=True,
        stream_options={"include_usage": True},
    )
    return cfg.chat(payload)


def _result(case: dict, rec: dict, meta: dict, answer: str) -> dict:
    g = fixtures.grade(case, answer)
    usage = rec.get("usage") or {}
    actual = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    out = dict(
        passed=bool(g["passed"]),
        correct=int(bool(g["passed"])),
        total=1,
        recall=float(g["recall"]),
        suite=case["suite"],
        task=case["task"],
        size=case["size"],
        target=case["target"],
        expected=case["target"],
        answer=answer[:400],
        finish=rec.get("finish"),
        usage=usage,
        first=rec.get("first"),
        visible=rec.get("visible"),
        elapsed=rec.get("elapsed"),
        reason_chars=rec.get("reason_chars"),
        stream_tps=rec.get("stream_tps"),
        **meta,
    )
    if actual is not None:
        out["prompt_tokens"] = actual
        out["prompt_tokens_ok"] = bool(actual <= meta["prompt_cap"])
    return out


def jobs(suite, cfg):
    if suite != "ladder":
        raise ValueError(f"ladder suite cannot handle {suite!r}")
    tok = _tokenizer(cfg)
    context = int(getattr(cfg, "context", 65536))
    for case in fixtures.load_ladder(cfg.data):
        if case["size"] * 1024 > context:
            continue

        def run(case=case):
            fitted, meta = fixtures.fit_case(case, tok)
            rec = _request(cfg, fitted["prompt"])
            answer = rec.get("answer", "") or ""
            return _result(fitted, rec, meta, answer)

        yield case["id"], run
