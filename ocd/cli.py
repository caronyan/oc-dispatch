"""ocd: the command-line tool the orca-dispatch skills call.

Output is KEY=VALUE lines for the agent to read; a refused change prints ERROR=<why> and exits 2.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

from . import bots, flow, gc, launch, report, retro, route, snapshot, ui
from .runner import CommandError, Runner, SubprocessRunner
from .store import KINDS, Store, StoreError, Topic

IDLE_DAYS = 7.0


def _csv(value: str | None) -> list[str] | None:
    if value is None:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def _text(args: argparse.Namespace, name: str) -> str | None:
    """A text option may come inline or from a file (--x-file), so quotes need no escaping."""
    path = getattr(args, f"{name}_file", None)
    if path:
        return Path(path).read_text(encoding="utf-8")
    value = getattr(args, name, None)
    return value if value is None else str(value)


def _repo(path: str) -> str:
    return str(Path(path).expanduser().resolve())


def _emit(**pairs: Any) -> None:
    for key, value in pairs.items():
        print(f"{key.upper()}={value}")


def _topic_line(t: Topic) -> str:
    counts: dict[str, int] = {}
    for task in t.tasks.values():
        counts[task.status] = counts.get(task.status, 0) + 1
    tally = " ".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "no tasks"
    return f"{t.id}  {t.status}  {t.title}  ({tally})  item={t.item or '-'}"


def cmd_topic(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    op = args.op
    if op == "new":
        t = store.new_topic(args.title, _text(args, "purpose") or "", _text(args, "done_signal") or "",
                            repos=[_repo(r) for r in args.repo or []])
        if args.item is not None or args.chat:
            t.item, t.chat = args.item, args.chat or ""
            store.save(t)
        _emit(topic=t.id, dir=store.topic_dir(t.id))
    elif op == "list":
        for t in store.topics():
            if args.all or t.status == "active":
                print(_topic_line(t))
    elif op == "show":
        t = store.load(args.topic)
        if args.json:
            print(json.dumps(asdict(t), ensure_ascii=False, indent=2))
            return
        print(_topic_line(t))
        print(f"目的：{t.purpose}\n怎样算达成：{t.done_signal}\n仓库：{'、'.join(t.repos) or '-'}（第一个是主仓库）  对话：{t.chat or '-'}")
        for b in t.backlog:
            print(f"  [待细化 {b.id}] {b.text}")
        for task in t.tasks.values():
            deps = f" 依赖 {','.join(task.depends)}" if task.depends else ""
            live = len(task.live_workers())
            where = f" 仓库={task.repo}" if task.repo else ""
            print(f"  {task.id} {task.kind} {task.status}{deps}{where} item={task.item or '-'} 子agent={live}  {task.title}")
            if task.conclusion:
                print(f"      结论：{task.conclusion}")
        if store.should_ask_archive(t, IDLE_DAYS):
            _emit(ask_archive="yes")
    elif op == "set":
        t = store.load(args.topic)
        for name in ("title", "chat"):
            if getattr(args, name):
                setattr(t, name, getattr(args, name))
        for path in args.add_repo or []:
            if _repo(path) not in t.repos:
                t.repos.append(_repo(path))
        for path in args.remove_repo or []:
            users = [k for k, task in t.tasks.items() if task.repo == _repo(path)]
            if users:
                raise StoreError(f"Tasks {', '.join(users)} work on {path}; move them first (`ocd task edit --repo`)")
            t.repos = [r for r in t.repos if r != _repo(path)]
        if args.item is not None:
            t.item = args.item
        for name in ("purpose", "done_signal"):
            value = _text(args, name)
            if value is not None:
                setattr(t, name, value)
        store.save(t)
        _emit(topic=t.id)
    elif op == "archive":
        t = store.load(args.topic)
        store.archive(t)
        _emit(topic=t.id, status=t.status)
    elif op == "unarchive":
        t = store.load(args.topic)
        t.status = "active"
        store.save(t)
        _emit(topic=t.id, status=t.status)
    elif op == "board":
        print(flow.board(store, store.load(args.topic)))
    elif op == "idle":
        for t in store.topics():
            if store.should_ask_archive(t, args.days):
                print(f"{t.id}  idle {store.idle_days(t):.1f} days  {t.title}  item={t.item or '-'}")


def cmd_backlog(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    t = store.load(args.topic)
    if args.op == "add":
        entry = store.add_backlog(t, _text(args, "text") or "")
        _emit(backlog=entry.id)
    else:
        store.remove_backlog(t, args.entry)
        _emit(removed=args.entry)


def cmd_task(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    t = store.load(args.topic)
    op = args.op
    if op == "add":
        task = store.add_task(t, args.kind, args.title, _text(args, "detail") or "", _csv(args.depends),
                              repo=_repo(args.repo) if args.repo else "")
        _emit(task=task.id, status=task.status)
    elif op == "edit":
        task = store.edit_task(t, args.task, title=args.title, detail=_text(args, "detail"),
                               kind=args.kind, depends=_csv(args.depends),
                               repo=None if args.repo is None else (_repo(args.repo) if args.repo else ""))
        _emit(task=task.id)
    elif op == "ready":
        for task in store.ready(t):
            print(f"{task.id} {task.kind} {flow.gate(task.kind)} {task.title}")
    elif op == "inputs":
        ups = store.inputs(t, args.task)
        if not ups:
            print("NO_INPUTS")
        for up in ups:
            print(f"== {up.id} {up.kind}：{up.title}")
            print(f"结论：{up.conclusion}")
            for a in up.artifacts:
                print(f"产出：{a}")
    elif op == "start":
        task = store.start_task(t, args.task, chat=args.chat or "", item=args.item)
        _emit(task=task.id, status=task.status, dir=store.task_dir(t.id, task.id), repo=t.repo_of(task.id) or "-",
              detail=json.dumps(task.detail, ensure_ascii=False))
    elif op == "takeover":
        task = store.takeover(t, args.task, args.chat)
        _emit(task=task.id, chat=task.chat)
    elif op == "waiting":
        task = store.set_waiting(t, args.task, not args.off)
        _emit(task=task.id, status=task.status)
    elif op == "finish":
        task = store.finish_task(t, args.task, _text(args, "conclusion") or "", args.artifact or [])
        _emit(task=task.id, status=task.status)
        for a in task.artifacts:
            _emit(artifact=a)
        ready = store.ready(t)
        if ready:
            _emit(ready=",".join(f"{r.id}:{r.kind}:{flow.gate(r.kind)}" for r in ready))
        for kind, why in flow.suggestions(task.kind):
            _emit(suggest=f"{kind}:{why}")
    elif op == "stop":
        task = store.stop_task(t, args.task, args.reason)
        _emit(task=task.id, status=task.status, live_workers=",".join(w.call for w in task.live_workers()) or "none")


def cmd_route(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    choice = route.resolve(runner, args.kind, args.role, agent=args.agent or "", model=args.model or "")
    _emit(agent=choice.agent, model=choice.model or "default", effort=choice.effort or "default", isolation=choice.isolation)
    if choice.fallback_from:
        _emit(fallback=f"{choice.fallback_from}->{choice.agent}", why=choice.why)


def cmd_worker(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    t = store.load(args.topic)
    if args.op == "launch":
        choice = route.resolve(runner, t.task(args.task).kind, args.role, agent=args.agent or "",
                               model=args.model or "", effort=args.effort or "")
        spec = _text(args, "spec") or ""
        try:
            w = launch.launch(store, runner, t, args.task, call=args.call, role=args.role, choice=choice,
                              mode=args.mode, spec=spec, title=args.title or args.call, schema=args.schema,
                              repo_path=args.repo or "", base=args.base or "")
        except launch.Queued as q:
            _emit(queued=q.call, position=q.position, why=str(q))
            return
        _emit(call=w.call, agent=w.agent, model=w.model or "default", effort=choice.effort or "default", mode=w.mode, dispatch=w.dispatch,
              terminal=w.terminal, report=w.report, worktree=w.worktree_path or "-", branch=w.branch or "-")
        if choice.fallback_from:
            _emit(fallback=f"{choice.fallback_from}->{choice.agent}", why=choice.why)
        if choice.isolation == "weak":
            _emit(isolation="weak")
    elif args.op == "worktree":
        w = launch.owner_worktree(store, runner, t, args.task, call=args.call, base=args.base or "",
                                  repo_path=args.repo or "")
        _emit(call=w.call, worktree=w.worktree_path, branch=w.branch, base=w.base)
    elif args.op == "check":
        w = store.worker(t, args.task, args.call)
        verdict, problems, data = report.check_file(Path(w.report), Path(args.schema) if args.schema else None)
        if data.get("session"):
            w.session = str(data["session"])
            store.save(t)
        print(verdict)
        for p in problems:
            print(p)
        if verdict != "REPORT_OK":
            raise SystemExit(1)
    elif args.op == "release":
        done = gc.release(store, runner, t, args.task, args.call, merged=args.merged, discard=args.discard)
        _emit(released=args.call)
        for line in done:
            print(f"  removed {line}")


def cmd_bot(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    if args.op == "home":
        _emit(home=bots.find_home(args.bot))
        return
    if not args.agent or not args.soul:
        raise bots.BotError("setup needs --agent and --soul")
    for line in bots.setup(runner, args.bot, args.agent, Path(args.soul)):
        print(line)


def cmd_chat(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    for title in args.title:
        _emit(chat=f"{title}:{ui.close_chat(runner, title)}")


def cmd_owner(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    _emit(bot=route.owner(args.kind))


def cmd_snapshot(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    _emit(snap=snapshot.snapshot(runner, str(Path(args.repo).expanduser().resolve())))


def cmd_retro(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    if args.op == "digest":
        out = Path(args.out)
        keys = retro.digest(store, runner, args.days, args.include_reviewed, out)
        _emit(tasks=len(keys), out=out, bytes=out.stat().st_size)
        for key in keys:
            _emit(task=key)
    else:
        retro.mark(store, args.task, args.retro)
        _emit(marked=",".join(args.task))


def cmd_gc(store: Store, runner: Runner, args: argparse.Namespace) -> None:
    rep = gc.sweep(store, runner, topic_id=args.topic or "")
    if args.json:
        print(json.dumps(gc.as_rows(rep), ensure_ascii=False, indent=2))
    for f in rep.findings:
        print(f"{'SAFE' if f.safe else 'ASK '}  {f.kind:8} {f.target}  — {f.why}")
    if args.apply:
        for line in gc.apply_safe(store, runner, rep):
            print(f"  removed {line}")
    _emit(safe=len(rep.safe()), ask=len(rep.needs_decision()))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ocd", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def text_opt(sp: argparse.ArgumentParser, name: str, required: bool = False) -> None:
        flag = name.replace("_", "-")
        g = sp.add_mutually_exclusive_group(required=required)
        g.add_argument(f"--{flag}", dest=name)
        g.add_argument(f"--{flag}-file", dest=f"{name}_file")

    topic = sub.add_parser("topic", help="Topics").add_subparsers(dest="op", required=True)
    sp = topic.add_parser("new")
    sp.add_argument("--title", required=True)
    text_opt(sp, "purpose", required=True)
    text_opt(sp, "done_signal", required=True)
    sp.add_argument("--repo", action="append", help="a repo the Topic works on; repeatable, the first is the main one")
    sp.add_argument("--item", type=int)
    sp.add_argument("--chat")
    sp = topic.add_parser("list")
    sp.add_argument("--all", action="store_true")
    sp = topic.add_parser("show")
    sp.add_argument("topic")
    sp.add_argument("--json", action="store_true")
    sp = topic.add_parser("set")
    sp.add_argument("topic")
    sp.add_argument("--title")
    sp.add_argument("--chat")
    sp.add_argument("--add-repo", action="append")
    sp.add_argument("--remove-repo", action="append")
    sp.add_argument("--item", type=int)
    text_opt(sp, "purpose")
    text_opt(sp, "done_signal")
    for name in ("archive", "unarchive"):
        topic.add_parser(name).add_argument("topic")
    topic.add_parser("board").add_argument("topic")
    sp = topic.add_parser("idle")
    sp.add_argument("--days", type=float, default=IDLE_DAYS)

    backlog = sub.add_parser("backlog").add_subparsers(dest="op", required=True)
    sp = backlog.add_parser("add")
    sp.add_argument("topic")
    text_opt(sp, "text", required=True)
    sp = backlog.add_parser("rm")
    sp.add_argument("topic")
    sp.add_argument("entry")

    task = sub.add_parser("task").add_subparsers(dest="op", required=True)
    sp = task.add_parser("add")
    sp.add_argument("topic")
    sp.add_argument("--kind", required=True, choices=KINDS)
    sp.add_argument("--title", required=True)
    text_opt(sp, "detail")
    sp.add_argument("--depends")
    sp.add_argument("--repo", help="the repo this Task works on, one of the Topic's (default: the main one)")
    sp = task.add_parser("edit")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--kind", choices=KINDS)
    sp.add_argument("--title")
    text_opt(sp, "detail")
    sp.add_argument("--depends", help="comma list; empty string clears")
    sp.add_argument("--repo", help="one of the Topic's repos; empty string means the main one")
    sp = task.add_parser("ready")
    sp.add_argument("topic")
    sp = task.add_parser("inputs")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp = task.add_parser("start")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--chat")
    sp.add_argument("--item", type=int)
    sp = task.add_parser("takeover")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--chat", required=True)
    sp = task.add_parser("waiting")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--off", action="store_true")
    sp = task.add_parser("finish")
    sp.add_argument("topic")
    sp.add_argument("task")
    text_opt(sp, "conclusion", required=True)
    sp.add_argument("--artifact", action="append")
    sp = task.add_parser("stop")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--reason", required=True)

    sp = sub.add_parser("route", help="which agent, model and effort a role of a Task kind gets")
    sp.add_argument("kind", choices=KINDS)
    sp.add_argument("role")
    sp.add_argument("--agent")
    sp.add_argument("--model")

    worker = sub.add_parser("worker").add_subparsers(dest="op", required=True)
    sp = worker.add_parser("launch")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--call", required=True)
    sp.add_argument("--role", required=True)
    sp.add_argument("--mode", required=True, choices=("read", "write"))
    text_opt(sp, "spec", required=True)
    sp.add_argument("--title")
    sp.add_argument("--schema")
    sp.add_argument("--effort", choices=("low", "medium", "high", "xhigh"), help="overrides the agent's default effort")
    sp.add_argument("--agent")
    sp.add_argument("--model")
    sp.add_argument("--repo")
    sp.add_argument("--base", help="write mode: branch, tag or commit the child worktree starts from (default: the repo's base)")
    sp = worker.add_parser("worktree", help="a child worktree for the owner itself, reclaimed like a worker")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("--call", required=True)
    sp.add_argument("--base")
    sp.add_argument("--repo")
    sp = worker.add_parser("check")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("call")
    sp.add_argument("--schema")
    sp = worker.add_parser("release")
    sp.add_argument("topic")
    sp.add_argument("task")
    sp.add_argument("call")
    sp.add_argument("--merged", action="store_true")
    sp.add_argument("--discard", action="store_true")

    sp = sub.add_parser("bot", help="write a dispatch bot's SOUL.md and, for a Claude bot, its slim settings")
    sp.add_argument("op", choices=("setup", "home"))
    sp.add_argument("bot")
    sp.add_argument("--agent", choices=("claude", "antigravity"))
    sp.add_argument("--soul")

    sp = sub.add_parser("chat", help="close finished chats in Orca's window (brings Orca to the front briefly)")
    sp.add_argument("op", choices=("close",))
    sp.add_argument("--title", action="append", required=True, help="text in the chat's sidebar title; repeatable")

    sp = sub.add_parser("owner", help="the bot that coordinates a Task kind, or the Topic itself")
    sp.add_argument("kind", choices=("topic", *KINDS))

    sp = sub.add_parser("snapshot", help="commit the working tree as it stands (untracked files too) without changing it")
    sp.add_argument("--repo", default=".")

    rt = sub.add_parser("retro").add_subparsers(dest="op", required=True)
    sp = rt.add_parser("digest")
    sp.add_argument("--days", type=float, default=14.0)
    sp.add_argument("--include-reviewed", action="store_true")
    sp.add_argument("--out", required=True)
    sp = rt.add_parser("mark")
    sp.add_argument("--retro", required=True, help="the retro Task that reviewed them, as <topic>/<task>")
    sp.add_argument("--task", action="append", required=True, help="<topic>/<task>, repeatable")

    sp = sub.add_parser("gc")
    sp.add_argument("--topic")
    sp.add_argument("--apply", action="store_true")
    sp.add_argument("--json", action="store_true")
    return p


COMMANDS: dict[str, Callable[[Store, Runner, argparse.Namespace], None]] = {
    "topic": cmd_topic, "backlog": cmd_backlog, "task": cmd_task, "route": cmd_route,
    "worker": cmd_worker, "gc": cmd_gc, "snapshot": cmd_snapshot, "retro": cmd_retro, "owner": cmd_owner, "bot": cmd_bot, "chat": cmd_chat,
}


def main(argv: list[str] | None = None, store: Store | None = None, runner: Runner | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        COMMANDS[args.cmd](store or Store(), runner or SubprocessRunner(), args)
    except (StoreError, route.RouteError, launch.LaunchError, gc.ReleaseError, bots.BotError, CommandError) as err:
        print(f"ERROR={err}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
