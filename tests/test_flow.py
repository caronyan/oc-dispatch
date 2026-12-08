from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from ocd import cli, config, flow
from ocd.store import KINDS, Store, StoreError
from tests.fakes import FakeRunner


class FlowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / "home")
        self.topic = self.store.new_topic("登录改造", "让登录更稳", "一周无报警")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *argv: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(list(argv), store=self.store, runner=FakeRunner())
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def test_every_kind_has_a_gate_and_suggestions_name_real_kinds(self) -> None:
        table = config.load()
        self.assertEqual(set(table["tasks"]), set(KINDS))
        for kind in KINDS:
            self.assertIn(table["tasks"][kind]["gate"], ("auto", "ask"))
            for nxt, _why in flow.suggestions(kind, table):
                self.assertIn(nxt, KINDS)

    def test_code_changing_kinds_ask_first(self) -> None:
        self.assertEqual(flow.gate("dev"), "ask")
        self.assertEqual(flow.gate("research"), "auto")

    def test_artifacts_outside_the_task_are_copied_in_and_passed_downstream(self) -> None:
        plan = self.root / "worktree" / "plan.md"
        plan.parent.mkdir()
        plan.write_text("# 方案", encoding="utf-8")
        self.store.add_task(self.topic, "design", "出方案")
        self.store.add_task(self.topic, "dev", "开发", depends=["k1"])
        self.store.start_task(self.topic, "k1")
        task = self.store.finish_task(self.topic, "k1", "采用方案 A", [str(plan)])
        kept = Path(task.artifacts[0])
        self.assertTrue(kept.is_relative_to(self.store.task_dir("t1", "k1").resolve()))
        plan.unlink()
        self.assertEqual(kept.read_text(encoding="utf-8"), "# 方案")
        ups = self.store.inputs(self.topic, "k2")
        self.assertEqual([(u.id, u.artifacts) for u in ups], [("k1", [str(kept)])])

    def test_missing_artifact_is_refused(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1")
        with self.assertRaises(StoreError):
            self.store.finish_task(self.topic, "k1", "结论", [str(self.root / "nope.md")])

    def test_finish_reports_ready_tasks_with_their_gate_and_suggests_next_kinds(self) -> None:
        self.run_cli("task", "add", "t1", "--kind", "design", "--title", "出方案")
        self.run_cli("task", "add", "t1", "--kind", "dev", "--title", "开发", "--depends", "k1")
        self.run_cli("task", "add", "t1", "--kind", "report", "--title", "分享方案", "--depends", "k1")
        self.run_cli("task", "start", "t1", "k1")
        out = self.run_cli("task", "finish", "t1", "k1", "--conclusion", "采用方案 A")
        self.assertIn("READY=k2:dev:ask,k3:report:auto", out)
        self.assertIn("SUGGEST=review:", out)
        inputs = self.run_cli("task", "inputs", "t1", "k2")
        self.assertIn("结论：采用方案 A", inputs)

    def test_board_lists_tasks_states_and_what_can_start(self) -> None:
        self.store.add_task(self.topic, "research", "调研现状")
        self.store.add_task(self.topic, "design", "出方案", depends=["k1"])
        self.store.start_task(self.topic, "k1")
        self.store.finish_task(self.topic, "k1", "旧流程有两处重试\n细节略", [])
        text = flow.board(self.store, self.store.load("t1"))
        self.assertIn("- [x] k1 调研：调研现状（已完成）", text)
        self.assertIn("结论：旧流程有两处重试", text)
        self.assertNotIn("细节略", text)
        self.assertIn("k2（自动开始）", text)
        self.assertIn("怎样算达成：一周无报警", text)


if __name__ == "__main__":
    unittest.main()
