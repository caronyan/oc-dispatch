"""Local Topic records: the first implementation of the Topic protocol.

One directory per Topic under ``$OCD_HOME/topics/<id>/``: ``topic.json`` holds the Topic,
its backlog and its Tasks; ``tasks/<k>/`` holds each Task's reports and artifacts. What
people look at (status, decisions, progress comments) also lives on the Orca bot items whose
numbers are stored here; this module never talks to Orca.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

KINDS = ("research", "design", "review", "dev", "fix", "test", "report", "retro")
TASK_STATES = ("draft", "running", "waiting", "done", "stopped")
ENDED = ("done", "stopped")


class StoreError(Exception):
    """A refused change; the message says why and what to do instead."""


def default_home() -> Path:
    """Shared by every dispatch bot, so a Topic owned by one bot can hand Tasks to another."""
    return Path(os.environ.get("OCD_HOME", str(Path.home() / ".ocd")))


def now() -> int:
    return int(time.time())


@dataclass
class Worker:
    call: str
    role: str
    agent: str
    mode: str
    model: str = ""
    dispatch: str = ""
    terminal: str = ""
    worktree: str = ""
    worktree_path: str = ""
    branch: str = ""
    base: str = ""
    repo: str = ""
    scratch: str = ""
    report: str = ""
    session: str = ""
    released: bool = False


@dataclass
class Task:
    id: str
    kind: str
    title: str
    detail: str = ""
    depends: list[str] = field(default_factory=list)
    repo: str = ""
    status: str = "draft"
    item: int | None = None
    chat: str = ""
    conclusion: str = ""
    artifacts: list[str] = field(default_factory=list)
    workers: list[Worker] = field(default_factory=list)
    created: int = field(default_factory=now)
    started: int | None = None
    ended: int | None = None

    def live_workers(self) -> list[Worker]:
        return [w for w in self.workers if not w.released]


@dataclass
class BacklogEntry:
    id: str
    text: str
    created: int = field(default_factory=now)


@dataclass
class Topic:
    id: str
    title: str
    purpose: str
    done_signal: str
    status: str = "active"
    item: int | None = None
    chat: str = ""
    repos: list[str] = field(default_factory=list)
    backlog: list[BacklogEntry] = field(default_factory=list)
    tasks: dict[str, Task] = field(default_factory=dict)
    created: int = field(default_factory=now)
    updated: int = field(default_factory=now)

    def task(self, tid: str) -> Task:
        try:
            return self.tasks[tid]
        except KeyError:
            raise StoreError(f"Topic {self.id} has no Task {tid}; `ocd topic show {self.id}` lists them") from None

    def repo_of(self, task_id: str) -> str:
        """The repo a Task works on: its own, or else the Topic's first (main) repo."""
        task = self.task(task_id)
        return task.repo or (self.repos[0] if self.repos else "")

    def last_activity(self) -> int:
        stamps = [self.updated] + [t.ended or t.started or t.created for t in self.tasks.values()]
        return max(stamps)


def _topic_from(data: dict[str, Any]) -> Topic:
    tasks = {}
    for key, raw in data.get("tasks", {}).items():
        workers = [Worker(**w) for w in raw.get("workers", [])]
        tasks[key] = Task(**{**raw, "workers": workers})
    backlog = [BacklogEntry(**b) for b in data.get("backlog", [])]
    return Topic(**{**data, "tasks": tasks, "backlog": backlog})


