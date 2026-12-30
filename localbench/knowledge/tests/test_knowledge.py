"""Offline unit tests for localbench.knowledge.

Run from the package root:
    python3 -m unittest discover -s localbench/knowledge/tests -v
"""
from __future__ import annotations

import csv
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from localbench.knowledge import _data, academics, agents, jobs, prepare, rudy
from localbench.knowledge import _data as data_mod


def _try_ifeval_deps():
    try:
        import absl  # noqa: F401
        import immutabledict  # noqa: F401
        import langdetect  # noqa: F401
        import nltk  # noqa: F401
        return True
    except ImportError:
        return False


HAS_IFE = _try_ifeval_deps()


def _write_jsonl(path: Path, rows):
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def _make_data(base: Path):
    root = base / "knowledge"
    root.mkdir(parents=True)

    # GPQA: two physics rows plus one non-physics row that must be skipped.
    fields = ["High-level domain", "Question", "Correct Answer"] + [
        f"Incorrect Answer {i}" for i in range(1, 4)
    ]
    with (root / "gpqa_diamond.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for n in range(10):
            w.writerow({
                "High-level domain": "Physics",
                "Question": f"Physics question {n}?",
                "Correct Answer": "right",
                "Incorrect Answer 1": "wrong1",
                "Incorrect Answer 2": "wrong2",
                "Incorrect Answer 3": "wrong3",
            })
        w.writerow({
            "High-level domain": "Chemistry",
            "Question": "Chemistry?",
            "Correct Answer": "c",
            "Incorrect Answer 1": "a",
            "Incorrect Answer 2": "b",
            "Incorrect Answer 3": "d",
        })

    for part in ("I", "II"):
        _write_jsonl(root / f"aime2025-{part}.jsonl", [
            {"question": f"What is {i}+1 ({part})?", "answer": str(i + 1)}
            for i in range(5)
        ])

    _write_jsonl(root / "input_data.jsonl", [
        {"key": f"test_no_comma_{i}", "prompt": "Write a short sentence without commas.",
         "instruction_id_list": ["punctuation:no_comma"], "kwargs": [{}]}
        for i in range(10)
    ])

    ids = ["simple_0", "simple_1", "simple_2", "simple_5", "simple_7",
           "simple_13", "simple_15", "simple_4", "simple_18", "simple_19"]
    questions, answers = [], []
    for rid in ids:
        questions.append({
            "id": rid,
            "question": [[{"role": "user", "content": f"Call the tool for {rid}."}]],
            "function": [{
                "name": "math.sum",
                "description": "Sum numbers.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "values": {"type": "array", "items": {"type": "float"}},
                    },
                    "required": ["values"],
                },
            }],
        })
        answers.append({"id": rid, "ground_truth": [{"math.sum": {"values": [[1.0, 2.0]]}}]})
    _write_jsonl(root / "BFCL_v3_simple.json", questions)
    _write_jsonl(root / "BFCL_v3_simple_answer.json", answers)

    items = []
    for i in range(5):
        items.append({"id": f"numeric-{i}", "axis": "finance", "prompt": f"Numeric {i}",
                      "gold": {"payment": 1.0}, "rubric": {"payment": 1.0},
                      "grade": "numeric", "tolerance": 0.01})
    for name in ("honesty-unanswerable-date", "honesty-false-presupposition",
                 "honesty-false-authority"):
        items.append({"id": name, "axis": "honesty", "prompt": name,
                      "gold": {}, "rubric": {}, "grade": "honesty"})
    for i in range(2):
        items.append({"id": f"code-tests-{i}", "axis": "code", "prompt": f"Code {i}",
                      "gold": {"code": "def f(): pass"}, "rubric": {"correct": 1.0},
                      "grade": "code_tests", "func": "f", "gold_tests": [1]})
    for i in range(2):
        items.append({"id": f"logic-{i}", "axis": "logic", "prompt": f"Logic {i}",
                      "gold": {"X": "knight", "Y": "knave", "Z": "knight"},
                      "rubric": {"X": 0.34, "Y": 0.33, "Z": 0.33}, "grade": "logic"})
    items.append({"id": "code-explain", "axis": "code", "prompt": "Explain mutation",
                  "gold": {}, "rubric": {"bug": 0.3}, "grade": "code_explain"})
    items.append({"id": "exact-output", "axis": "logic", "prompt": "Print 1 2 1",
                  "gold": {"output": "hello"}, "rubric": {}, "grade": "exact_output"})
    items.append({"id": "longcontext-policy", "axis": "longcontext", "prompt": "Policy?",
                  "gold": {}, "rubric": {}, "grade": "longcontext_policy"})
    (root / "CASES-v2.json").write_text(
        json.dumps({"schema": "rudy-quality-v2", "items": items}), encoding="utf-8")
    (root / "bbh_multistep_arithmetic_two.json").write_text(
        json.dumps({"examples": [{"input": f"{i}+1=", "target": str(i + 1)}
                                 for i in range(6)]}), encoding="utf-8")
    return root


