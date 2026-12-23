"""Reproduce the archived crisis with the old rules in isolated interpreters."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from living_world.application.journal import checksum
    from living_world.domain import DAY, digest
    from living_world.domain.state import World
    from living_world.simulation import clock, freight, politics

elif "--worker" in sys.argv:
    # This process has only the historical source tree on PYTHONPATH.
    from importlib import import_module

    old = "living_world.societies.communities."
    clock, freight, politics = (import_module(old + name) for name in ("clock", "freight", "politics"))
    checksum = import_module(old + "journal").checksum
    World = import_module(old + "state").World
    from living_world.domain import DAY, digest

ARMS = ("base", "trade", "pledge", "water", "grain", "both")


def compare(path: Path, arm: str) -> dict[str, object]:
    if not Path(freight.__file__).is_relative_to(Path.cwd() / "src"):
        raise RuntimeError("Unexpected reference package")
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        blob, cmd, events, answers, expected = db.execute(
            "SELECT state,cmd,events,replies,hash FROM frames WHERE line=? AND rev=?",
            ("e-generations", 578),
        ).fetchone()
    w = World.model_validate_json(zlib.decompress(blob))
    assert w.day == 17275 and w.seed == 42 and checksum(w, cmd, events, answers) == expected
    w.local = False
    town = "Greyhaven"
    initial = w.economy.hunger_deaths
    missed = w.economy.missed_meals
    if arm == "pledge":
        w.economy.pledge[w.economy.markets[town].delegate] = True
    if arm in {"grain", "both"}:
        freight.commission(w, w.economy.markets[town].delegate, True)
    if arm in {"water", "both"}:
        politics.reserve(w, w.civic.leaders[town], True)
    series = []
    for day in range(1, 366):
        clock.advance(w, w.at + DAY)
        if day in {1, 7, 25, 30, 45, 58, 69, 90, 365}:
            w.check()
            series.append(
                [
                    day,
                    sum(w.people[k].town == town for k in w.living()),
                    w.economy.stock[town + " market"]["grain"],
                    w.economy.hunger_deaths - initial,
                    w.economy.missed_meals - missed,
                ]
            )
        w.events.clear()
    return dict(revision="a447bdc", policy=arm, source=expected, timeline=series, digest=digest(w))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("copy", type=Path, help="stable standalone copy of generations.sqlite3")
    p.add_argument("--worker", choices=ARMS)
    p.add_argument("--reverse", action="store_true")
    args = p.parse_args()
    if args.worker:
        print(json.dumps(compare(args.copy, args.worker)))
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive = subprocess.check_output(
            ["git", "archive", "a447bdc", "src", "rules"], cwd=Path(__file__).resolve().parents[1]
        )
        for arm in reversed(ARMS) if args.reverse else ARMS:
            dest = root / arm
            dest.mkdir()
            subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)
            if arm == "trade":
                # The experimental edit exists only in this disposable export.
                src = dest / "src/living_world/societies/communities/freight.py"
                original = src.read_text()
                guard = " or not e.pledge.get(n, False)"
                assert original.count(guard) == 1
                src.write_text(original.replace(guard, ""))
            run = subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    str(args.copy.resolve()),
                    "--worker",
                    arm,
                ],
                cwd=dest,
                env=os.environ | {"PYTHONPATH": str(dest / "src")},
                text=True,
                capture_output=True,
            )
            print(
                run.stdout.strip()
                if not run.returncode
                else json.dumps(dict(policy=arm, error=run.stderr)),
                flush=True,
            )


if __name__ == "__main__":
    main()
