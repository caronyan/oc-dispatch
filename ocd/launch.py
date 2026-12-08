"""Starting a worker with the permissions its mode needs, linked to the Task's item.

Orca's own `worker-start --agent` runs Codex and Antigravity with every safeguard off, and a
Codex in its read-only sandbox cannot reach Orca to report. So every worker gets its own
terminal with an explicit command, and the task is handed to that terminal:

- read:  Codex in its workspace-write sandbox with network on (to reach Orca), working in a
         scratch directory; the repo is readable, not writable. Its terminal is hosted on the
         scratch folder project (see scratch_host).
- write: the same sandbox in a new child worktree; only that worktree is writable.
- Antigravity and Claude have no sandbox ("weak"): they run in the same directory a Codex
  worker would, bound only by the task's rules.
The report directory is added as a writable root, so reports never land in a worktree.
"""
from __future__ import annotations

import shlex
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import queue
from .route import Choice
from .runner import Runner, check, orca_json
from .store import Store, Topic, Worker

# The one-time "trust this folder?" screens, whose first option is "trust": Codex asks once per
# repo, Antigravity once per directory (so every scratch dir).
TRUST_PROMPTS = ("Trust this folder", "Do you trust the contents of this project")
# One-time notices an agent shows over its prompt until dismissed with Escape (Antigravity's
# "Auto is now the default agent mode ... esc to dismiss"); Orca waits on them as not ready.
DISMISS_PROMPTS = ("esc to dismiss",)
SCRATCH_NAME = "派发临时目录"
SESSION_ENV = {"codex": "CODEX_THREAD_ID", "antigravity": "ANTIGRAVITY_CONVERSATION_ID", "claude": "CLAUDE_CODE_SESSION_ID"}


class LaunchError(Exception):
    pass


class Queued(Exception):
    """The global worker cap is reached; the launch waits in the queue."""

    def __init__(self, call: str, position: int, running: int, cap: int) -> None:
        super().__init__(f"{running} workers are running, the cap is {cap}; {call} is number {position} in the queue")
        self.call = call
        self.position = position


@dataclass
class RepoHost:
    repo_id: str
    worktree_id: str
    path: str


def find_repo(runner: Runner, repo_path: str) -> RepoHost:
    """The Orca repo and its main workspace for a checkout path."""
    want = str(Path(repo_path).expanduser().resolve())
    for repo in orca_json(runner, ["repo", "list"]).get("repos", []):
        if str(Path(repo.get("path", "")).resolve()) == want:
            rid = str(repo["id"])
            for wt in orca_json(runner, ["worktree", "list", "--repo", f"id:{rid}"]).get("worktrees", []):
                if wt.get("isMainWorktree") or str(Path(wt.get("path", "")).resolve()) == want:
                    return RepoHost(rid, str(wt["id"]), want)
            raise LaunchError(f"Orca knows repo {want} but lists no main workspace for it")
    raise LaunchError(f"{want} is not an Orca project; add it with `orca repo add --path {want}`")


def scratch_host(store: Store, runner: Runner) -> str:
    """The Orca folder workspace that hosts read workers' terminals.

    Read workers run outside every repo; hosting their terminals on a repo's workspace would
    make Orca attach that repo's open pull requests to them, which then blocks closing the item.
    """
    root = store.home / "scratch"
    root.mkdir(parents=True, exist_ok=True)
    want = str(root.resolve())
    for repo in orca_json(runner, ["repo", "list"]).get("repos", []):
        if str(Path(repo.get("path", "")).resolve()) == want:
            return f"{repo['id']}::{repo['path']}"
    added = orca_json(runner, ["repo", "add", "--path", want, "--kind", "folder"])["repo"]
    host = f"{added['id']}::{added['path']}"
    runner.run(["orca", "worktree", "set", "--worktree", f"id:{host}", "--display-name", SCRATCH_NAME, "--json"])
    return host


def agent_command(choice: Choice, workdir: str, reports_dir: str, effort: str) -> str:
    q = shlex.quote
    if choice.agent == "codex":
        parts = ["codex", "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
                 "-C", q(workdir), "--add-dir", q(reports_dir), "--ask-for-approval", "never"]
        if choice.model:
            parts += ["-m", q(choice.model)]
        if effort:
            parts += ["-c", q(f'model_reasoning_effort="{effort}"')]
        return " ".join(parts)
    if choice.agent == "antigravity":
        parts = ["agy", "--dangerously-skip-permissions"]
        if choice.model:
            parts += ["--model", q(choice.model)]
        if effort:
            parts += ["--effort", q(effort)]
        return f"cd {q(workdir)} && " + " ".join(parts)
    if choice.agent == "claude":
        parts = ["claude", "--dangerously-skip-permissions", "--add-dir", q(reports_dir)]
        if choice.model:
            parts += ["--model", q(choice.model)]
        if effort:
            parts += ["--effort", q(effort)]
        return f"cd {q(workdir)} && " + " ".join(parts)
    raise LaunchError(f"no launch recipe for agent {choice.agent}")


def report_rules(choice: Choice, report: str, schema: str | None) -> str:
    env = SESSION_ENV.get(choice.agent, "")
    lines = [
        "",
        "=== 回报要求 ===",
        f"做完后把回报写成一个 JSON 文件：{report}（这个目录可写）。",
        "回报必须包含三个字段：status（done / partial / blocked）、summary（几句话的结论）、"
        f"session（运行 `echo ${env}` 得到的会话编号）。",
    ]
    if schema:
        lines.append(f"其余字段按这份 JSON Schema 写：{schema}")
    lines += [
        "回报和你写的所有说明都用中文。",
        "写完回报文件后，按任务前言的要求报告完成（worker_done），报告里写一句结论和回报文件路径。",
        "只在任务范围内干活；需要别人做的事写进回报，不要自己启动别的 agent。",
    ]
    return "\n".join(lines)


