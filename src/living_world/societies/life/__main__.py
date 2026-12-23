"""Offline by default. Only the guarded trial command can reach a subscription."""

import argparse
import json
import sys
from pathlib import Path

import uvicorn

from ...domain import DAY, Invalid, digest
from ...infrastructure.inference import Local
from ..model import Command
from ..region.state import H
from ..region.trial import HOME
from .browser import inspect, player
from .journal import Ledger
from .report import compare, report
from .routing import provider
from .world import opening


def main(argv: list[str]) -> None:
    if argv and argv[0] == "benchmark":
        from . import benchmark

        return benchmark.main(argv[1:])
    if argv and argv[0] == "train":
        from . import training

        return training.main(argv[1:])
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=HOME)
    p.add_argument("--line", default="village")
    p.add_argument("--model-port", type=int, default=8698)
    sub = p.add_subparsers(dest="op", required=True)
    init = sub.add_parser("init")
    init.add_argument("--local", action="store_true")
    styles = init.add_mutually_exclusive_group()
    styles.add_argument("--evidence-first", action="store_true")
    styles.add_argument("--adaptive", action="store_true")
    init.add_argument("--coast", action="store_true")
    run = sub.add_parser("run")
    group = run.add_mutually_exclusive_group(required=True)
    group.add_argument("--days", type=int)
    group.add_argument("--hours", type=int)
    group.add_argument("--resume", action="store_true")
    run.add_argument("--workers", type=int, choices=[1, 2, 4], default=4)
    for name in ("fork", "enter"):
        cmd = sub.add_parser(name)
        cmd.add_argument("new")
        cmd.add_argument("--rev", type=int)
        if name == "enter":
            select = cmd.add_mutually_exclusive_group(required=True)
            select.add_argument("--resident", default="")
            select.add_argument("--newcomer", default="")
    for name, port in (("play", 8647), ("inspect", 8648)):
        sub.add_parser(name).add_argument("--port", default=port, type=int)
    sub.add_parser("report").add_argument("--rev", type=int)
    sub.add_parser("compare").add_argument("other")
    for name in ("replay", "pause", "trial"):
        sub.add_parser(name)
    args = p.parse_args(argv)
    if args.op == "trial":
        from .trial import trial

        if args.home != HOME or args.model_port != 8698 or args.line != "village":
            raise Invalid("The comparison has a fixed allocation, path and model")
        trial()
        return
    a = Ledger(args.home)
    line = args.line
    if args.op == "init":
        if (args.evidence_first or args.adaptive) and not args.local:
            raise Invalid("Selecting a decoder requires --local")
        local = Local(args.model_port, evidence=args.evidence_first, adaptive=args.adaptive)
        w = opening(both=not args.coast)
        if args.local:
            w.routes = dict.fromkeys(["Character", "Reflection"], local.identity)
        a.start(line, w)
    elif args.op == "run":
        _, w = a.load(line)
        local = Local.restore(args.model_port, w.routes.get("Character", ""))
        target = (args.days or 0) * DAY + (args.hours or 0) * H
        action = None if args.resume else Command(kind="wait" if w.player else "advance", until=target)
        a.run(line, action, ask=provider(local) if w.routes else None, workers=args.workers)
    elif args.op == "report":
        print(json.dumps(report(a, line, args.rev), indent=2))
        return
    elif args.op == "compare":
        print(json.dumps(compare(a, line, args.other), indent=2))
        return
    elif args.op == "replay":
        print(json.dumps({"verified": a.replay(line)}))
        return
    elif args.op == "fork":
        a.fork(line, args.new, args.rev)
        line = args.new
    elif args.op == "enter":
        a.enter(line, args.new, args.resident, args.newcomer, args.rev)
        line = args.new
    elif args.op == "pause":
        a.pause(line)
    else:
        if args.op == "play":
            _, w = a.load(line)
            if not w.player:
                raise Invalid("Select a player branch first")
            local = Local.restore(args.model_port, w.routes.get("Character", ""))
            app = player(a, line, provider(local) if w.routes else None)
        else:
            app = inspect(a)
        uvicorn.run(app, host="127.0.0.1", port=args.port)
        return
    rev, w = a.load(line)
    print(json.dumps(dict(line=line, revision=rev, seconds=w.at, hash=digest(w))))


if __name__ == "__main__":
    main(sys.argv[1:])
