"""Portable context suites: RULER ladder, concurrency screen and depth waves."""
from __future__ import annotations

from pathlib import Path

from . import concurrency, depth, fixtures, ladder

SUITES = ("ladder", "concurrency", "depth")


def prepare(data: Path) -> dict:
    """Materialise pinned, generated fixtures under ``Path(data)/context``."""
    return fixtures.prepare(Path(data))


def jobs(suite, cfg):
    """Yield ``(case_id, zero_arg_callable)`` for a context suite."""
    if suite == "ladder":
        yield from ladder.jobs(suite, cfg)
    elif suite == "concurrency":
        yield from concurrency.jobs(suite, cfg)
    elif suite == "depth":
        yield from depth.jobs(suite, cfg)
    else:
        raise ValueError(f"unknown context suite: {suite!r}")


__all__ = ["prepare", "jobs", "SUITES"]
