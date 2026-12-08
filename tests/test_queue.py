from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ocd import gc, launch, queue
from ocd.route import Choice
from ocd.store import Store, Worker
from tests.fakes import FakeRunner, ok

CHOICE = Choice("investigator-code", "codex", "gpt-6.1-sol", "sandbox", "xhigh")


class QueueTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(root / "userhome")
        self.store = Store(root / "home")
        self.topic = self.store.new_topic("t", "p", "d", repos=["/repo"])
        for kind in ("research", "test"):
            self.store.add_task(self.topic, kind, kind)
        self.store.start_task(self.topic, "k1", chat="chat-1")
        self.store.start_task(self.topic, "k2", chat="chat-2")
        cap = mock.patch("ocd.queue.limit", return_value=2)
        cap.start()
        self.addCleanup(cap.stop)

    def tearDown(self) -> None:
        if self.old_home is not None:
            os.environ["HOME"] = self.old_home
        self.tmp.cleanup()

    def fill(self) -> None:
        for call in ("a", "b"):
            self.store.add_worker(self.topic, "k1", Worker(call=call, role="investigator-code", agent="codex", mode="read"))
        # an owner worktree never takes a slot
        self.store.add_worker(self.topic, "k1", Worker(call="integration", role="owner", agent="owner", mode="write"))

    def test_launch_beyond_the_cap_is_queued_once(self) -> None:
        self.fill()
        self.assertEqual(queue.live_workers(self.store), 2)
        r = FakeRunner()
        for _ in range(2):
            with self.assertRaises(launch.Queued) as raised:
                launch.launch(self.store, r, self.topic, "k2", call="unit", role="tester", choice=CHOICE,
                              mode="read", spec="s", title="s")
            self.assertEqual(raised.exception.position, 1)
        self.assertFalse(r.called("orca", "terminal", "create"))
        self.assertEqual(len(queue.entries(self.store)), 1)

    def test_release_announces_the_oldest_queued_launch_to_its_owner_bot(self) -> None:
        self.fill()
        queue.enqueue(self.store, "t1", "k2", "unit")
        queue.enqueue(self.store, "t1", "k2", "e2e")
        r = FakeRunner()
        r.on(["orca", "orchestration", "send"], ok({"messageId": "m1"}))
        gc.release(self.store, r, self.store.load("t1"), "k1", "a")
        sends = r.called("orca", "orchestration", "send")
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0][sends[0].index("--to") + 1], "bot:Neon")
        self.assertEqual(sends[0][sends[0].index("--chat") + 1], "chat-2")
        self.assertIn("unit", sends[0][sends[0].index("--subject") + 1])
        self.assertEqual([e["call"] for e in queue.entries(self.store)], ["e2e"])

    def test_entries_of_ended_tasks_are_dropped(self) -> None:
        queue.enqueue(self.store, "t1", "k2", "unit")
        self.store.stop_task(self.topic, "k2", "不做了")
        self.assertEqual(queue.announce(self.store, FakeRunner()), [])
        self.assertEqual(queue.entries(self.store), [])


if __name__ == "__main__":
    unittest.main()
