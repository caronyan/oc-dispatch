"""A command runner that answers from a script and records every call."""
from __future__ import annotations

import json
from typing import Any, Callable, Sequence

from ocd.runner import Result

Handler = Callable[[list[str]], Result]


def ok(result: Any) -> Result:
    return Result(0, json.dumps({"ok": True, "result": result}), "")


def text(out: str = "", code: int = 0) -> Result:
    return Result(code, out, "")


class FakeRunner:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.rules: list[tuple[list[str], Handler]] = []

    def on(self, prefix: Sequence[str], answer: Result | Handler) -> None:
        if callable(answer):
            handler: Handler = answer
        else:
            fixed: Result = answer

            def handler(_args: list[str]) -> Result:
                return fixed
        self.rules.insert(0, (list(prefix), handler))

    def run(self, args: Sequence[str], *, cwd: str | None = None) -> Result:
        argv = list(args)
        self.calls.append(argv)
        for prefix, handler in self.rules:
            if argv[: len(prefix)] == prefix:
                return handler(argv)
        return text("")

    def called(self, *prefix: str) -> list[list[str]]:
        return [c for c in self.calls if c[: len(prefix)] == list(prefix)]


def installed(*agents: str) -> Result:
    return ok({"agents": [{"id": a} for a in agents]})


def models(*ids: str) -> Result:
    return ok({"models": [{"id": m} for m in ids]})
