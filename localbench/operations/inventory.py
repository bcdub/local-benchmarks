"""Inventory-12: three shifts of four ledger steps each."""

from __future__ import annotations

import copy
import threading
from pathlib import Path

from . import datasets, part12

STEPS_PER_SHIFT = 4
MAX_TOKENS = 16384
TEMPERATURE = 0
SEED = 42


def load_inventory(data: Path) -> dict:
    return datasets.load_inventory(data)


def shifts(task: dict) -> list[list[dict]]:
    rows = task["rows"]
    if len(rows) % STEPS_PER_SHIFT:
        raise ValueError(f"inventory has {len(rows)} rows, not a multiple of {STEPS_PER_SHIFT}")
    return [rows[i : i + STEPS_PER_SHIFT] for i in range(0, len(rows), STEPS_PER_SHIFT)]


def _request(cfg, messages: list[dict]) -> dict:
    payload = {
        "messages": copy.deepcopy(messages),
        "temperature": TEMPERATURE,
        "seed": SEED,
        "max_tokens": MAX_TOKENS,
    }
    try:
        response = cfg.chat(payload)
    except Exception as exc:
        response = {
            "answer": "",
            "finish": "error",
            "tool_calls": [],
            "error": str(exc)[:240],
        }
    return part12.normalize_response(response)


def _step_ok(response: dict, expected) -> bool:
    return (
        response["finish"] == "stop"
        and not response["tool_calls"]
        and part12.invok(response["answer"], expected)
    )


def iter_jobs(task: dict, cfg):
    """Yield one job per ledger step; shifts share the handoff chain.

    Case ids are ``inventory-<row id>``, matching the 12 step scores reported
    by the round-6 run.  Steps of the same shift share a fresh conversation
    and shifts are chained through the previous shift's last answer, resolved
    lazily and cached under a lock.
    """
    blocks = shifts(task)
    rules = task["rules"]
    cache: list[dict | None] = [None] * len(blocks)
    lock = threading.RLock()

    def ensure_shift(index: int) -> dict:
        with lock:
            if cache[index] is not None:
                return cache[index]
            prior = ""
            if index:
                prior = "Previous handoff: " + ensure_shift(index - 1)["memo"] + "\n"

            messages = [{"role": "system", "content": rules}]
            members: list[dict] = []
            correct = 0
            for step_index, row in enumerate(blocks[index]):
                prefix = prior if step_index == 0 else ""
                messages.append({"role": "user", "content": prefix + row["prompt"]})
                response = _request(cfg, messages)
                messages.append({"role": "assistant", "content": response["answer"]})
                ok = _step_ok(response, row["answer"])
                correct += int(ok)
                members.append(
                    {
                        "key": "inventory-" + row["id"],
                        "row_id": row["id"],
                        "step": step_index + 1,
                        "response": response,
                        "passed": ok,
                    }
                )

            total = len(blocks[index])
            cache[index] = {
                "memo": members[-1]["response"]["answer"] if members else "",
                "prior": prior,
                "correct": correct,
                "total": total,
                "members": members,
            }
            return cache[index]

    def make(shift_index: int, step_index: int):
        row = blocks[shift_index][step_index]

        def run():
            shift = ensure_shift(shift_index)
            member = shift["members"][step_index]
            return {
                "passed": member["passed"],
                "details": {
                    "suite": "inventory",
                    "case": "inventory-" + row["id"],
                    "row_id": row["id"],
                    "shift": shift_index + 1,
                    "step": step_index + 1,
                    "prior_handoff": shift["prior"],
                    "response": member["response"],
                    "shift_passed": shift["correct"] == shift["total"],
                    "shift_correct": shift["correct"],
                    "shift_total": shift["total"],
                },
            }

        return run

    for shift_index, block in enumerate(blocks):
        for step_index, row in enumerate(block):
            yield "inventory-" + row["id"], make(shift_index, step_index)
