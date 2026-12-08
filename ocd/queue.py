"""The global cap on running workers, and the queue of launches waiting for a free slot.

Every live worker across all Topics counts (the owner's own worktrees do not). A launch that
would exceed the cap is queued; whenever a worker is released, the oldest queued launches that
now fit are announced to their Task chats, which then run their `ocd worker launch` again.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from . import config, route
from .runner import Runner
from .store import ENDED, Store

QUEUE = "queue.json"


def limit(table: dict[str, Any] | None = None) -> int:
    return int((table or config.load()).get("limits", {}).get("workers", 6))


def live_workers(store: Store) -> int:
    return sum(1 for t in store.topics() for task in t.tasks.values()
               for w in task.workers if not w.released and w.agent != "owner")


def _path(store: Store) -> Path:
    return store.home / QUEUE


def entries(store: Store) -> list[dict[str, Any]]:
    path = _path(store)
    data: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return data


def _save(store: Store, rows: list[dict[str, Any]]) -> None:
    path = _path(store)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def enqueue(store: Store, topic_id: str, task_id: str, call: str) -> int:
    """Queue a launch (once per call); returns its position, counting from 1."""
    rows = entries(store)
    for i, row in enumerate(rows, start=1):
        if (row["topic"], row["task"], row["call"]) == (topic_id, task_id, call):
            return i
    rows.append({"topic": topic_id, "task": task_id, "call": call, "at": int(time.time())})
    _save(store, rows)
    return len(rows)


def drop(store: Store, topic_id: str, task_id: str, call: str) -> None:
    _save(store, [r for r in entries(store) if (r["topic"], r["task"], r["call"]) != (topic_id, task_id, call)])


def announce(store: Store, runner: Runner) -> list[str]:
    """Tell the oldest queued launches that fit that a slot is free; drops entries of ended Tasks."""
    free = limit() - live_workers(store)
    told: list[str] = []
    kept: list[dict[str, Any]] = []
    for row in entries(store):
        try:
            topic = store.load(row["topic"])
            task = topic.task(row["task"])
        except Exception:
            continue
        if task.status in ENDED:
            continue
        if free > 0 and task.chat:
            subject = f"{topic.id}·{task.id} 可以派 {row['call']} 了"
            body = (f"全局子 agent 有空位了。重新运行派发 {row['call']} 的那条 `ocd worker launch` 命令；"
                    "如果又被排队，照常结束这一轮等下一次通知。")
            res = runner.run(["orca", "orchestration", "send", "--to", f"bot:{route.owner(task.kind)}",
                              "--chat", task.chat, "--type", "handoff", "--subject", subject, "--body", body, "--json"])
            if res.code == 0:
                told.append(f"{topic.id}/{task.id}/{row['call']}")
                free -= 1
                continue
        kept.append(row)
    _save(store, kept)
    return told
