"""The sole live path for the pre-agreed seed-42 day."""

import json
from pathlib import Path

from ...domain import Invalid, digest
from ...domain.inference import Unavailable
from ...infrastructure.paths import default_home
from .. import meter
from ..archive import Journal
from ..minds import Task
from ..model import Command, Proposal, Ruling
from .engine import Regional
from .state import H, Region, build

LINE = "greyhaven-alderwick-b15"
LIMIT = meter.Allocation(
    name=LINE,
    reviewed=True,
    requests=150,
    weekly_points=2,
    routes={"Character": "gpt-6-luna", "Adjudicator": "gpt-6-luna"},
)
HOME = default_home() / "lab"
HOURS = (4, 8, 12, 18, 24)


class Repeat(meter.Trial):
    def __init__(self, root: Path, allocation: meter.Allocation = LIMIT) -> None:
        super().__init__(root, allocation)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS audit(slot INTEGER PRIMARY KEY, actor TEXT,reason TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS readings(hour INTEGER PRIMARY KEY,attempts INTEGER,used INTEGER,reset INTEGER)"
            )

    def __call__(self, t: Task) -> Proposal | Ruling:
        with self.connect() as db:
            if db.execute(
                "SELECT 1 FROM samples WHERE status NOT IN ('ok','rejected') OR tokens IS NULL"
            ).fetchone():
                raise Unavailable("Unaccounted request")
            start = db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
        try:
            return super().__call__(t)
        finally:
            with self.connect() as db:
                db.execute(
                    "INSERT INTO audit SELECT slot,?,? FROM samples WHERE slot>=?",
                    (t.actor, t.question, start),
                )

    def record(self, hour: int) -> None:
        self.observe(meter.weekly)
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO readings SELECT ?,(SELECT COUNT(*) FROM samples),used,reset FROM observations ORDER BY seq DESC LIMIT 1",
                (hour,),
            )

    def usage(self) -> dict[str, object]:
        data = self.report()
        data.pop("projections", None)
        with self.connect() as db:
            data["dispatch"] = [dict(x) for x in db.execute("SELECT * FROM audit ORDER BY slot")]
            data["checkpoints"] = [dict(x) for x in db.execute("SELECT * FROM readings ORDER BY hour")]
        return data


def repeat(root: Path) -> None:
    run_day(Regional(root), Repeat(root), build())


def run_day[W: Region](a: Journal[W], t: Repeat, start: W) -> None:
    line = t.allocation.name
    with t.writer(line):
        start.routes = dict(t.allocation.routes)
        with a.connect() as db:
            if not db.execute("SELECT 1 FROM lines WHERE name=?", (line,)).fetchone():
                a.start(line, start)
            pending = db.execute("SELECT * FROM pending WHERE line=?", (line,)).fetchone()
        if a.load(line, 0)[1] != start:
            raise Invalid("Unexpected starting world")
        a.replay(line)
        rev, w = a.load(line)
        if w.at >= 24 * H:
            raise Invalid("Repeat already finished")
        if not rev:
            t.record(0)
        try:
            for hour in HOURS:
                if w.at >= hour * H:
                    continue
                cmd = Command(kind="advance", until=hour * H)
                if pending and Command.model_validate_json(pending["cmd"]) != cmd:
                    raise Invalid("Unexpected target")
                rev, w = a.run(line, None if pending else cmd, workers=1, ask=t)
                pending = None
                if a.replay(line) != rev or w.player:
                    raise Invalid("Audit failure")
                t.record(hour)
                print(
                    json.dumps(
                        dict(hour=hour, rev=rev, sha=digest(w), attempts=t.report()["attempts"])
                    ),
                    flush=True,
                )
        except Exception:
            a.pause(line)
            t.observe(meter.weekly)
            raise
