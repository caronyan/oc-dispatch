"""Which agent and model a role gets: the routing table in shared/routing.json plus what is installed."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .runner import CommandError, Runner, orca_json

ROUTING = Path(__file__).resolve().parent.parent / "shared" / "routing.json"


class RouteError(Exception):
    pass


@dataclass
class Choice:
    role: str
    agent: str
    model: str
    isolation: str
    fallback_from: str = ""
    why: str = ""


def load_table(path: Path = ROUTING) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def agent_home(agent: str, table: dict[str, Any] | None = None) -> Path:
    tbl = table or load_table()
    return Path(str(tbl["agents"][agent]["home"])).expanduser()


def installed_agents(runner: Runner) -> set[str]:
    result = orca_json(runner, ["agent", "installed"])
    rows = result if isinstance(result, list) else result.get("agents", [])
    return {str(r.get("id")) for r in rows if isinstance(r, dict)}


def agent_models(runner: Runner, agent: str) -> set[str]:
    try:
        result = orca_json(runner, ["agent", "models", "--agent", agent])
    except CommandError:
        return set()
    rows = result if isinstance(result, list) else result.get("models", [])
    return {str(r.get("id")) for r in rows if isinstance(r, dict)}


def resolve(runner: Runner, role: str, agent: str = "", model: str = "",
            table: dict[str, Any] | None = None) -> Choice:
    """Pick the agent for a role. An explicit agent/model (the user named one) wins over the table."""
    tbl = table or load_table()
    if role not in tbl["roles"]:
        raise RouteError(f"unknown role {role}; roles: {', '.join(tbl['roles'])}")
    spec = tbl["roles"][role]
    want_agent = agent or str(spec["agent"])
    want_model = model or (str(spec.get("model", "")) if not agent else "")
    fallback = "" if agent else str(spec.get("fallback", "ask"))
    have = installed_agents(runner)

    problem = ""
    if want_agent not in have:
        problem = f"{want_agent} is not installed"
    elif want_model and want_model not in agent_models(runner, want_agent):
        problem = f"model {want_model} is not available to {want_agent}"
    if not problem:
        return Choice(role, want_agent, want_model, str(tbl["agents"][want_agent]["isolation"]))
    if fallback in ("", "ask"):
        raise RouteError(f"{problem}; ask the user: wait, switch agent, or let the main agent do it")
    if fallback == "skip":
        raise RouteError(f"SKIP: {problem}; this role is optional, carry on without it")
    if fallback not in have:
        raise RouteError(f"{problem}, and fallback {fallback} is not installed either")
    return Choice(role, fallback, "", str(tbl["agents"][fallback]["isolation"]),
                  fallback_from=want_agent, why=problem)
