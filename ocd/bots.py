"""Setting up the dispatch bots (CC on Claude, Neon on Antigravity): their SOUL.md and, for a
Claude bot, a slim project settings file in its home.

A bot's chats run Claude Code in the bot's home with the user's own configuration, so every
chat would load the user's whole skill list and global CLAUDE.md. The bot's project settings
keep the orca-dispatch skills in full, show every other skill by name only (still invocable on
demand), switch off the old cc-herdr skills and synced duplicates, bundled skills and claude.ai
connectors, and leave the user's global CLAUDE.md out.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .runner import Runner

BOTS_ROOT = Path.home() / ".orca" / "bots"
OURS = "orca-dispatch-"
OFF_PREFIXES = ("cc-herdr-dispatch-", "synced__")


class BotError(Exception):
    pass


def find_home(name: str, root: Path = BOTS_ROOT) -> Path:
    for meta in sorted(root.glob("*/bot.json")):
        try:
            if json.loads(meta.read_text(encoding="utf-8")).get("name") == name:
                return meta.parent
        except json.JSONDecodeError:
            continue
    raise BotError(f"no Orca bot named {name} under {root}; create it in Orca first")


def visible_skills(runner: Runner, cwd: str) -> list[str]:
    """The skills a Claude session started in cwd lists, from its init event."""
    res = runner.run(["claude", "-p", "--model", "haiku", "--output-format", "stream-json", "--verbose",
                      "--max-turns", "1", "Reply with: ok"], cwd=cwd)
    for line in res.out.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            return [str(s) for s in event.get("skills", [])]
    raise BotError("claude did not report its skills; run `claude -p ok` by hand to see why")


def slim_settings(skills: list[str], global_claude_md: Path) -> dict[str, Any]:
    overrides: dict[str, str] = {}
    for name in skills:
        if name.startswith(OURS):
            overrides[name] = "on"
        elif name.startswith(OFF_PREFIXES):
            overrides[name] = "off"
        else:
            overrides[name] = "name-only"
    return {
        "skillOverrides": overrides,
        "disableBundledSkills": True,
        "disableClaudeAiConnectors": True,
        "claudeMdExcludes": [str(global_claude_md)],
    }


def setup(runner: Runner, name: str, agent: str, soul: Path, root: Path = BOTS_ROOT) -> list[str]:
    home = find_home(name, root)
    done: list[str] = []
    shutil.copyfile(soul, home / "SOUL.md")
    done.append(f"wrote {home / 'SOUL.md'}")
    if agent == "claude":
        settings = home / ".claude" / "settings.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        # Listed from the user's home, not the bot's: the bot's own settings hide what they switch off.
        skills = visible_skills(runner, str(Path.home()))
        data = slim_settings(skills, Path.home() / ".claude" / "CLAUDE.md")
        settings.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        on = sum(1 for v in data["skillOverrides"].values() if v == "on")
        done.append(f"wrote {settings}: {on} skills in full, {len(skills) - on} by name only or off")
    return done
