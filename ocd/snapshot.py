"""A commit of the working tree as it stands, untracked files included, without touching the
index, the branch or the files: fix, test and review workers start from it."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .runner import Runner, check


def snapshot(runner: Runner, repo: str) -> str:
    git_dir = check(runner, ["git", "-C", repo, "rev-parse", "--absolute-git-dir"]).strip()
    head = check(runner, ["git", "-C", repo, "rev-parse", "HEAD"]).strip()
    fd, index = tempfile.mkstemp(prefix="ocd-snap-", suffix=".index", dir=git_dir)
    os.close(fd)
    Path(index).unlink()
    env = ["env", f"GIT_INDEX_FILE={index}"]
    try:
        check(runner, [*env, "git", "-C", repo, "read-tree", "HEAD"])
        check(runner, [*env, "git", "-C", repo, "add", "-A"])
        tree = check(runner, [*env, "git", "-C", repo, "write-tree"]).strip()
    finally:
        Path(index).unlink(missing_ok=True)
    if tree == check(runner, ["git", "-C", repo, "rev-parse", "HEAD^{tree}"]).strip():
        return head
    return check(runner, ["git", "-C", repo, "commit-tree", tree, "-p", head, "-m", "workspace snapshot"]).strip()
