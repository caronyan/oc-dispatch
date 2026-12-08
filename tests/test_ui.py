from __future__ import annotations

import json
import unittest
from unittest import mock

from ocd import ui
from ocd.runner import Result
from tests.fakes import FakeRunner


def state(*lines: str) -> Result:
    tree = "\n".join(f"{i} {s}" for i, s in enumerate(lines, start=10))
    return Result(0, json.dumps({"ok": True, "result": {"snapshot": {"treeText": tree}}}), "")


class CloseChatTest(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch("ocd.ui.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_closes_only_after_the_active_tab_is_that_chat(self) -> None:
        r = FakeRunner()
        screens = iter([
            state("button (expanded) Collapse Bots", "button t3·k1 调研：现状 · Side chat · 1h", "button Home Chat · now"),
            state("sortable t3·k1 调研：现状, Side chat: a separate topic"),
            state("heading Stop the agent in this chat?", "button Cancel", "button Stop agent"),
            state("button (expanded) Collapse Bots", "button Home Chat · now"),
        ])
        r.on(["orca", "computer", "get-app-state"], lambda _a: next(screens))
        r.on(["orca", "computer", "click"], Result(0, '{"ok": true}', ""))
        self.assertEqual(ui.close_chat(r, "t3·k1"), "closed")
        click = r.called("orca", "computer", "click")[0]
        self.assertEqual(click[click.index("--element-index") + 1], "11")
        self.assertEqual(len(r.called("orca", "computer", "hotkey")), 1)
        clicks = r.called("orca", "computer", "click")
        self.assertEqual(clicks[1][clicks[1].index("--element-index") + 1], "12")  # Stop agent

    def test_never_presses_close_when_another_tab_is_active(self) -> None:
        r = FakeRunner()
        sidebar = state("button (expanded) Collapse Bots", "button t3·k1 调研：现状 · Side chat · 1h")
        other = state("sortable cc-herdr-dispatch-xx 迁移 Orca 方案")
        screens = iter([sidebar, other] * 6)
        r.on(["orca", "computer", "get-app-state"], lambda _a: next(screens))
        r.on(["orca", "computer", "click"], Result(0, '{"ok": true}', ""))
        self.assertEqual(ui.close_chat(r, "t3·k1"), "failed")
        self.assertFalse(r.called("orca", "computer", "hotkey"))

    def test_absent_chat_is_reported_without_clicking(self) -> None:
        r = FakeRunner()
        r.on(["orca", "computer", "get-app-state"], state("button (expanded) Collapse Bots", "button Home Chat · now"))
        self.assertEqual(ui.close_chat(r, "t3·k9"), "absent")
        self.assertFalse(r.called("orca", "computer", "click"))


class HiddenSidebarTest(unittest.TestCase):
    def test_a_dialog_hiding_the_sidebar_is_not_taken_for_absence(self) -> None:
        with mock.patch("ocd.ui.time.sleep"):
            r = FakeRunner()
            r.on(["orca", "computer", "get-app-state"], state("heading Something else"))
            self.assertEqual(ui.close_chat(r, "t3·k2"), "failed")


if __name__ == "__main__":
    unittest.main()
