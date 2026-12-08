"""How Tasks chain: which kinds start on their own, what to suggest next, the Topic board.

The flow is not fixed. config/dispatch.json only suggests optional next steps after a Task and says
which kinds may start without asking; the owner and caron add, drop or reorder Tasks freely.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import config
from .store import Store, Task, Topic

STATE_WORDS = {"draft": "草稿", "running": "进行中", "waiting": "等你拍板", "done": "已完成", "stopped": "已终止"}
KIND_WORDS = {"research": "调研", "design": "方案", "review": "审查", "dev": "开发", "fix": "修复",
              "test": "测试", "report": "汇报", "retro": "复盘"}


def gate(kind: str, table: dict[str, Any] | None = None) -> str:
    """auto: start as soon as it is ready; ask: ask caron with buttons first."""
    return str((table or config.load())["tasks"].get(kind, {}).get("gate", "ask"))


def suggestions(kind: str, table: dict[str, Any] | None = None) -> list[tuple[str, str]]:
    nxt = (table or config.load())["tasks"].get(kind, {}).get("next", [])
    return [(str(n["kind"]), str(n["why"])) for n in nxt]


def first_line(text: str, limit: int = 60) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 1] + "…"


def task_line(task: Task) -> str:
    box = "x" if task.status == "done" else " "
    deps = f"，接在 {', '.join(task.depends)} 之后" if task.depends else ""
    words = f"- [{box}] {task.id} {KIND_WORDS.get(task.kind, task.kind)}：{task.title}（{STATE_WORDS.get(task.status, task.status)}{deps}）"
    if task.conclusion:
        words += f"\n  结论：{first_line(task.conclusion)}"
    if task.artifacts:
        words += f"\n  产出：{', '.join(Path(a).name for a in task.artifacts)}"
    return words


def board(store: Store, topic: Topic) -> str:
    """The Topic item's description: purpose, done signal and every Task with its state."""
    lines = [topic.purpose.strip(), "", f"怎样算达成：{topic.done_signal.strip()}", ""]
    if topic.tasks:
        lines.append("Task：")
        lines += [task_line(t) for t in topic.tasks.values()]
    else:
        lines.append("还没有 Task。")
    ready = store.ready(topic)
    if ready:
        lines += ["", "可以派的：" + "、".join(f"{t.id}（{'自动开始' if gate(t.kind) == 'auto' else '需要你确认'}）" for t in ready)]
    if topic.backlog:
        lines += ["", "待细化：" + "；".join(b.text for b in topic.backlog)]
    lines += ["", f"记录：{store.topic_dir(topic.id)}"]
    return "\n".join(lines)
