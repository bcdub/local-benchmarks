"""Offline tests for localbench.context (no server, no network, no secrets)."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from localbench import context
from localbench.context import concurrency, depth, fixtures, memory


class FakeCfg:
    def __init__(self, data, chat, **kw):
        self.data = Path(data)
        self.effort = "low"
        self.chat = chat
        self.endpoint = "http://127.0.0.1:1/v1"
        self.context = kw.get("context", 65536)
        self.widths = kw.get("widths", (1, 2, 4, 8))
        self.depths = kw.get("depths", (65536,))
        self.pid = None
        self.gpu = 0
        self.tokenizer = kw.get("tokenizer")
        self.seed = 7
        self.timeout = 30


class FakeChat:
    def __init__(self, mode="correct", usage=True, fail=False):
        self.mode = mode
        self.usage = usage
        self.fail = fail
        self.calls = []

    def _answer(self, text: str) -> str:
        if self.mode == "wrong":
            return "0"
        if self.mode == "concurrency":
            m = re.search(r"Record ID: (\d+)\.", text)
            return m.group(1) if m else "0"
        if self.mode == "depth":
            vals = [re.search(rf"RECORD {name} = (\d+)", text) for name in "ABC"]
            return ",".join(m.group(1) if m else "0" for m in vals)
        if self.mode == "vt":
            q = re.search(r"assigned the value (\d+) in the text above\.?$", text.strip())
            query = q.group(1) if q else ""
            roots = {}
            edges = {}
            for m in re.finditer(r"VAR ([A-Z]{5}) = (\d+)", text):
                roots[m.group(2)] = m.group(1)
            for m in re.finditer(r"VAR ([A-Z]{5}) = VAR ([A-Z]{5})", text):
                edges[m.group(2)] = m.group(1)
            names = []
            cur = roots.get(query)
            while cur:
                names.append(cur)
                cur = edges.get(cur)
            return " ".join(names)
        if self.mode == "niah":
            m = re.search(r"special magic numbers? for .*? is: (\d+)\.", text)
            return m.group(1) if m else "0"
        # ladder: dispatch by prompt shape
        if "Memorize and track the chain" in text:
            return FakeChat._answer(FakeChat("vt"), text)
        if "special magic number" in text:
            return FakeChat._answer(FakeChat("niah"), text)
        return "0"

    def __call__(self, payload):
        text = payload["messages"][0]["content"]
        self.calls.append(payload)
        if self.fail:
            raise RuntimeError("injected failure")
        answer = self._answer(text)
        if self.mode == "depth":
            usage = {"prompt_tokens": len(text.split()), "completion_tokens": 3}
        elif self.usage:
            usage = {"prompt_tokens": 100, "completion_tokens": 3}
        else:
            usage = {}
        return dict(
            answer=answer,
            tool_calls=[],
            usage=usage,
            first=0.01,
            visible=0.02,
            elapsed=0.03,
            finish="stop",
            reason_chars=0,
            stream_tps=100.0,
        )


class WhitespaceTok:
    def encode(self, text, add_special_tokens=False):
        return type("E", (), {"ids": text.split()})()


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_prepare_is_pinned_and_deterministic(self):
        m1 = context.prepare(self.data)
        files = {p: p.read_bytes() for p in (self.data / "context").rglob("*") if p.is_file()}
        m2 = context.prepare(self.data)
        self.assertEqual(m1, m2)
        self.assertEqual(files, {p: p.read_bytes() for p in files})
        self.assertEqual(len(m1["files"]), 10)
        for rel, digest in m1["files"].items():
            self.assertEqual(fixtures._sha256(files[self.data / "context" / rel]), digest)
        case = json.loads((self.data / "context/ladder/niah_single_1-8.json").read_text())
        self.assertEqual(case["size"], 8)
        self.assertEqual(case["n"], 8 * 1024 - 512 - 24)
        self.assertEqual(case["target"], [re.search(r"is: (\d+)\.", case["prompt"]).group(1)])
        self.assertIn(fixtures.FILL, case["prompt"])
        vt = json.loads((self.data / "context/ladder/vt-8.json").read_text())
        self.assertEqual(len(vt["target"]), 5)
        for name in vt["target"]:
            self.assertIn(f"VAR {name} =", vt["prompt"])

    def test_ladder_jobs_and_grading(self):
        context.prepare(self.data)
        cfg = FakeCfg(self.data, FakeChat("correct"), context=65536)
        cases = list(context.jobs("ladder", cfg))
        self.assertEqual([cid for cid, _ in cases], [
            "niah_single_1-8", "niah_single_1-32", "niah_single_1-64",
            "vt-8", "vt-32", "vt-64",
        ])
        for _, run in cases:
            result = run()
            self.assertTrue(result["passed"])
            self.assertEqual((result["correct"], result["total"]), (1, 1))
            self.assertEqual(result["recall"], 1.0)
        self.assertEqual(len(cfg.chat.calls), 6)
        self.assertEqual(cfg.chat.calls[0]["max_tokens"], fixtures.LIMIT)
        self.assertTrue(cfg.chat.calls[0]["stream"])
        cfg2 = FakeCfg(self.data, FakeChat("wrong"), context=65536)
        for _, run in context.jobs("ladder", cfg2):
            self.assertFalse(run()["passed"])
        cfg3 = FakeCfg(self.data, FakeChat("correct"), context=262144)
        self.assertEqual(len(list(context.jobs("ladder", cfg3))), 10)

    def test_ladder_fit_with_tokenizer(self):
        context.prepare(self.data)
        case = json.loads((self.data / "context/ladder/niah_single_1-8.json").read_text())
        fitted, meta = fixtures.fit_case(case, WhitespaceTok())
        n = len(fitted["prompt"].split())
        cap = 8 * 1024 - fixtures.LIMIT - fixtures.TEMPLATE
        self.assertTrue(meta["fitted"])
        self.assertGreaterEqual(n, 0.99 * case["n"])
        self.assertLessEqual(n, cap)
        self.assertEqual(fitted["prompt"].replace(fixtures.FILL, ""),
                         case["prompt"].replace(fixtures.FILL, ""))

    def test_ladder_loads_json_tokenizer(self):
        try:
            from tokenizers import Tokenizer, models, pre_tokenizers
        except ImportError:
            self.skipTest("tokenizers not installed")
        context.prepare(self.data)
        tok = Tokenizer(models.WordLevel({"<unk>": 0}, unk_token="<unk>"))
        tok.pre_tokenizer = pre_tokenizers.Whitespace()
        tok.save(str(self.data / "tok.json"))
        cfg = FakeCfg(self.data, FakeChat("correct"), context=8192,
                      tokenizer=str(self.data / "tok.json"))
        first_id, run = next(iter(context.jobs("ladder", cfg)))
        self.assertEqual(first_id, "niah_single_1-8")
        self.assertTrue(run()["passed"])

    def test_concurrency_wave_and_failure(self):
        cfg = FakeCfg(self.data, FakeChat("concurrency"), widths=(2,))
        cases = list(context.jobs("concurrency", cfg))
        self.assertEqual([cid for cid, _ in cases], ["w2-r0", "w2-r1", "w2-r2"])
        for _, run in cases:
            result = run()
            self.assertTrue(result["passed"])
            self.assertEqual((result["correct"], result["total"]), (2, 2))
            self.assertEqual(len(result["requests"]), 2)
            self.assertEqual(len({r["key"] for r in result["requests"]}), 2)
        bad = FakeCfg(self.data, FakeChat("concurrency", fail=True), widths=(2,))
        _, run = next(iter(context.jobs("concurrency", bad)))
        result = run()
        self.assertFalse(result["passed"])
        self.assertEqual(result["errors"], 2)
        self.assertEqual(result["correct"], 0)

    def test_depth_wave_admission_and_grading(self):
        cfg = FakeCfg(self.data, FakeChat("depth"), context=8192,
                      depths=(8192,), widths=(2,))
        cases = list(context.jobs("depth", cfg))
        self.assertEqual([cid for cid, _ in cases], ["depth-8192-w2"])
        result = cases[0][1]()
        self.assertTrue(result["passed"])
        self.assertEqual((result["correct"], result["total"], result["admitted"]), (2, 2, 2))
        self.assertEqual(result["guard_tripped"], False)

        bad = FakeCfg(self.data, FakeChat("depth"), context=8192,
                      depths=(8192,), widths=(1,))
        # Force an out-of-window prompt-token count.
        orig = bad.chat

        def low_usage(payload):
            rec = orig(payload)
            rec["usage"] = {"prompt_tokens": 1}
            return rec

        bad.chat = low_usage
        result = next(iter(context.jobs("depth", bad)))[1]()
        self.assertFalse(result["passed"])
        self.assertEqual(result["admitted"], 0)

    def test_depth_memory_guard_manual(self):
        cfg = FakeCfg(self.data, FakeChat("depth"), context=8192,
                      depths=(8192,), widths=(2,))
        with mock.patch.object(memory, "sample", return_value={
            "available": True, "platform": "Darwin", "free_pct": 5.0, "swap_mb": 10.0
        }):
            result = next(iter(context.jobs("depth", cfg)))[1]()
        self.assertIsNone(result["passed"])
        self.assertTrue(result["guard_tripped"])
        self.assertEqual(cfg.chat.calls, [])

    def test_memory_guard_shapes(self):
        self.assertFalse(memory.safe({"available": True, "free_pct": 5.0}))
        self.assertTrue(memory.safe({"available": True, "free_pct": 20.0}))
        self.assertFalse(memory.safe({"available": True, "gpu_free_pct": 5.0}))
        self.assertTrue(memory.safe({"available": True, "gpu_free_pct": 30.0}))
        self.assertFalse(memory.safe({"available": True, "free_pct": 50.0, "swap_mb": 2000.0},
                                     {"available": True, "free_pct": 50.0, "swap_mb": 100.0}))
        self.assertTrue(memory.safe({"available": False}))

    def test_grade_is_case_insensitive_substring(self):
        case = dict(target=["abc", "123"])
        self.assertTrue(fixtures.grade(case, "ABC and 123")["passed"])
        self.assertFalse(fixtures.grade(case, "abc")["passed"])
        self.assertEqual(fixtures.grade(case, "abc")["recall"], 0.5)

    def test_unknown_suite(self):
        cfg = FakeCfg(self.data, FakeChat())
        with self.assertRaises(ValueError):
            list(context.jobs("nope", cfg))


if __name__ == "__main__":
    unittest.main()
