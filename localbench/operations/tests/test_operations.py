"""Offline tests for localbench.operations (stdlib unittest, no network)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from localbench.operations import SUITES, jobs, prepare  # noqa: E402
from localbench.operations import datasets, inventory, part12  # noqa: E402


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_zip(path: Path, files: dict[str, bytes]) -> str:
    manifest = {name: _sha(data) for name, data in files.items() if name != "sha256.json"}
    files = dict(files)
    files["sha256.json"] = json.dumps(manifest, sort_keys=True).encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return _sha(path.read_bytes())


def _questions() -> dict:
    return {
        "A01a": {
            "group": "Applied reasoning",
            "expected": "B",
            "prompt": {"id_slot": 1, "messages": [{"role": "user", "content": "TASK A01a"}]},
        },
        "A01b": {
            "group": "Applied reasoning",
            "expected": "D",
            "prompt": {"id_slot": 2, "messages": [{"role": "user", "content": "TASK A01b"}]},
        },
        "P01a": {
            "group": "Programming",
            "expected": "4",
            "prompt": {"id_slot": 3, "messages": [{"role": "user", "content": "TASK P01a"}]},
        },
        "P01b": {
            "group": "Programming",
            "expected": "7",
            "prompt": {"id_slot": 4, "messages": [{"role": "user", "content": "TASK P01b"}]},
        },
        "tool01": {
            "group": "Tool selection",
            "expected": {"name": "lookup_ticket", "arguments": {"ticket": "W-101"}},
            "prompt": {
                "id_slot": 5,
                "messages": [{"role": "user", "content": "TASK tool01"}],
                "tools": [{"type": "function", "function": {"name": "lookup_ticket"}}],
                "tool_choice": {"type": "function", "function": {"name": "lookup_ticket"}},
            },
        },
        "call0": {
            "group": "Forced call",
            "expected": {"name": "lookup_ticket", "arguments": {"ticket": "W-101"}},
            "prompt": {
                "id_slot": 6,
                "messages": [{"role": "user", "content": "TASK call0"}],
                "tools": [{"type": "function", "function": {"name": "lookup_ticket"}}],
            },
        },
        "follow0": {
            "group": "Tool follow-up",
            "requires": "call0",
            "expected": {"ticket": "W-101", "state": "waiting"},
            "prompt": {
                "id_slot": 7,
                "messages": [
                    {"role": "user", "content": "TASK FOLLOW0"},
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "__REPLY_CALL_ID__",
                                "type": "function",
                                "function": {"name": "lookup_ticket", "arguments": "{}"},
                            }
                        ],
                    },
                ],
            },
        },
        "schema0": {
            "group": "Schema",
            "expected": {"items": [12, 14]},
            "prompt": {"id_slot": 8, "messages": [{"role": "user", "content": "TASK schema0"}]},
        },
        "title0": {
            "group": "Title",
            "expected": ["printer"],
            "prompt": {"id_slot": 9, "messages": [{"role": "user", "content": "TASK title0"}]},
        },
    }


def _task() -> dict:
    rows = []
    for index in range(1, 13):
        rows.append(
            {
                "id": f"row{index}",
                "prompt": f"STEP:{index}",
                "answer": {"n": index},
            }
        )
    return {"rules": "RULES", "rows": rows}


def _archive_files(questions: dict) -> dict[str, bytes]:
    return {"questions.json": json.dumps(questions).encode(), "README.txt": b"fixture"}


def _inventory_files(task: dict) -> dict[str, bytes]:
    return {"task.json": json.dumps(task).encode(), "README.txt": b"fixture"}


class FakeCfg:
    def __init__(self, data: Path, responder):
        self.data = data
        self.effort = "high"
        self._responder = responder
        self.calls: list[dict] = []

    def chat(self, payload: dict) -> dict:
        self.calls.append(payload)
        outcome = self._responder(payload)
        if isinstance(outcome, Exception):
            raise outcome
        base = {
            "answer": "",
            "tool_calls": [],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            "first": 0.1,
            "visible": 0.2,
            "elapsed": 0.3,
            "finish": "stop",
            "reason_chars": 0,
            "stream_tps": 100.0,
        }
        base.update(outcome)
        return base


def _text(payload: dict) -> str:
    return "\n".join(str(message.get("content") or "") for message in payload["messages"])


def _tool_response(call_id="call_abc"):
    return {
        "answer": "",
        "finish": "tool_calls",
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": "lookup_ticket",
                    "arguments": json.dumps({"ticket": "W-101"}),
                },
            }
        ],
    }


def _correct_operations(payload: dict) -> dict:
    text = _text(payload)
    if "TASK A01a" in text:
        return {"answer": "B"}
    if "TASK A01b" in text:
        return {"answer": "D"}
    if "TASK P01a" in text:
        return {"answer": "4"}
    if "TASK P01b" in text:
        return {"answer": "7"}
    if "TASK tool01" in text or "TASK call0" in text:
        return _tool_response()
    if "TASK FOLLOW0" in text:
        return {"answer": json.dumps({"ticket": "W-101", "state": "waiting"})}
    if "TASK schema0" in text:
        return {"answer": json.dumps({"items": [12, 14]})}
    if "TASK title0" in text:
        return {"answer": "office printer setup"}
    raise AssertionError(f"unexpected payload: {text}")


class BaseFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data = self.root / "data"
        self.questions = _questions()
        self.task = _task()
        part = self.root / "part-12.zip"
        inv = self.root / "inventory-12.zip"
        part_sha = _write_zip(part, _archive_files(self.questions))
        inv_sha = _write_zip(inv, _inventory_files(self.task))
        self.pins = {
            "part-12": {"url": part.as_uri(), "sha256": part_sha},
            "inventory-12": {"url": inv.as_uri(), "sha256": inv_sha},
        }
        self._old_pins = datasets.PINNED
        datasets.PINNED = self.pins

    def tearDown(self):
        datasets.PINNED = self._old_pins
        self._tmp.cleanup()


class TestPrepare(BaseFixture):
    def test_prepare_fetches_verifies_and_describes(self):
        plan = prepare(self.data)
        self.assertEqual(plan["suites"]["operations"]["cases"], 6)
        self.assertEqual(plan["suites"]["operations"]["requests"], 9)
        self.assertEqual(plan["suites"]["inventory"]["cases"], 12)
        self.assertEqual(plan["suites"]["inventory"]["shifts"], 3)
        self.assertEqual(plan["suites"]["inventory"]["steps"], 12)
        self.assertEqual(plan["archives"]["part-12"]["sha256"], self.pins["part-12"]["sha256"])
        self.assertEqual(
            plan["expected"],
            {
                "operations_cases": 89,
                "operations_requests": 121,
                "inventory_cases": 12,
                "inventory_shifts": 3,
                "inventory_steps": 12,
            },
        )
        json.dumps(plan)

    def test_prepare_is_idempotent_offline(self):
        first = prepare(self.data)
        (self.data / "part-12.zip").unlink()
        second = prepare(self.data)
        self.assertEqual(first["suites"], second["suites"])

    def test_corrupt_archive_digest_is_rejected(self):
        datasets.PINNED = {
            "part-12": {"url": self.pins["part-12"]["url"], "sha256": "0" * 64},
            "inventory-12": self.pins["inventory-12"],
        }
        with self.assertRaises(ValueError):
            prepare(self.data)

    def test_unknown_suite(self):
        cfg = FakeCfg(self.data, _correct_operations)
        with self.assertRaises(ValueError):
            list(jobs("nope", cfg))

    def test_aliases(self):
        self.assertEqual(SUITES, ("operations", "inventory"))


class TestOperations(BaseFixture):
    def setUp(self):
        super().setUp()
        prepare(self.data)
        self.cfg = FakeCfg(self.data, _correct_operations)

    def _collect(self):
        return {case_id: call for case_id, call in jobs("operations", self.cfg)}

    def test_all_correct_and_payload_shape(self):
        cases = self._collect()
        self.assertEqual(len(cases), 6)
        results = {case_id: call() for case_id, call in cases.items()}
        for case_id, result in results.items():
            self.assertIs(result["passed"], True, case_id)
            json.dumps(result)
        self.assertEqual(results["A01a"]["correct"], 2)
        self.assertEqual(results["A01a"]["total"], 2)
        self.assertNotIn("correct", results["tool01"])
        self.assertEqual(results["call0"]["correct"], 2)

        # First request payload: model/effort are injected by cfg.chat, so the
        # module only supplies prompt fields plus sampling settings.
        first = self.cfg.calls[0]
        self.assertNotIn("id_slot", first)
        self.assertEqual(first["temperature"], 0)
        self.assertEqual(first["seed"], 42)
        self.assertEqual(first["max_tokens"], 16384)

        # The follow-up prompt received the first response's call id.
        follow = [payload for payload in self.cfg.calls if "TASK FOLLOW0" in _text(payload)]
        self.assertEqual(len(follow), 1)
        dumped = json.dumps(follow[0])
        self.assertNotIn("__REPLY_CALL_ID__", dumped)
        self.assertIn("call_abc", dumped)

    def test_wrong_quiz_member_fails_compound_case(self):
        def responder(payload):
            if "TASK A01b" in _text(payload):
                return {"answer": "C"}
            return _correct_operations(payload)

        self.cfg._responder = responder
        results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
        self.assertFalse(results["A01a"]["passed"])
        self.assertEqual(results["A01a"]["correct"], 1)
        self.assertEqual(results["A01a"]["total"], 2)
        self.assertTrue(results["P01a"]["passed"])

    def test_missing_tool_call_id_fails_strict_only(self):
        def responder(payload):
            if "TASK call0" in _text(payload):
                return _tool_response(call_id="")
            return _correct_operations(payload)

        self.cfg._responder = responder
        results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
        self.assertFalse(results["call0"]["passed"])
        self.assertEqual(results["call0"]["correct"], 1)
        call0_member = results["call0"]["details"]["members"][0]
        self.assertFalse(call0_member["strict"])
        self.assertTrue(call0_member["format_relaxed"])

    def test_prose_with_tool_call_is_not_strict(self):
        def responder(payload):
            if "TASK call0" in _text(payload):
                out = _tool_response()
                out["answer"] = "Sure, calling now"
                return out
            return _correct_operations(payload)

        self.cfg._responder = responder
        results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
        self.assertFalse(results["call0"]["passed"])
        member = results["call0"]["details"]["members"][0]
        self.assertTrue(member["format_relaxed"])

    def test_fenced_json_is_relaxed_not_strict(self):
        def responder(payload):
            if "TASK schema0" in _text(payload):
                return {"answer": '```json\n{"items": [12, 14]}\n```'}
            return _correct_operations(payload)

        self.cfg._responder = responder
        results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
        self.assertFalse(results["schema0"]["passed"])
        member = results["schema0"]["details"]["members"][0]
        self.assertFalse(member["strict"])
        self.assertTrue(member["format_relaxed"])

    def test_title_rules(self):
        for answer, expected in [
            ('"printer"', False),
            ("printer one two three four five six seven eight", False),
            ("office printer setup", True),
        ]:
            def responder(payload, answer=answer):
                if "TASK title0" in _text(payload):
                    return {"answer": answer}
                return _correct_operations(payload)

            self.cfg._responder = responder
            results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
            self.assertIs(results["title0"]["passed"], expected, answer)

    def test_chat_exception_recorded(self):
        def responder(payload):
            if "TASK P01a" in _text(payload):
                return RuntimeError("boom")
            return _correct_operations(payload)

        self.cfg._responder = responder
        results = {case_id: call() for case_id, call in jobs("operations", self.cfg)}
        self.assertFalse(results["P01a"]["passed"])
        member = results["P01a"]["details"]["members"][0]
        self.assertEqual(member["response"]["finish"], "error")
        self.assertEqual(member["response"]["error"], "boom")

    def test_result_is_cached_per_callable(self):
        cases = self._collect()
        call = cases["schema0"]
        first = call()
        count = len(self.cfg.calls)
        second = call()
        self.assertEqual(first, second)
        self.assertEqual(len(self.cfg.calls), count)


class TestGrading(unittest.TestCase):
    def test_invok_rules(self):
        expected = {"ok": True, "n": 1}
        self.assertTrue(part12.invok('{"n": 1, "ok": true}', expected))
        self.assertTrue(part12.invok('{"ok": true, "n": 1}', expected))
        self.assertFalse(part12.invok('{"ok": 1, "n": 1}', expected))
        self.assertFalse(part12.invok('{"ok": true, "n": 1, "ok": true}', expected))
        self.assertFalse(part12.invok('{"ok": true, "n": 1.0}', expected))
        self.assertFalse(part12.invok("\u00e9", expected))
        self.assertFalse(part12.invok(" " * 1025, expected))

    def test_trim_line_counts(self):
        text = "".join(f"line {i}\n" for i in range(300))
        trimmed = part12.trim_prompt_text(text, 2)
        lines = trimmed.splitlines(True)
        self.assertEqual(lines[0], "line 0\n")
        self.assertEqual(lines[-1], "line 299\n")
        self.assertEqual(len(lines), 298)

    def test_trim_rejects_wrong_line_count(self):
        questions = {"long2": {"prompt": {"messages": [{"role": "user", "content": "short"}]}}}
        with self.assertRaises(ValueError):
            part12.trimmed_prompt(questions, "long2")

    def test_legacy_tool_call_shape(self):
        view = part12.tool_call_view({"name": "x", "arguments": "{}", "has_id": True})
        self.assertEqual(view["name"], "x")
        self.assertTrue(view["has_id"])


class TestInventory(BaseFixture):
    def setUp(self):
        super().setUp()
        prepare(self.data)

    def _responder(self, payload):
        text = _text(payload)
        marker = text.rsplit("STEP:", 1)[1].splitlines()[0]
        return {"answer": json.dumps({"n": int(marker)})}

    def test_shifts_handoff_and_isolation(self):
        cfg = FakeCfg(self.data, self._responder)
        cases = {case_id: call for case_id, call in jobs("inventory", cfg)}
        expected_ids = [f"inventory-row{index}" for index in range(1, 13)]
        self.assertEqual(list(cases), expected_ids)

        # Invoke out of order: dependencies resolve lazily and cache.
        last = cases["inventory-row12"]()
        first = cases["inventory-row1"]()
        middle = cases["inventory-row5"]()
        for result in (first, middle, last):
            self.assertTrue(result["passed"])
            self.assertEqual(result["details"]["shift_correct"], 4)
            self.assertEqual(result["details"]["shift_total"], 4)
            self.assertTrue(result["details"]["shift_passed"])
            json.dumps(result)
        self.assertEqual(len(cfg.calls), 12)

        # Each shift starts a fresh conversation seeded with the system rules.
        shift2_first = cfg.calls[4]
        self.assertEqual(shift2_first["messages"][0], {"role": "system", "content": "RULES"})
        self.assertEqual(len(shift2_first["messages"]), 2)
        self.assertTrue(shift2_first["messages"][1]["content"].startswith("Previous handoff: {\"n\": 4}\nSTEP:5"))
        # Later shifts carry the handoff reply in their prior prefix only.
        self.assertIn("Previous handoff: {\"n\": 8}\nSTEP:9", cfg.calls[8]["messages"][1]["content"])
        # First shift has no handoff prefix.
        self.assertEqual(cfg.calls[0]["messages"][1]["content"], "STEP:1")
        self.assertEqual(cfg.calls[0]["max_tokens"], 16384)

    def test_failure_does_not_stop_shift(self):
        def responder(payload):
            last_user = payload["messages"][-1]["content"]
            if last_user == "STEP:2":
                return {"answer": json.dumps({"n": 99})}
            if last_user.endswith("STEP:3"):
                return RuntimeError("network down")
            marker = last_user.rsplit("STEP:", 1)[1].splitlines()[0]
            return {"answer": json.dumps({"n": int(marker)})}

        cfg = FakeCfg(self.data, responder)
        cases = dict(jobs("inventory", cfg))
        result = cases["inventory-row1"]()
        self.assertTrue(result["passed"])
        self.assertEqual(result["details"]["shift_correct"], 2)
        self.assertEqual(result["details"]["shift_total"], 4)
        self.assertFalse(result["details"]["shift_passed"])
        self.assertFalse(cases["inventory-row2"]()["passed"])
        error = cases["inventory-row3"]()
        self.assertFalse(error["passed"])
        self.assertEqual(error["details"]["response"]["finish"], "error")
        # All four steps of shift 1 were attempted.
        self.assertEqual(len(cfg.calls), 4)


class TestOfficialData(unittest.TestCase):
    """Optional check against the real pinned archives when a cache exists."""

    def test_official_counts_and_trims(self):
        data = os.environ.get("LOCALBENCH_OPERATIONS_DATA")
        if not data:
            self.skipTest("LOCALBENCH_OPERATIONS_DATA not set")
        plan = prepare(Path(data))
        self.assertEqual(plan["suites"]["operations"]["cases"], 89)
        self.assertEqual(plan["suites"]["operations"]["requests"], 121)
        self.assertEqual(plan["suites"]["inventory"]["cases"], 12)
        self.assertEqual(plan["suites"]["inventory"]["shifts"], 3)
        self.assertEqual(plan["trims"]["long2"]["lines"], 989)
        self.assertEqual(plan["trims"]["long3"]["lines"], 1841)
        for key in part12.TRIM_KEYS:
            self.assertEqual(plan["trims"][key]["sha256"], part12.TRIM_SHA256[key])


if __name__ == "__main__":
    unittest.main()
