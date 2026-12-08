"""Material for a retrospective: finished Tasks, what their workers reported, and what caron said.

`digest` writes one Markdown file per retro with, for each finished Task not yet reviewed: its
conclusion, its log.md, each worker's report status and summary, and the user turns of its chat
(caron's own words, and the mail that reached the chat), read through `orca agent read`.
`mark` records Tasks as reviewed so the next retro skips them.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .runner import CommandError, Runner, orca_json
from .store import ENDED, Store, Task, Topic

LEDGER = "retro-reviewed.json"
LOG_MAX = 6000
SAY_MAX = 1200
MAIL_MARK = "──── From:"


def ledger(store: Store) -> dict[str, str]:
    path = store.home / LEDGER
    data: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return data


def mark(store: Store, keys: list[str], retro: str) -> None:
    data = ledger(store)
    for key in keys:
        data[key] = retro
    path = store.home / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pending(store: Store, days: float, include_reviewed: bool = False) -> list[tuple[Topic, Task]]:
    since = time.time() - days * 86400
    done = ledger(store)
    found = []
    for topic in store.topics():
        for task in topic.tasks.values():
            if task.status not in ENDED or task.kind == "retro" or (task.ended or 0) < since:
                continue
            if not include_reviewed and f"{topic.id}/{task.id}" in done:
                continue
            found.append((topic, task))
    return found


def chat_turns(runner: Runner, chat: str) -> list[str]:
    if not chat:
        return []
    try:
        result: dict[str, Any] = orca_json(runner, ["agent", "read", f"orca_session_id:{chat}", "--limit", "100"])
    except CommandError:
        return ["（对话已不可读）"]
    turns = []
    for entry in result.get("entries", []):
        if entry.get("role") != "user":
            continue
        text = str(entry.get("text", "")).strip()
        who = "来信" if text.startswith(MAIL_MARK) else "caron"
        turns.append(f"- [{who}] {text[:SAY_MAX]}")
    return turns


def digest(store: Store, runner: Runner, days: float, include_reviewed: bool, out: Path) -> list[str]:
    tasks = pending(store, days, include_reviewed)
    lines = ["# 复盘材料", ""]
    keys = []
    for topic, task in tasks:
        keys.append(f"{topic.id}/{task.id}")
        ended = time.strftime("%Y-%m-%d %H:%M", time.localtime(task.ended or 0))
        lines += [f"## {topic.id}/{task.id} {task.kind}：{task.title}（Topic：{topic.title}，{task.status}，结束于 {ended}）", ""]
        if task.detail:
            lines += ["### 说明", task.detail.strip(), ""]
        lines += ["### 结论", task.conclusion.strip() or "（无）", ""]
        log = store.task_dir(topic.id, task.id) / "log.md"
        if log.exists():
            lines += ["### log.md", log.read_text(encoding="utf-8")[:LOG_MAX], ""]
        if task.workers:
            lines.append("### 子 agent")
            for w in task.workers:
                summary = ""
                if w.report and Path(w.report).exists():
                    try:
                        rep = json.loads(Path(w.report).read_text(encoding="utf-8"))
                        summary = f"{rep.get('status', '?')}：{str(rep.get('summary', ''))[:300]}"
                    except json.JSONDecodeError:
                        summary = "回报不是合法 JSON"
                else:
                    summary = "没有回报文件"
                lines.append(f"- {w.call}（{w.role}，{w.agent} {w.model or ''}，{w.mode}）{summary}")
            lines.append("")
        turns = chat_turns(runner, task.chat)
        if turns:
            lines += ["### 对话里的用户消息", *turns, ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return keys
