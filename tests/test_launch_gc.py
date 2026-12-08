from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from ocd import gc, launch
from ocd.route import Choice
from ocd.runner import Result
from ocd.store import Store, Worker
from tests.fakes import FakeRunner, ok, text

REPO = "/work/repo"


def orca_repo(r: FakeRunner) -> None:
    r.on(["orca", "repo", "list"], ok({"repos": [{"id": "R1", "path": REPO}]}))
    r.on(["orca", "worktree", "list"], ok({"worktrees": [{"id": f"R1::{REPO}", "path": REPO, "isMainWorktree": True}]}))
    r.on(["orca", "terminal", "create"], ok({"terminal": {"handle": "term_1"}}))
    r.on(["orca", "orchestration", "worker-start"], ok({"dispatchId": "ctx_1"}))
    r.on(["orca", "repo", "add"], lambda a: ok({"repo": {"id": "S1", "path": a[a.index("--path") + 1]}}))


class LaunchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "home")
        self.topic = self.store.new_topic("t", "p", "d", repos=[REPO])
        self.store.add_task(self.topic, "research", "调研")
        self.store.start_task(self.topic, "k1", item=7)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_claude_worker_gets_model_and_effort(self) -> None:
        cmd = launch.agent_command(Choice("retro", "claude", "claude-opus-5-5", "weak", "medium"), "/s", "/r", "medium")
        self.assertIn("--model claude-opus-5-5", cmd)
        self.assertIn("--effort medium", cmd)
        self.assertTrue(cmd.startswith("cd /s && claude"))

    def test_codex_read_runs_sandboxed_in_scratch_with_reports_writable(self) -> None:
        cmd = launch.agent_command(Choice("investigator", "codex", "", "sandbox"), "/s", "/r", "high")
        self.assertIn("--sandbox workspace-write", cmd)
        self.assertIn("sandbox_workspace_write.network_access=true", cmd)
        self.assertIn("-C /s", cmd)
        self.assertIn("--add-dir /r", cmd)
        self.assertNotIn("dangerously", cmd)

    def test_read_launch_answers_trust_links_the_item_and_records_first(self) -> None:
        r = FakeRunner()
        orca_repo(r)
        screens = iter(["Trust this folder? ... 1. Trust and continue", "› Ask Codex to do anything"])
        r.on(["orca", "terminal", "read"], lambda _a: text(next(screens)))
        w = launch.launch(self.store, r, self.topic, "k1", call="code", role="investigator",
                          choice=Choice("investigator", "codex", "", "sandbox"), mode="read",
                          spec="读一下登录流程", title="登录流程")
        self.assertTrue(r.called("orca", "terminal", "send"))
        start = r.called("orca", "orchestration", "worker-start")[0]
        self.assertEqual(start[start.index("--item") + 1], "7")
        self.assertEqual(start[start.index("--terminal") + 1], "term_1")
        spec = Path(start[start.index("--spec-file") + 1]).read_text(encoding="utf-8")
        self.assertIn("读一下登录流程", spec)
        self.assertIn("$CODEX_THREAD_ID", spec)
        self.assertIn(w.report, spec)
        self.assertTrue(Path(w.scratch).is_dir())
        saved = self.store.worker(self.store.load("t1"), "k1", "code")
        self.assertEqual((saved.dispatch, saved.terminal), ("ctx_1", "term_1"))
        # The terminal lives in the scratch folder project, never on the repo's workspace,
        # so Orca does not attach the repo's open pull requests to a read worker.
        term = r.called("orca", "terminal", "create")[0]
        host = term[term.index("--worktree") + 1]
        self.assertTrue(host.startswith("id:S1::"), host)
        self.assertTrue(r.called("orca", "worktree", "set"))

    def test_antigravity_trust_screen_is_answered_too(self) -> None:
        r = FakeRunner()
        orca_repo(r)
        screens = iter(["Do you trust the contents of this project?\n> Yes, I trust this folder",
                        "Auto is now the default agent mode\nesc to dismiss", "ready"])
        r.on(["orca", "terminal", "read"], lambda _a: text(next(screens)))
        launch.launch(self.store, r, self.topic, "k1", call="web", role="investigator",
                      choice=Choice("investigator", "antigravity", "gemini-4-neon", "weak"), mode="read",
                      spec="s", title="s")
        sends = r.called("orca", "terminal", "send")
        self.assertEqual(len(sends), 2)
        self.assertIn("\x1b", sends[1])

    def test_write_launch_creates_a_child_worktree(self) -> None:
        r = FakeRunner()
        orca_repo(r)
        r.on(["orca", "worktree", "create"], ok({"worktree": {
            "id": "R1::/wt/ocd-t1-k1-t1", "path": "/wt/ocd-t1-k1-t1", "branch": "refs/heads/ocd-t1-k1-t1", "head": "abc"}}))
        r.on(["orca", "terminal", "read"], text("› ready"))
        w = launch.launch(self.store, r, self.topic, "k1", call="T1", role="implementer",
                          choice=Choice("implementer", "codex", "", "sandbox"), mode="write", spec="改", title="改")
        create = r.called("orca", "worktree", "create")[0]
        self.assertIn("--parent-worktree", create)
        self.assertEqual((w.branch, w.base, w.worktree_path), ("ocd-t1-k1-t1", "abc", "/wt/ocd-t1-k1-t1"))
        term = r.called("orca", "terminal", "create")[0]
        self.assertEqual(term[term.index("--worktree") + 1], "id:R1::/wt/ocd-t1-k1-t1")

    def test_owner_worktree_is_recorded_for_reclamation(self) -> None:
        r = FakeRunner()
        orca_repo(r)
        r.on(["orca", "worktree", "create"], ok({"worktree": {
            "id": "R1::/wt/ocd-t1-k1-integration", "path": "/wt/ocd-t1-k1-integration",
            "branch": "refs/heads/u/ocd-t1-k1-integration", "head": "base1"}}))
        w = launch.owner_worktree(self.store, r, self.topic, "k1", call="integration", base="main")
        create = r.called("orca", "worktree", "create")[0]
        self.assertEqual(create[create.index("--base-branch") + 1], "main")
        self.assertFalse(r.called("orca", "terminal", "create"))
        saved = self.store.worker(self.store.load("t1"), "k1", "integration")
        self.assertEqual((saved.agent, saved.branch, saved.released), ("owner", "u/ocd-t1-k1-integration", False))
        self.assertEqual(w.base, "base1")

    def test_launch_refuses_a_task_that_is_not_open(self) -> None:
        self.store.add_task(self.topic, "dev", "draft")
        with self.assertRaises(launch.LaunchError):
            launch.launch(self.store, FakeRunner(), self.topic, "k2", call="x", role="implementer",
                          choice=Choice("implementer", "codex", "", "sandbox"), mode="read", spec="s", title="s")


class GcTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(root / "userhome")
        self.store = Store(root / "home")
        self.topic = self.store.new_topic("t", "p", "d", repos=[REPO])
        self.store.add_task(self.topic, "dev", "开发")
        self.store.start_task(self.topic, "k1")
        self.wt = root / "wt"
        self.wt.mkdir()

    def tearDown(self) -> None:
        if self.old_home is not None:
            os.environ["HOME"] = self.old_home
        self.tmp.cleanup()

    def add_writer(self, session: str = "") -> Worker:
        w = Worker(call="T1", role="implementer", agent="codex", mode="write", terminal="term_9",
                   worktree="R1::wt", worktree_path=str(self.wt), branch="ocd-t1-k1-t1", base="abc", session=session)
        self.store.add_worker(self.topic, "k1", w)
        return w

    def test_unmerged_work_is_kept_unless_merged_or_discarded(self) -> None:
        self.add_writer()
        r = FakeRunner()
        r.on(["git", "-C", str(self.wt), "rev-list"], text("2\n"))
        with self.assertRaisesRegex(gc.ReleaseError, "2 commit"):
            gc.release(self.store, r, self.topic, "k1", "T1")
        r.on(["orca", "worktree", "rm"], ok({"removed": True}))
        done = gc.release(self.store, r, self.topic, "k1", "T1", merged=True)
        self.assertTrue(any(d.startswith("branch") for d in done))
        self.assertTrue(r.called("git", "-C", REPO, "branch", "-D", "ocd-t1-k1-t1"))
        self.assertTrue(self.store.worker(self.store.load("t1"), "k1", "T1").released)

    def test_codex_session_and_its_leftovers_are_deleted(self) -> None:
        home = Path(os.environ["HOME"]) / ".codex-api"
        for sub in ("shell_snapshots", "tui-thread-reference-capabilities"):
            (home / sub).mkdir(parents=True)
            (home / sub / "sess-1.sh").write_text("x")
        self.add_writer(session="sess-1")
        r = FakeRunner()
        r.on(["orca", "worktree", "rm"], ok({"removed": True}))
        gc.release(self.store, r, self.topic, "k1", "T1", discard=True)
        self.assertTrue(r.called("codex", "delete", "--force", "sess-1"))
        self.assertFalse(list(home.rglob("*sess-1*")))

    def test_sweep_finds_unreleased_workers_of_ended_tasks_and_orphan_scratch(self) -> None:
        self.store.add_worker(self.topic, "k1", Worker(call="code", role="investigator", agent="codex", mode="read"))
        r = FakeRunner()
        self.assertEqual(gc.sweep(self.store, r).findings, [])
        self.store.stop_task(self.topic, "k1", "不做了")
        (self.store.home / "scratch" / "ocd-stale").mkdir(parents=True)
        rep = gc.sweep(self.store, r)
        kinds = sorted((f.kind, f.safe) for f in rep.findings)
        self.assertEqual(kinds, [("scratch", True), ("worker", True)])
        gc.apply_safe(self.store, r, rep)
        self.assertEqual(gc.sweep(self.store, r).findings, [])

    def test_the_main_worktree_and_unrelated_ocd_named_dirs_are_never_swept(self) -> None:
        r = FakeRunner()
        main = "/work/ocd-demo"
        r.on(["git", "-C", REPO, "worktree", "list"], text(
            f"worktree {main}\nbranch refs/heads/main\n\nworktree /wt/ocd-notes\nbranch refs/heads/notes\n"))
        self.assertEqual(gc.sweep(self.store, r).findings, [])

    def test_orphan_worktree_with_commits_needs_a_decision(self) -> None:
        r = FakeRunner()
        orphan = "/wt/ocd-t9-k1-x"
        r.on(["git", "-C", REPO, "worktree", "list"], text(f"worktree {REPO}\nbranch refs/heads/main\n\nworktree {orphan}\nbranch refs/heads/ocd-t9-k1-x\n"))
        r.on(["git", "-C", REPO, "rev-list"], text("1\n"))
        rep = gc.sweep(self.store, r)
        self.assertEqual([(f.kind, f.target, f.safe) for f in rep.findings], [("worktree", orphan, False)])


if __name__ == "__main__":
    unittest.main()
