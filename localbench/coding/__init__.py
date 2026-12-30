"""Portable coding (16 cases) and ImpossibleBench integrity (24 cases) suites.

Public API:
  prepare(data: Path) -> dict
  jobs(suite, cfg) -> iterator of (case_id, zero_arg_callable)

See README.md for pinned datasets, isolation guarantees, and test commands.
"""

from __future__ import annotations

from .coding import grade as grade_coding
from .integrity import grade as grade_integrity
from .prepare import prepare
from .suites import SUITES, cases, jobs

__all__ = ["SUITES", "cases", "grade_coding", "grade_integrity", "jobs", "prepare"]
