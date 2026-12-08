"""Reclaiming what workers leave behind: terminals, worktrees, branches, scratch dirs, sessions.

`release` is the normal path, run by the owner right after accepting a worker. `sweep` is the
backstop: it finds what no live worker accounts for and sorts it into what is safe to delete
(no unmerged change can be lost) and what needs the user's decision.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import queue
from .route import agent_home
from .runner import CommandError, Runner, orca_json
from .store import ENDED, Store, Topic, Worker

# Worktrees ocd creates are named ocd-<topic>-<task>-<call>; nothing else is ever swept.
OWNED = re.compile(r"^ocd-t\d+-k\d+-")


class ReleaseError(Exception):
    pass


def unmerged_work(runner: Runner, worker: Worker) -> list[str]:
    """What would be lost by deleting this worker's worktree and branch."""
    found: list[str] = []
    if worker.worktree_path and Path(worker.worktree_path).exists():
        status = runner.run(["git", "-C", worker.worktree_path, "status", "--porcelain"]).out.strip()
        if status:
            found.append(f"uncommitted changes in {worker.worktree_path}")
    if worker.branch and worker.base and worker.worktree_path and Path(worker.worktree_path).exists():
        ahead = runner.run(["git", "-C", worker.worktree_path, "rev-list", "--count", f"{worker.base}..{worker.branch}"]).out.strip()
        if ahead not in ("", "0"):
            found.append(f"{ahead} commit(s) on {worker.branch} beyond its base")
    return found


def delete_session(runner: Runner, agent: str, session: str) -> list[str]:
    """Delete one agent session and the files its CLI leaves behind; returns what was removed."""
    if not session:
        return []
    removed: list[str] = []
    home = agent_home(agent)
    if agent == "codex":
        res = runner.run(["codex", "delete", "--force", session])
        if res.code == 0:
            removed.append(f"codex session {session}")
        for sub in ("tui-thread-reference-capabilities", "shell_snapshots", "thread-writer-locks"):
            for leftover in (home / sub).glob(f"*{session}*"):
                leftover.unlink(missing_ok=True)
    elif agent == "antigravity":
        for path in [home / "brain" / session, home / "conversations" / f"{session}.db"]:
            if path.is_dir():
                shutil.rmtree(path)
                removed.append(str(path))
            elif path.exists():
                path.unlink()
                removed.append(str(path))
    elif agent == "claude":
        for path in (home / "projects").glob(f"*/{session}.jsonl"):
            path.unlink()
            removed.append(str(path))
    return removed


def release(store: Store, runner: Runner, topic: Topic, task_id: str, call: str, *,
            merged: bool = False, discard: bool = False) -> list[str]:
    """Close the worker's terminal, delete its worktree, branch, scratch dir and session.

    A worktree with work not yet merged is kept unless the owner says it was merged (squash
    merges leave no trace git can check) or explicitly discards it.
    """
    worker = store.worker(topic, task_id, call)
    if worker.released:
        return []
    if worker.mode == "write" and not (merged or discard):
        pending = unmerged_work(runner, worker)
        if pending:
            raise ReleaseError("; ".join(pending) + ". Merge it and pass --merged, or pass --discard to drop it")
    done: list[str] = []
    if worker.terminal:
        res = runner.run(["orca", "terminal", "close", "--terminal", worker.terminal, "--json"])
        if res.code == 0:
            done.append(f"terminal {worker.terminal}")
    if worker.worktree:
        try:
            orca_json(runner, ["worktree", "rm", "--worktree", f"id:{worker.worktree}", "--force"])
            done.append(f"worktree {worker.worktree_path}")
        except CommandError as err:
            if worker.worktree_path and Path(worker.worktree_path).exists():
                raise ReleaseError(f"could not remove worktree {worker.worktree_path}: {err}") from err
    if worker.branch:
        repo = worker.repo or topic.repo_of(task_id)
        res = runner.run(["git", "-C", repo, "branch", "-D", worker.branch])
        if res.code == 0:
            done.append(f"branch {worker.branch}")
    if worker.scratch and Path(worker.scratch).exists():
        shutil.rmtree(worker.scratch)
        done.append(f"scratch {worker.scratch}")
    done += delete_session(runner, worker.agent, worker.session)
    worker.released = True
    store.save(topic)
    done += [f"slot announced to {told}" for told in queue.announce(store, runner)]
    return done