class Store:
    def __init__(self, home: Path | None = None) -> None:
        self.home = home or default_home()

    # -- files -------------------------------------------------------------------------
    def topic_dir(self, topic_id: str) -> Path:
        return self.home / "topics" / topic_id

    def task_dir(self, topic_id: str, task_id: str) -> Path:
        return self.topic_dir(topic_id) / "tasks" / task_id

    def load(self, topic_id: str) -> Topic:
        path = self.topic_dir(topic_id) / "topic.json"
        if not path.exists():
            raise StoreError(f"no Topic {topic_id}; `ocd topic list --all` lists them")
        return _topic_from(json.loads(path.read_text(encoding="utf-8")))

    def save(self, topic: Topic) -> None:
        topic.updated = now()
        path = self.topic_dir(topic.id) / "topic.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(topic), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)

    def topics(self) -> list[Topic]:
        root = self.home / "topics"
        if not root.exists():
            return []
        found = [self.load(p.name) for p in sorted(root.iterdir()) if (p / "topic.json").exists()]
        return sorted(found, key=lambda t: t.created)

    # -- Topics ------------------------------------------------------------------------
    def new_topic(self, title: str, purpose: str, done_signal: str, repos: list[str] | None = None) -> Topic:
        if not done_signal.strip():
            raise StoreError("a Topic needs a done signal: one sentence saying how to tell it is achieved")
        taken = {t.id for t in self.topics()}
        n = 1
        while f"t{n}" in taken:
            n += 1
        topic = Topic(id=f"t{n}", title=title, purpose=purpose, done_signal=done_signal, repos=list(repos or []))
        self.save(topic)
        return topic

    def archive(self, topic: Topic) -> None:
        busy = [t.id for t in topic.tasks.values() if t.status in ("running", "waiting")]
        if busy:
            raise StoreError(f"Tasks {', '.join(busy)} are still open; finish or stop them before archiving")
        live = [f"{t.id}/{w.call}" for t in topic.tasks.values() for w in t.live_workers()]
        if live:
            raise StoreError(f"workers {', '.join(live)} are not released yet; run `ocd gc --topic {topic.id}` first")
        topic.status = "archived"
        self.save(topic)

    def idle_days(self, topic: Topic, at: int | None = None) -> float:
        return ((at or now()) - topic.last_activity()) / 86400

    def should_ask_archive(self, topic: Topic, idle_after_days: float, at: int | None = None) -> bool:
        if topic.status != "active" or not topic.tasks:
            return False
        if any(t.status not in ENDED for t in topic.tasks.values()):
            return False
        return self.idle_days(topic, at) >= idle_after_days

    # -- backlog -----------------------------------------------------------------------
    def add_backlog(self, topic: Topic, text: str) -> BacklogEntry:
        n = 1
        taken = {b.id for b in topic.backlog}
        while f"b{n}" in taken:
            n += 1
        entry = BacklogEntry(id=f"b{n}", text=text)
        topic.backlog.append(entry)
        self.save(topic)
        return entry

    def remove_backlog(self, topic: Topic, entry_id: str) -> None:
        kept = [b for b in topic.backlog if b.id != entry_id]
        if len(kept) == len(topic.backlog):
            raise StoreError(f"Topic {topic.id} has no backlog entry {entry_id}")
        topic.backlog = kept
        self.save(topic)

    # -- Tasks -------------------------------------------------------------------------
    def _check_depends(self, topic: Topic, task_id: str, depends: list[str]) -> None:
        for dep in depends:
            if dep == task_id:
                raise StoreError(f"{task_id} cannot depend on itself")
            topic.task(dep)
        graph = {k: list(t.depends) for k, t in topic.tasks.items()}
        graph[task_id] = list(depends)
        seen: set[str] = set()

        def visit(node: str, trail: tuple[str, ...]) -> None:
            if node in trail:
                raise StoreError("dependencies form a cycle: " + " -> ".join(trail + (node,)))
            if node in seen:
                return
            seen.add(node)
            for nxt in graph.get(node, []):
                visit(nxt, trail + (node,))

        visit(task_id, ())

    def _check_repo(self, topic: Topic, repo: str) -> str:
        if not repo:
            return ""
        if repo not in topic.repos:
            raise StoreError(f"{repo} is not one of Topic {topic.id}'s repos ({', '.join(topic.repos) or 'none'}); "
                             f"add it with `ocd topic set {topic.id} --add-repo {repo}`")
        return repo

    def add_task(self, topic: Topic, kind: str, title: str, detail: str = "", depends: list[str] | None = None,
                 repo: str = "") -> Task:
        if kind not in KINDS:
            raise StoreError(f"kind must be one of {', '.join(KINDS)}")
        n = 1
        while f"k{n}" in topic.tasks:
            n += 1
        task_id = f"k{n}"
        deps = depends or []
        self._check_depends(topic, task_id, deps)
        task = Task(id=task_id, kind=kind, title=title, detail=detail, depends=deps, repo=self._check_repo(topic, repo))
        topic.tasks[task_id] = task
        self.save(topic)
        return task

    def edit_task(self, topic: Topic, task_id: str, *, title: str | None = None, detail: str | None = None,
                  kind: str | None = None, depends: list[str] | None = None, repo: str | None = None) -> Task:
        task = topic.task(task_id)
        if task.status != "draft":
            raise StoreError(f"{task_id} has started; only drafts can be edited")
        if kind is not None:
            if kind not in KINDS:
                raise StoreError(f"kind must be one of {', '.join(KINDS)}")
            task.kind = kind
        if depends is not None:
            self._check_depends(topic, task_id, depends)
            task.depends = depends
        if repo is not None:
            task.repo = self._check_repo(topic, repo)
        if title is not None:
            task.title = title
        if detail is not None:
            task.detail = detail
        self.save(topic)
        return task

    def blockers(self, topic: Topic, task_id: str) -> list[str]:
        task = topic.task(task_id)
        return [d for d in task.depends if topic.task(d).status != "done"]

    def ready(self, topic: Topic) -> list[Task]:
        return [t for t in topic.tasks.values() if t.status == "draft" and not self.blockers(topic, t.id)]

    def start_task(self, topic: Topic, task_id: str, chat: str = "", item: int | None = None) -> Task:
        if topic.status != "active":
            raise StoreError(f"Topic {topic.id} is archived; unarchive it first")
        task = topic.task(task_id)
        if task.status not in ("draft", "stopped"):
            raise StoreError(f"{task_id} is {task.status}; a running Task is taken over with `ocd task takeover`")
        blocked = self.blockers(topic, task_id)
        if blocked:
            raise StoreError(f"{task_id} waits on {', '.join(blocked)}, which are not done")
        task.status = "running"
        task.started = now()
        task.ended = None
        if chat:
            task.chat = chat
        if item is not None:
            task.item = item
        self.save(topic)
        return task

    def takeover(self, topic: Topic, task_id: str, chat: str) -> Task:
        task = topic.task(task_id)
        if task.status not in ("running", "waiting"):
            raise StoreError(f"{task_id} is {task.status}; only an open Task can be taken over")
        task.chat = chat
        self.save(topic)
        return task

    def set_waiting(self, topic: Topic, task_id: str, waiting: bool) -> Task:
        task = topic.task(task_id)
        if task.status not in ("running", "waiting"):
            raise StoreError(f"{task_id} is {task.status}, not open")
        task.status = "waiting" if waiting else "running"
        self.save(topic)
        return task

    def finish_task(self, topic: Topic, task_id: str, conclusion: str, artifacts: list[str]) -> Task:
        task = topic.task(task_id)
        if task.status not in ("running", "waiting"):
            raise StoreError(f"{task_id} is {task.status}; only an open Task can be finished")
        live = [w.call for w in task.live_workers()]
        if live:
            raise StoreError(f"release workers {', '.join(live)} first (`ocd worker release`); "
                             "a Task closes only after its sub-agents, worktrees and sessions are reclaimed")
        if not conclusion.strip():
            raise StoreError("a finished Task needs a conclusion")
        kept = self._keep_artifacts(topic, task_id, artifacts)
        task.status = "done"
        task.conclusion = conclusion
        task.artifacts = kept
        task.ended = now()
        self.save(topic)
        return task

    def _keep_artifacts(self, topic: Topic, task_id: str, artifacts: list[str]) -> list[str]:
        """Artifacts outlive worktrees and scratch dirs: anything outside the Task's own
        directory is copied into it, so downstream Tasks can read it after reclamation."""
        task_dir = self.task_dir(topic.id, task_id).resolve()
        kept: list[str] = []
        for raw in artifacts:
            src = Path(raw).expanduser().resolve()
            if not src.exists():
                raise StoreError(f"artifact {raw} does not exist")
            if src == task_dir or task_dir in src.parents:
                kept.append(str(src))
                continue
            dest = task_dir / "artifacts" / src.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dest)
            kept.append(str(dest))
        return kept

    def inputs(self, topic: Topic, task_id: str) -> list[Task]:
        """The finished Tasks this one builds on: its dependencies, in order."""
        return [topic.task(d) for d in topic.task(task_id).depends if topic.task(d).status == "done"]

    def stop_task(self, topic: Topic, task_id: str, reason: str) -> Task:
        task = topic.task(task_id)
        if task.status in ENDED:
            raise StoreError(f"{task_id} has already ended ({task.status})")
        task.status = "stopped"
        task.conclusion = f"终止：{reason}"
        task.ended = now()
        self.save(topic)
        return task

    # -- workers -----------------------------------------------------------------------
    def add_worker(self, topic: Topic, task_id: str, worker: Worker) -> None:
        task = topic.task(task_id)
        if any(w.call == worker.call and not w.released for w in task.workers):
            raise StoreError(f"{task_id} already has a live worker {worker.call}; reuse it with "
                             "`orca orchestration send` or release it first")
        task.workers.append(worker)
        self.save(topic)

    def worker(self, topic: Topic, task_id: str, call: str) -> Worker:
        matches = [w for w in topic.task(task_id).workers if w.call == call]
        if not matches:
            raise StoreError(f"{task_id} has no worker {call}")
        return matches[-1]
