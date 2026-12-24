"""One nonrenewable D27 window, isolated from every previous allocation."""

import json
from collections import Counter
from pathlib import Path

from ...domain import DAY, ROOT, Invalid
from ...domain.inference import Unavailable
from ...infrastructure.inference import Local
from .. import meter
from ..minds import Task
from ..model import Command, Proposal, Ruling
from ..region.trial import HOME, Repeat
from .journal import Ledger
from .routing import REMOTE, provider
from .world import opening

LINE = "greyhaven-alderwick-d27"
LIMIT = meter.Allocation(
    reviewed=True, name=LINE, requests=10, weekly_points=1, routes={"Adjudicator": "gpt-6-luna"}
)


class Window(Repeat):
    def __init__(self, root: Path) -> None:
        super().__init__(root, LIMIT)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS stopped(reason TEXT)")

    def seal(self, reason: str) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO stopped VALUES(?)", (reason,))

    def remaining(self) -> None:
        with self.connect() as db:
            if db.execute("SELECT 1 FROM stopped").fetchone():
                raise Unavailable("Trial closed for review")
            if db.execute("SELECT COUNT(*) FROM samples").fetchone()[0] >= LIMIT.requests:
                raise Unavailable("Ten submissions reached")
            if db.execute(
                "SELECT 1 FROM samples WHERE status NOT IN ('ok','rejected') OR tokens IS NULL"
            ).fetchone():
                raise Unavailable("Missing usage or response")
        if not self.observe(meter.weekly):
            raise Unavailable("Change in weekly allowance or window")

    def __call__(self, t: Task) -> Proposal | Ruling:
        self.remaining()
        result = super().__call__(t)
        self.observe(meter.weekly)
        return result


def reconcile(a: Ledger, window: Window) -> None:
    with a.connect() as db:
        rows = [
            pair
            for r in db.execute("SELECT replies FROM frames WHERE line=?", (LINE,))
            for pair in json.loads(r[0]).items()
        ]
        rows.extend(
            (r[0], r[1]) for r in db.execute("SELECT key,response FROM work WHERE line=?", (LINE,))
        )
    accepted = Counter(
        (json.loads(key)[0], raw) for key, raw in rows if json.loads(key)[1] == "Adjudicator"
    )
    with window.connect() as db:
        charged = Counter(
            (r[0], r[1])
            for r in db.execute(
                "SELECT actor,answer FROM samples JOIN audit USING(slot) WHERE status='ok'"
            )
        )
    if accepted != charged:
        raise Invalid("Unreconciled remote decisions")


def day(a: Ledger, window: Window, local: Local) -> None:
    with window.writer(LINE):
        try:
            w = opening()
            w.routes = {
                "Character": local.identity,
                "Reflection": local.identity,
                "Adjudicator": REMOTE,
            }
            with a.connect() as db:
                exists = db.execute("SELECT 1 FROM lines WHERE name=?", (LINE,)).fetchone()
                pending = db.execute("SELECT cmd FROM pending WHERE line=?", (LINE,)).fetchone()
            if not exists:
                a.start(LINE, w)
            if a.load(LINE, 0)[1] != w:
                raise Invalid("Invalid D27 starting state")
            reconcile(a, window)
            rev = a.replay(LINE)
            _, current = a.load(LINE)
            cmd = Command(kind="advance", until=DAY)
            if current.at >= DAY or pending and Command.model_validate_json(pending[0]) != cmd:
                raise Invalid("Trial already complete or invalid target")
            window.remaining()
            call = provider(local, window)

            def guarded(task: Task) -> Proposal | Ruling:
                # A local call must also stop once the trial has hit its cutoff.
                window.remaining()
                return call(task)

            rev, end = a.run(LINE, None if pending else cmd, expected=rev, workers=1, ask=guarded)
            if end.at != DAY or end.player or a.replay(LINE) != rev:
                raise Invalid("Invalid hybrid checkpoint")
            reconcile(a, window)
            window.observe(meter.weekly)
            window.seal("24 hours")
        except Exception:
            a.pause(LINE)
            window.seal("Stopped for review")
            raise


def trial() -> None:
    roadmap = (ROOT / "AUTONOMOUS_LIFE.md").read_text()
    if roadmap.count("[Complete]") != 27 or not any(
        s.startswith("## Phase 27 — ") and s.endswith("[Active]") for s in roadmap.splitlines()
    ):
        raise Unavailable("D0–D26 require acceptance evidence before any subscription work")
    window = Window(HOME)
    try:
        day(Ledger(HOME), window, Local(adaptive=True))
    finally:
        print(json.dumps(window.usage(), indent=2))