def wait_ready(runner: Runner, handle: str) -> None:
    """Wait for the agent's prompt, answering a one-time folder trust question and dismissing
    one-time notices on the way."""
    for _ in range(4):
        runner.run(["orca", "terminal", "wait", "--terminal", handle, "--for", "tui-idle", "--timeout-ms", "45000", "--json"])
        screen = runner.run(["orca", "terminal", "read", "--terminal", handle, "--screen"]).out
        if any(p in screen for p in TRUST_PROMPTS):
            check(runner, ["orca", "terminal", "send", "--terminal", handle, "--enter", "--json"])
            time.sleep(2)
            continue
        if any(p in screen for p in DISMISS_PROMPTS):
            check(runner, ["orca", "terminal", "send", "--terminal", handle, "--text", "\x1b", "--json"])
            time.sleep(1)
            continue
        return
    raise LaunchError(f"terminal {handle} did not reach the agent prompt; read it with `orca terminal read --terminal {handle} --screen`")


def launch(store: Store, runner: Runner, topic: Topic, task_id: str, *, call: str, role: str,
           choice: Choice, mode: str, spec: str, title: str, schema: str | None = None,
           effort: str = "", repo_path: str = "", base: str = "") -> Worker:
    task = topic.task(task_id)
    if task.status not in ("running", "waiting"):
        raise LaunchError(f"{task_id} is {task.status}; start it with `ocd task start` first")
    if mode not in ("read", "write"):
        raise LaunchError("mode is read or write")
    running, cap = queue.live_workers(store), queue.limit()
    if running >= cap:
        raise Queued(call, queue.enqueue(store, topic.id, task_id, call), running, cap)
    queue.drop(store, topic.id, task_id, call)
    reports_dir = store.task_dir(topic.id, task_id) / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report = str(reports_dir / f"{call}.json")
    slug = f"ocd-{topic.id}-{task_id}-{call}".lower()
    worker = Worker(call=call, role=role, agent=choice.agent, model=choice.model, mode=mode, report=report,
                    repo=repo_path or topic.repo_of(task_id))

    if mode == "read":
        scratch = store.home / "scratch" / slug
        scratch.mkdir(parents=True, exist_ok=True)
        worker.scratch = str(scratch)
        workdir, term_host = str(scratch), scratch_host(store, runner)
    else:
        host = find_repo(runner, repo_path or topic.repo_of(task_id))
        created: dict[str, Any] = orca_json(runner, [
            "worktree", "create", "--repo", f"id:{host.repo_id}", "--name", slug,
            "--parent-worktree", f"id:{host.worktree_id}", "--setup", "skip",
            *(["--base-branch", base] if base else [])])["worktree"]
        worker.worktree = str(created["id"])
        worker.worktree_path = str(created["path"])
        worker.branch = str(created.get("branch", "")).removeprefix("refs/heads/")
        worker.base = str(created.get("head", ""))
        workdir, term_host = worker.worktree_path, worker.worktree

    command = agent_command(choice, workdir, str(reports_dir), effort or choice.effort)
    term = orca_json(runner, ["terminal", "create", "--worktree", f"id:{term_host}", "--title", slug, "--command", command])
    worker.terminal = str(term["terminal"]["handle"])
    # Record the worker before anything else can fail, so `ocd gc` finds what was created.
    store.add_worker(topic, task_id, worker)
    wait_ready(runner, worker.terminal)

    spec_file = store.task_dir(topic.id, task_id) / f"{call}.spec.md"
    spec_file.write_text(spec.rstrip() + "\n" + report_rules(choice, report, schema) + "\n", encoding="utf-8")
    args = ["orchestration", "worker-start", "--environment", "local", "--terminal", worker.terminal,
            "--spec-file", str(spec_file), "--task-title", title]
    if task.item is not None:
        args += ["--item", str(task.item)]
    started = orca_json(runner, args)
    worker.dispatch = str(started.get("dispatchId", ""))
    store.save(topic)
    return worker


def owner_worktree(store: Store, runner: Runner, topic: Topic, task_id: str, *, call: str,
                   base: str = "", repo_path: str = "") -> Worker:
    """A child worktree the owner works in itself (dev's integration branch). It is recorded like
    a worker, with no terminal or session, so `ocd worker release` and `ocd gc` reclaim it too."""
    task = topic.task(task_id)
    if task.status not in ("running", "waiting"):
        raise LaunchError(f"{task_id} is {task.status}; start it with `ocd task start` first")
    host = find_repo(runner, repo_path or topic.repo_of(task_id))
    slug = f"ocd-{topic.id}-{task_id}-{call}".lower()
    created: dict[str, Any] = orca_json(runner, [
        "worktree", "create", "--repo", f"id:{host.repo_id}", "--name", slug,
        "--parent-worktree", f"id:{host.worktree_id}", "--setup", "skip",
        *(["--base-branch", base] if base else [])])["worktree"]
    worker = Worker(call=call, role="owner", agent="owner", mode="write", repo=host.path,
                    worktree=str(created["id"]), worktree_path=str(created["path"]),
                    branch=str(created.get("branch", "")).removeprefix("refs/heads/"),
                    base=str(created.get("head", "")))
    store.add_worker(topic, task_id, worker)
    return worker

