from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ocd import report, route
from tests.fakes import FakeRunner, installed, models


class RouteTest(unittest.TestCase):
    def test_default_agent_and_model(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "installed"], installed("codex", "antigravity"))
        r.on(["orca", "agent", "models", "--agent", "antigravity"], models("gemini-4-neon"))
        c = route.resolve(r, "investigator")
        self.assertEqual((c.agent, c.model, c.isolation), ("antigravity", "gemini-4-neon", "weak"))

    def test_missing_model_falls_back_to_codex(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "installed"], installed("codex", "antigravity"))
        r.on(["orca", "agent", "models", "--agent", "antigravity"], models("gemini-4-carbon"))
        c = route.resolve(r, "investigator")
        self.assertEqual((c.agent, c.fallback_from), ("codex", "antigravity"))
        self.assertIn("gemini-4-neon", c.why)

    def test_side_reviewer_is_skipped_not_replaced(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "installed"], installed("codex"))
        with self.assertRaisesRegex(route.RouteError, "^SKIP"):
            route.resolve(r, "side-reviewer")

    def test_codex_roles_ask_the_user_when_missing(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "installed"], installed("claude"))
        with self.assertRaisesRegex(route.RouteError, "ask the user"):
            route.resolve(r, "implementer")

    def test_user_named_agent_wins(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "installed"], installed("codex", "claude"))
        c = route.resolve(r, "investigator", agent="claude")
        self.assertEqual((c.agent, c.model), ("claude", ""))


class ReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, name: str, data: object) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_envelope_is_always_required(self) -> None:
        verdict, problems, _ = report.check_file(self.write("r.json", {"summary": "x"}), None)
        self.assertEqual(verdict, "REPORT_BAD")
        self.assertTrue(any("missing session" in p for p in problems))

    def test_skill_schema_is_checked_with_the_envelope(self) -> None:
        schema = self.write("s.json", {"type": "object", "required": ["findings"],
                                        "properties": {"findings": {"type": "array", "items": {"type": "string"}}}})
        good = self.write("good.json", {"status": "done", "summary": "ok", "session": "abc", "findings": ["a"]})
        bad = self.write("bad.json", {"status": "maybe", "summary": "ok", "session": "abc", "findings": [1]})
        self.assertEqual(report.check_file(good, schema)[0], "REPORT_OK")
        verdict, problems, _ = report.check_file(bad, schema)
        self.assertEqual(verdict, "REPORT_BAD")
        self.assertEqual(len(problems), 2)

    def test_missing_and_invalid(self) -> None:
        self.assertEqual(report.check_file(self.dir / "none.json", None)[0], "REPORT_MISSING")
        broken = self.dir / "broken.json"
        broken.write_text("{", encoding="utf-8")
        self.assertEqual(report.check_file(broken, None)[0], "REPORT_BAD")


if __name__ == "__main__":
    unittest.main()
