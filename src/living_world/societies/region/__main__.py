import argparse
import json
from pathlib import Path

import uvicorn

from ..model import Command
from .engine import Regional
from .report import inspector, report
from .state import H, build
from .trial import HOME, LINE, Repeat, repeat
from .views import perspective


def main(args: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="region")
    p.add_argument(
        "op",
        choices="init run report replay inspect pause fork enter say action direction wait view repeat usage resume".split(),
    )
    p.add_argument("line", nargs="?", default="region")
    p.add_argument("--home", type=Path, default=HOME)
    p.add_argument("--until", type=int, default=24, help="Absolute elapsed hours")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--village", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--port", type=int, default=8645)
    p.add_argument("--rev", type=int)
    p.add_argument("--actor", default="")
    p.add_argument("--to", default="")
    p.add_argument("--text", default="")
    c = p.parse_args(args)
    a = Regional(c.home)
    if c.op == "repeat":
        if not c.live or c.home != HOME or c.seed != 42 or c.village or c.until != 24:
            p.error("Use repeat --live only for B15")
        repeat(HOME)
        return
    if c.live:
        p.error("Only B15 can use live inference")
    if c.op == "inspect":
        uvicorn.run(inspector(a), host="127.0.0.1", port=c.port)
        return
    if c.op == "usage":
        print(json.dumps(Repeat(c.home).usage(), indent=2))
        return
    if c.op == "pause":
        a.pause(c.line)
    elif c.op == "report":
        print(json.dumps(report(a, c.line, c.rev), indent=2))
    elif c.op == "replay":
        print(a.replay(c.line))
    elif c.op == "view":
        _, w = a.load(c.line, c.rev)
        if not w.player:
            p.error("Enter a branch first")
        print(perspective(w, w.player))
    elif c.line == LINE or c.to == LINE:
        p.error("Reserved live journal")
    elif c.op == "init":
        a.start(c.line, build(c.seed, not c.village))
    elif c.op == "fork":
        if not c.to:
            p.error("Supply --to")
        a.fork(c.line, c.to, c.rev)
    else:
        if c.op == "enter":
            with a.connect() as db:
                if not db.execute(
                    "SELECT 1 FROM lines WHERE name=? AND parent!=''", (c.line,)
                ).fetchone():
                    p.error("Fork before entering")
        cmd = (
            None
            if c.op == "resume"
            else Command(
                kind="advance" if c.op == "run" else c.op,
                until=c.until * H,
                actor=c.actor,
                target=c.to,
                text=c.text,
            )
        )
        rev, w = a.run(c.line, cmd)
        print(json.dumps(dict(revision=rev, seconds=w.at)))


if __name__ == "__main__":
    main()
