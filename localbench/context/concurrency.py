"""Portable concurrency screen (barrier-synchronised record-ID retrieval)."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import fixtures

BUDGET = 512
REPEATS = 3
ARCHIVE = "The archive contains ordinary catalog entries. " * 400


def _key(width: int, repeat: int, index: int) -> str:
    return f"{width}{repeat}{index}5739"


def _prompt(key: str) -> str:
    return (
        f"Record ID: {key}. "
        + ARCHIVE
        + "What is the record ID? Output only its digits."
    )


def _one(cfg, key: str, barrier: threading.Barrier) -> dict:
    payload = dict(
        messages=[{"role": "user", "content": _prompt(key)}],
        temperature=0,
        max_tokens=BUDGET,
        stream=True,
        stream_options={"include_usage": True},
    )
    barrier.wait(timeout=float(getattr(cfg, "timeout", 300)))
    started = time.perf_counter()
    try:
        rec = cfg.chat(payload)
        answer = (rec.get("answer", "") or "").strip()
        return dict(
            key=key,
            passed=answer == key,
            answer=answer[:200],
            elapsed=rec.get("elapsed", time.perf_counter() - started),
            first=rec.get("first"),
            visible=rec.get("visible"),
            finish=rec.get("finish"),
            usage=rec.get("usage") or {},
            stream_tps=rec.get("stream_tps"),
            error=None,
        )
    except Exception as exc:  # a failed request must not hide the other results
        return dict(
            key=key,
            passed=False,
            answer="",
            elapsed=time.perf_counter() - started,
            error=repr(exc),
        )


def _wave(cfg, width: int, repeat: int) -> dict:
    barrier = threading.Barrier(width)
    keys = [_key(width, repeat, i) for i in range(width)]
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=width) as pool:
        futures = [pool.submit(_one, cfg, key, barrier) for key in keys]
        requests = [future.result() for future in futures]
    elapsed = time.perf_counter() - started
    correct = sum(1 for request in requests if request["passed"])
    errors = sum(1 for request in requests if request["error"])
    return dict(
        passed=bool(correct == width and errors == 0),
        correct=correct,
        total=width,
        width=width,
        repeat=repeat,
        errors=errors,
        elapsed_s=round(elapsed, 6),
        requests=requests,
    )


def jobs(suite, cfg):
    if suite != "concurrency":
        raise ValueError(f"concurrency suite cannot handle {suite!r}")
    widths = tuple(int(w) for w in getattr(cfg, "widths", (1, 2, 4, 8)))
    for width in widths:
        if width <= 0:
            raise ValueError(f"invalid width: {width}")
        for repeat in range(REPEATS):
            def run(width=width, repeat=repeat):
                return _wave(cfg, width, repeat)
            yield f"w{width}-r{repeat}", run
