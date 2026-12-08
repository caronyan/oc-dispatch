from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from ocd.runner import SubprocessRunner
from ocd.snapshot import snapshot


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


class SnapshotTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / "a.txt").write_text("one\n")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_clean_tree_is_head(self) -> None:
        self.assertEqual(snapshot(SubprocessRunner(), str(self.repo)), git(self.repo, "rev-parse", "HEAD"))

    def test_changes_and_untracked_files_are_captured_without_touching_the_index(self) -> None:
        (self.repo / "a.txt").write_text("two\n")
        (self.repo / "new.txt").write_text("fresh\n")
        snap = snapshot(SubprocessRunner(), str(self.repo))
        self.assertEqual(git(self.repo, "show", f"{snap}:a.txt"), "two")
        self.assertEqual(git(self.repo, "show", f"{snap}:new.txt"), "fresh")
        self.assertIn("?? new.txt", git(self.repo, "status", "--porcelain"))
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), "")


if __name__ == "__main__":
    unittest.main()
