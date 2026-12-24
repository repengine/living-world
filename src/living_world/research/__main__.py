"""Standalone campaign, reproducible controls and separate research interface."""

import argparse
import json
from pathlib import Path

import uvicorn

from ..application.journal import Ledger
from ..application.library import home
from ..domain import digest
from ..domain.state import DAY, Command, Invalid, World, timestamp
from ..settings.coast import opening
from ..settings.layout import layouts
from ..simulation import decisions, economy
from ..simulation.clock import block


def report(w: World) -> dict[str, object]:
    return dict(
        day=w.day,
        seconds=w.at,
        time=timestamp(w.at),
        seed=w.seed,
        hash=digest(w),
        population=len(w.people),
        living=w.living(),
        alive=sum(p.alive for p in w.people.values()),
        towns=w.population(),
        model=w.model,
        mode="local" if w.local else "policy",
        player=w.player,
        busy_until=w.tasks[w.player].due if w.player in w.tasks else 0,
        events=w.serial,
        kinds=w.counters,
        generations=max(p.generation for p in w.people.values()),
        births=w.society.births,
        offices=w.civic.leaders,
        treasury=w.treasury,
        unpaid=sum(p.arrears for p in w.people.values()),
        economy=economy.report(w),
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=home())
    parser.add_argument("--line", default="community")
    commands = parser.add_subparsers(required=True, dest="op")
    init = commands.add_parser("init")
    init.add_argument("--local", action="store_true")
    init.add_argument("--village", action="store_true")
    init.add_argument("--layout", choices=list(layouts()), default="compact")
    init.add_argument("--seed", type=int, default=42)
    init.add_argument("--block", nargs=2, action="append", default=[])
    run = commands.add_parser("run")
    run.add_argument("--days", type=int)
    run.add_argument("--resume", action="store_true")
    for op in ["play", "inspect"]:
        commands.add_parser(op).add_argument("--port", type=int, default=8651 if op == "play" else 8652)
    for op in ["report", "pause", "replay", "lines"]:
        commands.add_parser(op)
    enter = commands.add_parser("enter")
    enter.add_argument("new")
    enter.add_argument("--rev", type=int)
    enter.add_argument("--newcomer", default="")
    enter.add_argument("--resident", default="")
    fork = commands.add_parser("fork")
    fork.add_argument("new")
    fork.add_argument("--rev", type=int)
    turn = commands.add_parser("turn")
    turn.add_argument("kind")
    turn.add_argument("text")
    turn.add_argument("--target", default="")
    history = commands.add_parser("events")
    history.add_argument("--limit", type=int, default=30)
    history.add_argument("--before", type=int)
    history.add_argument("--viewer", default="")
    c = parser.parse_args(argv)
    a = Ledger(c.home)
    line = c.line
    if c.op == "init":
        w = opening(c.seed, not c.village, layout=c.layout)
        if c.local:
            w.local, w.model = True, decisions.MODEL
        for kind, days in c.block:
            block(w, kind, int(days))
        a.start(line, w)
    elif c.op == "enter":
        a.enter(line, c.new, c.resident, c.newcomer, c.rev)
        line = c.new
    elif c.op == "fork":
        a.fork(line, c.new, c.rev)
        line = c.new
    elif c.op == "run":
        if c.resume:
            a.run(line, None)
        elif c.days:
            a.run(line, Command(kind="advance", until=c.days * DAY))
        else:
            raise Invalid("Set a target day or resume.")
    elif c.op == "turn":
        a.run(line, Command(kind=c.kind, text=c.text, target=c.target))
    elif c.op == "pause":
        a.pause(line)
    elif c.op == "replay":
        print(json.dumps({"verified": a.replay(line)}))
        return
    elif c.op == "lines":
        print(json.dumps(a.lines()))
        return
    elif c.op == "events":
        print(
            json.dumps(
                [
                    e.model_dump(
                        exclude={
                            "movement",
                            "choice",
                            "actor_id",
                            "skill",
                            "beneficiary",
                            "counterparty",
                        }
                        if c.viewer
                        else set()
                    )
                    for e in a.history(line, limit=c.limit, before=c.before, viewer=c.viewer)
                ],
                indent=2,
            )
        )
        return
    elif c.op in {"play", "inspect"}:
        from ..browser import player
        from .browser import inspector

        uvicorn.run((player if c.op == "play" else inspector)(a, line), host="127.0.0.1", port=c.port)
        return
    rev, w = a.load(line)
    print(
        json.dumps(
            dict(report(w), revision=rev, pending=a.pending(line), usage=a.usage(line)), indent=2
        )
    )


if __name__ == "__main__":
    main()
