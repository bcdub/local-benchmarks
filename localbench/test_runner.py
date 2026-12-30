import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from localbench import runner as r


class RunnerTests(unittest.TestCase):
    def test_sse(self):
        frames = [
            {"choices": [{"delta": d}]}
            for d in [
                {"reasoning_content": "hidden"},
                {
                    "tool_calls": [
                        {"index": 0, "function": {"name": "read", "arguments": "{"}}
                    ]
                },
                {"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]},
            ]
        ]
        data = r.parse(
            [b"data: " + json.dumps(x).encode() for x in frames] + [b"data: [DONE]"], 0
        )
        self.assertEqual(data["tool_calls"][0]["function"]["arguments"], "{}")
        self.assertNotIn("hidden", str(data))
        with self.assertRaises(ValueError):
            r.parse([], 0)

    def test_resume(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "case.json"
            r.save(p, {"key": "x", "passed": True})
            self.assertTrue(r.load(p)["passed"])
            p.write_text(p.read_text().replace("true", "false"))
            with self.assertRaises(ValueError):
                r.load(p)

    def test_exports(self):
        import hashlib

        mac = Path(__file__).resolve().parents[1] / "mac"
        expected = json.loads((mac / "SHA256.json").read_text())
        self.assertEqual(
            expected,
            {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in mac.glob("*.csv")
            },
        )

    def test_resume_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = {"cases": [["project", "low", "1"], ["project", "low", "2"]]}
            f = lambda: dict(passed=False, correct=7, total=10)
            self.assertEqual(r.execute(root, plan, [f, f]), 0)
            self.assertEqual(r.execute(root, plan, [None, None]), 0)
            self.assertEqual(
                json.loads((root / "report.json").read_text())["sections"][0][
                    "correct"
                ],
                14,
            )
            (root / "000001.json").unlink()
            self.assertEqual(r.execute(root, None, None), 1)
            with self.assertRaises(ValueError):
                r.execute(root, dict(plan, changed=True), [f, f])

    def test_plans(self):
        for name, n in dict(
            smoke=6, battery=18, project=4, speed=20, dispatch=8
        ).items():
            self.assertEqual(
                len(list(r.jobs(name, SimpleNamespace(effort="default")))), n
            )