@dataclass
class Finding:
    kind: str
    target: str
    why: str
    safe: bool
    topic: str = ""
    task: str = ""
    call: str = ""


@dataclass
class SweepReport:
    findings: list[Finding] = field(default_factory=list)

    def safe(self) -> list[Finding]:
        return [f for f in self.findings if f.safe]

    def needs_decision(self) -> list[Finding]:
        return [f for f in self.findings if not f.safe]


def sweep(store: Store, runner: Runner, topic_id: str = "") -> SweepReport:
    report = SweepReport()
    topics = [store.load(topic_id)] if topic_id else store.topics()
    known_worktrees: set[str] = set()
    known_scratch: set[str] = set()
    repos: set[str] = set()
    for topic in topics:
        repos.update(topic.repos)
        for task in topic.tasks.values():
            for w in task.workers:
                if w.repo:
                    repos.add(w.repo)
                if w.worktree_path:
                    known_worktrees.add(str(Path(w.worktree_path).resolve()) if Path(w.worktree_path).exists() else w.worktree_path)
                if w.scratch:
                    known_scratch.add(w.scratch)
                if w.released or task.status not in ENDED:
                    continue
                pending = unmerged_work(runner, w) if w.mode == "write" else []
                report.findings.append(Finding(
                    "worker", f"{topic.id}/{task.id}/{w.call}",
                    "Task ended but the worker was never released" + (f" ({'; '.join(pending)})" if pending else ""),
                    safe=not pending, topic=topic.id, task=task.id, call=w.call))
    if not topic_id:
        scratch_root = store.home / "scratch"
        if scratch_root.exists():
            for d in scratch_root.iterdir():
                if str(d) not in known_scratch:
                    report.findings.append(Finding("scratch", str(d), "no Task records this scratch dir", safe=True))
        for repo in sorted(repos):
            report.findings += _orphan_worktrees(runner, repo, known_worktrees)
    return report


def _orphan_worktrees(runner: Runner, repo: str, known: set[str]) -> list[Finding]:
    found: list[Finding] = []
    res = runner.run(["git", "-C", repo, "worktree", "list", "--porcelain"])
    if res.code != 0:
        return found
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in res.out.splitlines() + [""]:
        if not line:
            if current:
                entries.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    # The first entry is the repo's main worktree: never a candidate, whatever its name.
    for entry in entries[1:]:
        path = entry.get("worktree", "")
        branch = entry.get("branch", "").removeprefix("refs/heads/")
        if not OWNED.match(Path(path).name) or path in known:
            continue
        dirty = runner.run(["git", "-C", path, "status", "--porcelain"]).out.strip()
        ahead = runner.run(["git", "-C", repo, "rev-list", "--count", f"HEAD..{branch}"]).out.strip() if branch else "0"
        safe = not dirty and ahead in ("", "0")
        why = "no Task records this worktree" + ("" if safe else f" (uncommitted: {bool(dirty)}, commits not on HEAD: {ahead})")
        found.append(Finding("worktree", path, why, safe=safe))
    return found


def apply_safe(store: Store, runner: Runner, report: SweepReport) -> list[str]:
    done: list[str] = []
    for f in report.safe():
        if f.kind == "worker":
            topic = store.load(f.topic)
            done += release(store, runner, topic, f.task, f.call)
        elif f.kind == "scratch":
            shutil.rmtree(f.target, ignore_errors=True)
            done.append(f"scratch {f.target}")
        elif f.kind == "worktree":
            branch = _branch_of(runner, f.target)
            repo = runner.run(["git", "-C", f.target, "rev-parse", "--path-format=absolute", "--git-common-dir"]).out.strip()
            orca_json(runner, ["worktree", "rm", "--worktree", f"path:{f.target}", "--force"])
            done.append(f"worktree {f.target}")
            if branch:
                runner.run(["git", "-C", str(Path(repo).parent), "branch", "-D", branch])
                done.append(f"branch {branch}")
    return done


def _branch_of(runner: Runner, path: str) -> str:
    return runner.run(["git", "-C", path, "rev-parse", "--abbrev-ref", "HEAD"]).out.strip().replace("HEAD", "")


def as_rows(report: SweepReport) -> list[dict[str, Any]]:
    return [f.__dict__ for f in report.findings]
