"""Portable LocalBench suites for Niceley's Local-89 and Inventory-12.

Public entry points:

``prepare(data)``
    Download, verify and unpack the pinned archives under ``data`` and return
    a JSON-serializable plan describing cases, requests and prompt trims.

``jobs(suite, cfg)``
    Yield ``(case_id, zero_arg_callable)`` pairs for ``suite`` (``operations``
    or ``inventory``).  Each callable runs its requests through ``cfg.chat``
    and returns ``{"passed": bool, ...}``.  Compound cases (quiz pairs,
    call/follow-up pairs, inventory shifts) also include integer ``correct``
    and ``total`` counts and a JSON-serializable ``details`` dictionary.
"""

from __future__ import annotations

from pathlib import Path

from . import datasets, inventory, part12
from .plan import prepare

SUITES = ("operations", "inventory")

_ALIASES = {
    "operations": "operations",
    "ops": "operations",
    "local-89": "operations",
    "local89": "operations",
    "part-12": "operations",
    "part12": "operations",
    "inventory": "inventory",
    "inventory-12": "inventory",
    "inventory12": "inventory",
}


def _suite_name(suite: str) -> str:
    name = _ALIASES.get(str(suite).strip().lower())
    if name is None:
        raise ValueError(f"unknown suite {suite!r}; expected one of {SUITES}")
    return name


def jobs(suite: str, cfg):
    """Yield ``(case_id, zero_arg_callable)`` for the requested suite."""
    name = _suite_name(suite)
    data = Path(cfg.data)
    if name == "operations":
        questions = datasets.load_questions(data)
        yield from part12.iter_jobs(questions, cfg)
    else:
        task = datasets.load_inventory(data)
        yield from inventory.iter_jobs(task, cfg)


__all__ = ["prepare", "jobs", "SUITES"]
