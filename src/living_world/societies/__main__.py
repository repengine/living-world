"""The prototype lives outside the release database and HTTP surface."""

import argparse
import json
from pathlib import Path

import uvicorn

from ..domain import DAY
from .archive import Archive
from .inspector import inspector
from .meter import Allocation, Meter, Trial
from .model import Command, create
from .region.trial import HOME
from .reports import markdown, play_view, report


def main(args: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="society")
    p.add_argument(
        "operation",
        choices=(
            "init",
            "run",
            "resume",
            "pause",
            "fork",
            "delay",
            "report",
            "replay",
            "inspect",
            "usage",
            "benchmark",
            "enter",
            "say",
            "wait",
            "inquiry",
            "action",
            "direction",
            "view",
        ),
    )
    p.add_argument("line", nargs="?", default="greyhaven")
    p.add_argument("--home", type=Path, default=HOME)
    p.add_argument("--setting", choices=("village", "town", "station"), default="village")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--until", type=int, help="Absolute elapsed days")
    p.add_argument("--rev", type=int)
    p.add_argument("--to", default="")
    p.add_argument("--actor", default="")
    p.add_argument("--text", default="")
    p.add_argument("--port", type=int, default=8644)
    p.add_argument("--live", action="store_true")
    p.add_argument("--markdown", action="store_true")
    p.add_argument("--budget", type=int)
    p.add_argument("--allocation", type=Path, help="Reviewed trial allocation file")
    c = p.parse_args(args)
    op = c.operation
    if c.live and op != "benchmark" and not c.allocation:
        p.error("Live campaigns locked until joint review")
    a = Archive(c.home)
    m = Meter(c.home)
    out: dict[str, object] = {}
    trial = None
    if c.allocation:
        if not c.live or op == "benchmark":
            p.error("Use a reviewed allocation with --live only after the benchmark")
        results = m.report()
        if not results["attempts"]:
            p.error("Benchmark results required")
        trial = Trial(c.home, Allocation.model_validate_json(c.allocation.read_bytes()))
    if op == "inspect":
        uvicorn.run(inspector(a, m), host="127.0.0.1", port=c.port)
        return
    if op == "benchmark":
        if not c.live or c.budget != 40:
            p.error("Requires --live --budget 40")
        out = m.benchmark()
    elif op == "usage":
        out = (trial or m).report()
    elif op == "init":
        w = create(c.setting, c.seed)
        if trial:
            w.routes = dict(trial.allocation.routes)
        a.start(c.line, w)
    elif op == "report":
        out = report(a, c.line, c.rev)
    elif op == "replay":
        out = {"verified_revision": a.replay(c.line)}
    elif op == "fork":
        if not c.to:
            p.error("Choose --to BRANCH")
        a.fork(c.line, c.to, c.rev)
    elif op == "pause":
        a.pause(c.line)
    elif op == "view":
        out = play_view(a, c.line)
    else:
        if op in ("run", "wait") and not c.until:
            p.error("Choose --until DAYS")
        cmd = (
            None
            if op == "resume"
            else Command.model_validate(
                dict(
                    kind="advance" if op == "run" else op,
                    until=(c.until or 0) * DAY,
                    actor=c.actor,
                    text=c.text,
                    target=c.to,
                )
            )
        )
        if trial and (
            not trial.allocation.routes or trial.allocation.routes != a.load(c.line)[1].routes
        ):
            p.error("Trial routes differ from frozen branch settings")
        rev, w = a.run(c.line, cmd, expected=c.rev, ask=trial)
        out = play_view(a, c.line) if w.player else dict(revision=rev, elapsed=w.at / DAY)
    print(markdown(out) if c.markdown else json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
