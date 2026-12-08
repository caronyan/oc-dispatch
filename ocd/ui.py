"""Closing finished chats in Orca's window, which has no command for it.

Each chat is selected from the sidebar and closed with the close-tab shortcut, only after the
active tab is confirmed to be that chat, so a misplaced click can never close something else.
A chat whose agent is still loaded asks "Stop the agent in this chat?" on close; the chats closed
here belong to finished Tasks, so the stop is confirmed. A dialog hides the rest of the window,
so a chat counts as absent only while the bots sidebar is in view. Orca is brought to the front
for a few seconds; caron allowed this.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .runner import Runner

APP = "com.stablyai.orca"


def _computer(runner: Runner, *args: str) -> dict[str, Any]:
    res = runner.run(["orca", "computer", *args, "--app", APP, "--json"])
    try:
        data: dict[str, Any] = json.loads(res.out)
    except json.JSONDecodeError:
        return {"ok": False, "error": {"code": "bad_output", "message": res.out[:200]}}
    return data


def _elements(runner: Runner) -> list[tuple[str, str]]:
    data = _computer(runner, "get-app-state", "--no-screenshot")
    tree = str(data.get("result", {}).get("snapshot", {}).get("treeText", ""))
    found = []
    for line in tree.splitlines():
        m = re.match(r"\s*(\d+) (.*)", line)
        if m:
            found.append((m.group(1), m.group(2)))
    return found


SIDEBAR = "Collapse Bots"
STOP_DIALOG = "button Stop agent"


def _confirm_stop(runner: Runner, elements: list[tuple[str, str]]) -> bool:
    for i, s in elements:
        if s == STOP_DIALOG:
            _computer(runner, "click", "--element-index", i, "--restore-window", "--no-screenshot")
            time.sleep(0.6)
            return True
    return False


def close_chat(runner: Runner, title: str, tries: int = 6) -> str:
    """Close the chat whose sidebar title contains `title`. Returns closed, absent or failed."""
    for _ in range(tries):
        elements = _elements(runner)
        if _confirm_stop(runner, elements):
            continue  # a stop dialog left from an earlier close hid the window
        if not any(SIDEBAR in s for _, s in elements):
            time.sleep(0.6)
            continue
        rows = [(i, s) for i, s in elements if s.startswith("button ") and " · Side chat" in s and title in s]
        if not rows:
            return "absent"
        clicked = _computer(runner, "click", "--element-index", rows[0][0], "--restore-window", "--no-screenshot")
        if not clicked.get("ok"):
            continue  # the tree changed under us (an index went stale); read it again
        time.sleep(0.6)
        active = [s for _, s in _elements(runner) if s.startswith("sortable ") and title in s]
        if not active:
            continue
        _computer(runner, "hotkey", "--key", "CmdOrCtrl+W", "--restore-window", "--no-screenshot")
        time.sleep(0.6)
        after = _elements(runner)
        if _confirm_stop(runner, after):
            after = _elements(runner)
        still = [s for _, s in after if s.startswith("button ") and " · Side chat" in s and title in s]
        if not still and any(SIDEBAR in s for _, s in after):
            return "closed"
    return "failed"
