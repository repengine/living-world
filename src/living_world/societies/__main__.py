"""The prototype lives outside the release database and HTTP surface."""

import argparse
import json
from pathlib import Path

import uvicorn

from ..domain import DAY
from .archive import Archive
from .inspector import inspector
from .meter import Meter
from .model import Command, create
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
    p.add_argument("--home", type=Path, default=Path.home() / ".dnd-engine/v4-lab")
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
    c = p.parse_args(args)
    op = c.operation
    if c.live and op != "benchmark":
        p.error("Live campaigns locked until joint review")
    a = Archive(c.home)
    m = Meter(c.home)
    out: dict[str, object] = {}
    if op == "inspect":
        uvicorn.run(inspector(a, m), host="127.0.0.1", port=c.port)
        return
    if op == "benchmark":
        if not c.live or c.budget != 40:
            p.error("Requires --live --budget 40")
        out = m.benchmark()
    elif op == "usage":
        out = m.report()
    elif op == "init":
        a.start(c.line, create(c.setting, c.seed))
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
        rev, w = a.run(c.line, cmd, expected=c.rev)
        out = play_view(a, c.line) if w.player else dict(revision=rev, elapsed=w.at / DAY)
    print(markdown(out) if c.markdown else json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
