from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ocd import retro
from ocd.store import Store
from tests.fakes import FakeRunner, ok


class RetroTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "home")
        self.topic = self.store.new_topic("登录改造", "p", "d")
        self.store.add_task(self.topic, "research", "调研")
        self.store.add_task(self.topic, "dev", "开发")
        self.store.start_task(self.topic, "k1", chat="chat-1")
        self.store.finish_task(self.topic, "k1", "旧流程有两处重试", [])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_digest_takes_finished_tasks_and_separates_caron_from_mail(self) -> None:
        r = FakeRunner()
        r.on(["orca", "agent", "read", "orca_session_id:chat-1"], ok({"entries": [
            {"role": "user", "text": "──── From: x (handoff) ────\n用 orca-dispatch-research 做 k1"},
            {"role": "assistant", "text": "好的"},
            {"role": "user", "text": "不要再派 Gemini 查代码了"}]}))
        out = Path(self.tmp.name) / "digest.md"
        keys = retro.digest(self.store, r, 14, False, out)
        self.assertEqual(keys, ["t1/k1"])
        text = out.read_text(encoding="utf-8")
        self.assertIn("旧流程有两处重试", text)
        self.assertIn("[caron] 不要再派 Gemini 查代码了", text)
        self.assertIn("[来信]", text)
        self.assertNotIn("好的", text)

    def test_marked_tasks_are_skipped(self) -> None:
        retro.mark(self.store, ["t1/k1"], "t1/k3")
        self.assertEqual(retro.pending(self.store, 14), [])
        self.assertEqual(len(retro.pending(self.store, 14, include_reviewed=True)), 1)


if __name__ == "__main__":
    unittest.main()
