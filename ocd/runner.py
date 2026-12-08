"""Running external commands (orca, git, codex) behind one seam that tests replace."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any, Protocol, Sequence


class CommandError(Exception):
    def __init__(self, args: Sequence[str], code: int, output: str) -> None:
        super().__init__(f"{' '.join(args)} exited {code}: {output.strip()[:500]}")
        self.code = code
        self.output = output


@dataclass
class Result:
    code: int
    out: str
    err: str


class Runner(Protocol):
    def run(self, args: Sequence[str], *, cwd: str | None = None) -> Result: ...


class SubprocessRunner:
    def run(self, args: Sequence[str], *, cwd: str | None = None) -> Result:
        proc = subprocess.run(list(args), capture_output=True, text=True, cwd=cwd)
        return Result(proc.returncode, proc.stdout, proc.stderr)


def check(runner: Runner, args: Sequence[str], *, cwd: str | None = None) -> str:
    res = runner.run(args, cwd=cwd)
    if res.code != 0:
        raise CommandError(args, res.code, res.err or res.out)
    return res.out


def orca_json(runner: Runner, args: Sequence[str]) -> Any:
    """Run an orca command with --json and return its ``result``; raise on ok=false."""
    res = runner.run(["orca", *args, "--json"])
    try:
        data = json.loads(res.out)
    except json.JSONDecodeError:
        raise CommandError(["orca", *args], res.code, res.err or res.out) from None
    if not data.get("ok", False):
        raise CommandError(["orca", *args], res.code or 1, json.dumps(data.get("error", data), ensure_ascii=False))
    return data.get("result")