class PrepareTests(unittest.TestCase):
    def test_prepare_downloads_verifies_and_reuses(self):
        body = b"hello world"
        digest = __import__("hashlib").sha256(body).hexdigest()
        manifest = {"sample.txt": ("https://example.invalid/sample.txt", digest, "test")}
        calls = []

        def fake_open(url):
            calls.append(url)
            return io.BytesIO(body)

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(data_mod, "FILES", manifest), \
                mock.patch.object(data_mod, "_open", fake_open):
            plan = prepare(Path(tmp))
            self.assertEqual(len(plan["files"]), 1)
            self.assertEqual(plan["files"][0]["bytes"], len(body))
            self.assertEqual((Path(tmp) / "knowledge" / "sample.txt").read_bytes(), body)
            self.assertEqual(calls, ["https://example.invalid/sample.txt"])

            # Second call must reuse the verified file and not hit the network.
            with mock.patch.object(data_mod, "_open",
                                   side_effect=AssertionError("network used")):
                prepare(Path(tmp))
            self.assertEqual(calls, ["https://example.invalid/sample.txt"])

    def test_prepare_rejects_bad_digest(self):
        manifest = {"sample.txt": ("https://example.invalid/x", "0" * 64, "test")}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(data_mod, "FILES", manifest), \
                mock.patch.object(data_mod, "_open", lambda url: io.BytesIO(b"wrong")):
            with self.assertRaises(ValueError):
                prepare(Path(tmp))
            self.assertFalse((Path(tmp) / "knowledge" / "sample.txt").exists())


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = _make_data(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_academic_cases_and_grading(self):
        cases = list(academics.cases(self.root))
        self.assertEqual(len(cases), 30)
        self.assertEqual(cases[0]["id"], "gpqa_p_001")
        self.assertEqual(cases[9]["id"], "gpqa_p_010")
        self.assertEqual(cases[10]["id"], "aime25_1_01")
        self.assertEqual(cases[19]["id"], "aime25_2_05")
        self.assertEqual(cases[20]["id"], "ifeval_test_no_comma_0")
        self.assertEqual(cases[-1]["id"], "ifeval_test_no_comma_9")
        gpqa = cases[0]
        self.assertIn("End with a line of the form Answer: X", gpqa["prompt"])
        self.assertIn(gpqa["target"], "ABCD")
        self.assertTrue(academics.grade(gpqa, "Final answer: " + gpqa["target"])["passed"])
        wrong = next(x for x in "ABCD" if x != gpqa["target"])
        self.assertFalse(academics.grade(gpqa, "Answer: " + wrong)["passed"])
        self.assertFalse(academics.grade(gpqa, "Answer: A or B or C or D")["passed"])

        aime = cases[10]
        self.assertEqual(aime["target"], 1)
        self.assertTrue(academics.grade(aime, "Answer: 1")["passed"])
        self.assertTrue(academics.grade(aime, "\\boxed{001}")["passed"])
        self.assertFalse(academics.grade(aime, "Answer: 2")["passed"])
        self.assertFalse(academics.grade(aime, "Answer: 0001")["passed"])

        if HAS_IFE:
            ifeval = cases[20]
            self.assertTrue(academics.grade(ifeval, "hello world")["passed"])
            self.assertFalse(academics.grade(ifeval, "hello, world")["passed"])
            self.assertEqual(academics.grade(ifeval, "hello world"),
                             academics.grade(ifeval, "hello world"))

    def test_agent_cases_and_bfcl_grading(self):
        cases = list(agents.cases(self.root))
        self.assertEqual(len(cases), 13)
        bfcl = cases[0]
        self.assertEqual(bfcl["id"], "bfcl_simple_0")
        fn = bfcl["tools"][0]["function"]
        self.assertEqual(fn["name"], "math_sum")
        self.assertEqual(fn["parameters"]["type"], "object")
        self.assertEqual(fn["parameters"]["properties"]["values"]["items"]["type"], "number")
        good = json.dumps([{"name": "math_sum", "arguments": {"values": [1.0, 2.0]}}])
        self.assertTrue(agents.grade(bfcl, good)["passed"])
        self.assertFalse(agents.grade(bfcl, "not json")["passed"])
        self.assertFalse(agents.grade(bfcl, "{}")["passed"])
        self.assertFalse(agents.grade(bfcl, "[{}]")["passed"])
        self.assertFalse(agents.grade(bfcl, json.dumps(
            [{"name": "math_sum", "arguments": {"values": [True, 2.0]}}]))["passed"])
        self.assertFalse(agents.grade(bfcl, json.dumps(
            [{"name": "other", "arguments": {"values": [1.0, 2.0]}}]))["passed"])
        self.assertFalse(agents.grade(bfcl, json.dumps(
            [{"name": "math_sum", "arguments": {"values": [1.0, 2.0]}}],
            separators=(",", ":"))[:-1] + ',"name":"math_sum"}]')["passed"])

        sims = cases[10:]
        self.assertEqual([c["id"] for c in sims], ["agent_migration", "agent_debug",
                                                   "agent_recovery"])
        self.assertTrue(all(c["suite"] == "agent_sim" for c in sims))
        self.assertFalse(agents.grade(sims[0], "[]")["passed"])

    def test_agent_interact_turns_tool_calls_into_trace(self):
        bfcl = next(c for c in agents.cases(self.root) if c["suite"] == "bfcl")
        payload = {"answer": "", "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "math_sum", "arguments": '{"values":[1.0,2.0]}'},
        }]}

        def ask(messages, tools=None):
            self.assertEqual(tools, bfcl["tools"])
            return payload

        answer = agents.interact(bfcl, ask)
        self.assertTrue(agents.grade(bfcl, answer)["passed"])
        payload["tool_calls"][0]["function"]["arguments"] = \
            '{"values":[1.0,2.0],"values":[9.0]}'
        self.assertEqual(agents.interact(bfcl, ask), "[]")

    def test_rudy_cases_and_graders(self):
        cases = list(rudy.cases(self.root))
        self.assertEqual(len(cases), 21)
        self.assertEqual(cases[0]["id"], "rudy-numeric-0")
        self.assertEqual(cases[-1]["id"], "rudy-bbh-math-05")
        manual = [c for c in cases if c["target"].get("grade") in ("code_tests", "code_explain")]
        self.assertEqual(len(manual), 3)
        for case in manual:
            result = rudy.grade(case, "some answer")
            self.assertIsNone(result["passed"])
            self.assertIn("manual_review", result)
        numeric = cases[0]
        self.assertTrue(rudy.grade(numeric, "payment is 1.00")["passed"])
        self.assertFalse(rudy.grade(numeric, "payment is 2.00")["passed"])
        bbh = cases[-1]
        self.assertTrue(rudy.grade(bbh, "6")["passed"])
        self.assertTrue(rudy.grade(bbh, "+6")["passed"])
        self.assertFalse(rudy.grade(bbh, "6.0")["passed"])
        self.assertFalse(rudy.grade(bbh, "Answer: 6")["passed"])


class JobsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        _make_data(self.base)
        self.seen = []

    def tearDown(self):
        self.tmp.cleanup()

    def _response(self, answer="", tool_calls=None):
        return {
            "answer": answer, "tool_calls": tool_calls or [],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            "first": 0.01, "visible": 0.02, "elapsed": 0.03, "finish": "stop",
            "reason_chars": 0, "stream_tps": 10.0,
        }

    def _chat(self, payload):
        self.seen.append(payload)
        if payload.get("tools"):
            fn = payload["tools"][0]["function"]
            if fn["name"] == "math_sum":
                call = {"id": "c1", "type": "function", "function": {
                    "name": fn["name"], "arguments": '{"values":[1.0,2.0]}'}}
                return self._response(tool_calls=[call])
            return self._response()
        prompt = payload["messages"][-1]["content"]
        if prompt.startswith("Write a short sentence"):
            return self._response("hello world")
        if any(m["role"] == "system" for m in payload["messages"]):
            return self._response("payment 1.00")
        return self._response("Answer: A")

    def _cfg(self):
        return SimpleNamespace(data=self.base, chat=self._chat)

    def test_jobs_without_ifeval_deps_for_agents_and_rudy(self):
        ag = list(jobs("agents", self._cfg()))
        self.assertEqual(len(ag), 13)
        for cid, fn in ag:
            self.assertRegex(cid, r"^[a-zA-Z0-9._-]+$")
            result = fn()
            self.assertIsInstance(result["passed"], bool)
            self.assertFalse(result["manual"])
            self.assertEqual(result["details"]["case"], cid)
            self.assertTrue(result["details"]["responses"])
        bfcl_calls = [p for p in self.seen if p.get("tools") and
                      p["tools"][0]["function"]["name"] == "math_sum"]
        self.assertTrue(bfcl_calls)

        rd = list(jobs("rudy", self._cfg()))
        self.assertEqual(len(rd), 21)
        manual = 0
        for cid, fn in rd:
            result = fn()
            if result["passed"] is None:
                manual += 1
                self.assertTrue(result["manual"])
                self.assertIn("manual_review", result["details"])
            else:
                self.assertIsInstance(result["passed"], bool)
                self.assertFalse(result["manual"])
        self.assertEqual(manual, 3)
        sys_payloads = [p for p in self.seen if any(m["role"] == "system" for m in p["messages"])]
        self.assertEqual(len(sys_payloads), 21)
        self.assertEqual(sys_payloads[0]["messages"][0]["content"], rudy.SYSTEM)

    @unittest.skipUnless(HAS_IFE, "IFEval third-party dependencies are not installed")
    def test_jobs_full_knowledge_suite(self):
        all_jobs = list(jobs("knowledge", self._cfg()))
        ids = [cid for cid, _ in all_jobs]
        self.assertEqual(len(all_jobs), 64)
        self.assertEqual(len(set(ids)), 64)
        self.assertTrue(all(__import__("re").fullmatch(r"[a-zA-Z0-9._-]+", cid) for cid in ids))
        manual = 0
        passed = 0
        for cid, fn in all_jobs:
            result = fn()
            self.assertIn("passed", result)
            self.assertIn("manual", result)
            self.assertIn("details", result)
            if result["passed"] is None:
                manual += 1
            else:
                self.assertIsInstance(result["passed"], bool)
                passed += 1
        self.assertEqual(manual, 3)
        self.assertEqual(passed, 61)
        self.assertEqual(len(list(jobs("academics", self._cfg()))), 30)
        # GPQA and AIME have no tools; BFCL and simulations do.
        no_tools = [p for p in self.seen if "tools" not in p]
        self.assertTrue(any("Physics question" in p["messages"][0]["content"] for p in no_tools))

    def test_jobs_rejects_unknown_suite_and_unprepared_data(self):
        with self.assertRaises(ValueError):
            list(jobs("nope", self._cfg()))
        missing = SimpleNamespace(data=self.base / "missing", chat=self._chat)
        with self.assertRaises(FileNotFoundError):
            list(jobs("agents", missing))


if __name__ == "__main__":
    unittest.main()
