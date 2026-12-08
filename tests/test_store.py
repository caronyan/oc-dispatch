from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ocd.store import Store, StoreError, Worker


class StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name))
        self.topic = self.store.new_topic("登录改造", "让登录更稳", "连续一周无登录失败报警", repos=["/repo", "/web"])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_topic_needs_a_done_signal(self) -> None:
        with self.assertRaises(StoreError):
            self.store.new_topic("x", "y", "  ")

    def test_ids_and_round_trip(self) -> None:
        second = self.store.new_topic("另一个", "p", "d")
        self.assertEqual((self.topic.id, second.id), ("t1", "t2"))
        self.store.add_task(self.topic, "research", "调研现状")
        loaded = self.store.load("t1")
        self.assertEqual(loaded.tasks["k1"].title, "调研现状")
        self.assertEqual(loaded.repos, ["/repo", "/web"])

    def test_a_task_works_on_one_of_the_topics_repos(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.add_task(self.topic, "dev", "前端", repo="/web")
        self.assertEqual(self.topic.repo_of("k1"), "/repo")
        self.assertEqual(self.topic.repo_of("k2"), "/web")
        with self.assertRaises(StoreError):
            self.store.add_task(self.topic, "dev", "别处", repo="/elsewhere")

    def test_unknown_kind_is_refused(self) -> None:
        with self.assertRaises(StoreError):
            self.store.add_task(self.topic, "deploy", "x")

    def test_dependencies_block_start_and_cycles_are_refused(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.add_task(self.topic, "dev", "开发", depends=["k1"])
        with self.assertRaises(StoreError):
            self.store.start_task(self.topic, "k2")
        with self.assertRaises(StoreError):
            self.store.edit_task(self.topic, "k1", depends=["k2"])
        self.assertEqual([t.id for t in self.store.ready(self.topic)], ["k1"])

    def test_only_drafts_can_be_edited(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1", chat="c1", item=3)
        with self.assertRaises(StoreError):
            self.store.edit_task(self.topic, "k1", title="改名")

    def test_finish_requires_released_workers_and_a_conclusion(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1")
        self.store.add_worker(self.topic, "k1", Worker(call="code", role="investigator", agent="codex", mode="read"))
        with self.assertRaises(StoreError):
            self.store.finish_task(self.topic, "k1", "结论", [])
        self.store.worker(self.topic, "k1", "code").released = True
        with self.assertRaises(StoreError):
            self.store.finish_task(self.topic, "k1", " ", [])
        task = self.store.finish_task(self.topic, "k1", "结论", [])
        self.assertEqual(task.status, "done")

    def test_a_live_call_cannot_be_launched_twice(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1")
        w = Worker(call="code", role="investigator", agent="codex", mode="read")
        self.store.add_worker(self.topic, "k1", w)
        with self.assertRaises(StoreError):
            self.store.add_worker(self.topic, "k1", Worker(call="code", role="investigator", agent="codex", mode="read"))

    def test_archive_guards_and_idle_question(self) -> None:
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1")
        with self.assertRaises(StoreError):
            self.store.archive(self.topic)
        self.assertFalse(self.store.should_ask_archive(self.topic, 7))
        self.store.finish_task(self.topic, "k1", "结论", [])
        later = self.topic.last_activity() + 8 * 86400
        self.assertTrue(self.store.should_ask_archive(self.topic, 7, at=later))
        self.assertFalse(self.store.should_ask_archive(self.topic, 7, at=later - 2 * 86400))
        self.store.archive(self.topic)
        self.assertEqual(self.store.load("t1").status, "archived")
        self.store.add_task(self.topic, "dev", "x")
        with self.assertRaises(StoreError):
            self.store.start_task(self.topic, "k2")

    def test_backlog(self) -> None:
        entry = self.store.add_backlog(self.topic, "顺便看看注册流程")
        self.assertEqual(entry.id, "b1")
        self.store.remove_backlog(self.topic, "b1")
        with self.assertRaises(StoreError):
            self.store.remove_backlog(self.topic, "b1")


if __name__ == "__main__":
    unittest.main()
