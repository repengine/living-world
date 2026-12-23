import argparse
import json
from pathlib import Path

import uvicorn

from ..model import Command
from ..region.state import H
from ..region.trial import HOME
from .engine import Ledger
from .minds import view
from .report import browser, economy, play, scene, social, summary
from .trial import LINE, trial, usage
from .world import opening


def main(args: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="living")
    parser.add_argument(
        "op",
        choices="init run report compare replay inspect pause fork enter say action play direction wait view life economy social trial usage resume".split(),
    )
    parser.add_argument("line", nargs="?", default="opening")
    parser.add_argument("--home", type=Path, default=HOME)
    parser.add_argument("--port", type=int, default=8646)
    parser.add_argument("--until", type=int, default=24, help="absolute elapsed hours")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--policy", choices=("routines", "contact", "full"), default="full")
    parser.add_argument("--village", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--actor", default="")
    parser.add_argument("--to", default="")
    parser.add_argument("--text", default="")
    parser.add_argument("--rev", type=int)
    c = parser.parse_args(args)
    op, line = c.op, c.line
    if c.live or op == "trial":
        if (
            not c.live
            or op != "trial"
            or c.home != HOME
            or c.seed != 42
            or c.village
            or c.until != 24
            or c.workers != 1
            or c.policy != "full"
            or line != "opening"
        ):
            parser.error("Only trial --live can dispatch the approved day")
        trial(HOME)
        return
    a = Ledger(c.home)
    if op == "inspect":
        uvicorn.run(browser(a, c.home), host="127.0.0.1", port=c.port)
        return
    if op == "init":
        if line == LINE:
            parser.error("Reserved history")
        a.start(line, opening(c.seed, not c.village, c.policy))
        return
    if op == "pause":
        a.pause(line)
        return
    if op == "fork":
        if not c.to or c.to == LINE:
            parser.error("Supply a new --to branch")
        a.fork(line, c.to, c.rev)
        return
    result: object
    if op == "usage":
        result = usage(c.home)
    elif op == "report":
        result = summary(a, line, c.rev)
    elif op == "compare":
        result = {key: summary(a, key, c.rev) for key in [line, c.to]}
    elif op == "replay":
        result = a.replay(line)
    else:
        _, w = a.load(line, c.rev)
        n = c.actor or w.player
        if op in {"view", "life", "economy", "social"}:
            if n not in w.lives:
                parser.error("Choose --actor")
            if op == "view":
                result = json.loads(view(w, n))
            elif op == "life":
                result = w.lives[n].model_dump()
            else:
                result = (social if op == "social" else economy)(w, n)
        else:
            if c.rev is not None:
                parser.error("Fork before changing history")
            cmd = (
                None
                if op == "resume"
                else play(c.text)
                if op == "play"
                else Command(
                    kind="advance" if op == "run" else op,
                    actor=c.actor,
                    target=c.to,
                    text=c.text,
                    until=c.until * H,
                )
            )
            rev, after = a.run(line, cmd, workers=c.workers)
            result = scene(a, line, w.serial) if after.player else dict(revision=rev, seconds=after.at)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
