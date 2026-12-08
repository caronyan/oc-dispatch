"""Which agent, model and effort a worker gets, and which bot coordinates a Task: the dispatch
table (config/dispatch.json) plus what is installed."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import config
from .runner import CommandError, Runner, orca_json


class RouteError(Exception):
    pass


@dataclass
class Choice:
    role: str
    agent: str
    model: str
    isolation: str
    effort: str = ""
    fallback_from: str = ""
    why: str = ""


def agent_home(agent: str, table: dict[str, Any] | None = None) -> Path:
    tbl = table or config.load()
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


def owner(kind: str, table: dict[str, Any] | None = None) -> str:
    """The bot that coordinates this kind of Task ("topic" for the Topic itself)."""
    tbl = table or config.load()
    if kind == "topic":
        return str(tbl["topic"]["owner"])
    if kind not in tbl["tasks"]:
        raise RouteError(f"no Task kind {kind} in config/dispatch.json")
    return str(tbl["tasks"][kind]["owner"])


def worker_spec(kind: str, role: str, table: dict[str, Any] | None = None) -> dict[str, Any]:
    tbl = table or config.load()
    workers = tbl["tasks"].get(kind, {}).get("workers", {})
    if role not in workers:
        raise RouteError(f"{kind} Tasks have no {role} role; roles: {', '.join(workers)} (config/dispatch.json)")
    spec: dict[str, Any] = workers[role]
    return spec


def resolve(runner: Runner, kind: str, role: str, agent: str = "", model: str = "", effort: str = "",
            table: dict[str, Any] | None = None) -> Choice:
    """Pick the agent for a role of a kind of Task, with its model and effort from the table.
    An explicit agent, model or effort (the user named one) wins over the table."""
    tbl = table or config.load()
    spec = worker_spec(kind, role, tbl)
    want_agent = agent or str(spec["agent"])
    if want_agent not in tbl["agents"]:
        raise RouteError(f"unknown agent {want_agent}; agents: {', '.join(tbl['agents'])}")
    defaults = tbl["agents"][want_agent]
    own = {} if agent else spec
    want_model = model or str(own.get("model", defaults.get("model", "")))
    want_effort = effort or str(own.get("effort", defaults.get("effort", "")))
    fallback = "" if agent else str(spec.get("fallback", "ask"))
    have = installed_agents(runner)

    problem = ""
    if want_agent not in have:
        problem = f"{want_agent} is not installed"
    elif want_model and defaults.get("check_model") and want_model not in agent_models(runner, want_agent):
        problem = f"model {want_model} is not available to {want_agent}"
    if not problem:
        return Choice(role, want_agent, want_model, str(defaults["isolation"]), want_effort)
    if fallback in ("", "ask"):
        raise RouteError(f"{problem}; ask the user: wait, switch agent, or let the main agent do it")
    if fallback == "skip":
        raise RouteError(f"SKIP: {problem}; this role is optional, carry on without it")
    if fallback not in have:
        raise RouteError(f"{problem}, and fallback {fallback} is not installed either")
    fb = tbl["agents"][fallback]
    return Choice(role, fallback, str(fb.get("model", "")), str(fb["isolation"]), effort or str(fb.get("effort", "")),
                  fallback_from=want_agent, why=problem)
