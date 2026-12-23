"""Independent append-only round journal with resumable input-bound decisions."""

import json
import zlib
from pathlib import Path
from sqlite3 import Connection, Row
from threading import Lock
from typing import Protocol, cast

from pydantic import TypeAdapter

from ..domain import Invalid, content_digest, digest
from ..persistence import Conflict, Database
from ..providers import Unavailable
from .engine import Ask, Round
from .minds import Task, fixture
from .model import Command, Event, Proposal, Ruling, Society
from .region.state import Region

SCHEMA = """
CREATE TABLE IF NOT EXISTS lines(name TEXT PRIMARY KEY,parent TEXT,base INTEGER);
CREATE TABLE IF NOT EXISTS frames(line TEXT,rev INTEGER,at INTEGER,state BLOB,cmd TEXT,
 events TEXT,replies TEXT,hash TEXT,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS pending(line TEXT PRIMARY KEY,rev INTEGER,cmd TEXT,paused INTEGER);
CREATE TABLE IF NOT EXISTS work(line TEXT,rev INTEGER,key TEXT,response TEXT,PRIMARY KEY(line,rev,key));
"""
EVENTS = TypeAdapter(list[Event])


def encode(w: Society | Region) -> bytes:
    return zlib.compress(w.model_dump_json().encode(), 1)


def decode[W: Society | Region](row: Row, model: type[W]) -> W:
    w = model.model_validate_json(zlib.decompress(row["state"]))
    if digest(w) != row["hash"]:
        raise Invalid("Snapshot mismatch")
    return cast(W, w)


def reply(t: Task, raw: str) -> Proposal | Ruling:
    return t.parse(raw)


class Frame(Protocol):
    events: list[Event]
    interrupt: bool

    def step(self, cmd: Command) -> None: ...


class Journal[W: Society | Region](Database):
    model: type[W]
    checkpoint_every = 1

    def frame(self, w: W, ask: Ask, workers: int) -> Frame:
        raise NotImplementedError

    def offline(self, task: Task) -> Proposal | Ruling:
        return fixture(task)

    def start(self, name: str, w: W, parent: str = "", base: int = 0) -> None:
        w.check()
        with self.connect() as db:
            db.execute("INSERT INTO lines VALUES(?,?,?)", (name, parent, base))
            db.execute(
                "INSERT INTO frames VALUES(?,0,?,?,'','[]','{}',?)", (name, w.at, encode(w), digest(w))
            )

    @staticmethod
    def last(db: Connection, name: str, rev: int | None = None) -> Row:
        row = db.execute(
            "SELECT * FROM frames WHERE line=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
            (name, rev, rev),
        ).fetchone()
        if not isinstance(row, Row):
            raise Invalid("No such revision")
        return row

    def load(self, name: str, rev: int | None = None) -> tuple[int, W]:
        with self.connect() as db:
            row = self.last(db, name, rev)
            if row["state"] is not None:
                return row["rev"], decode(row, self.model)
            base = db.execute(
                "SELECT * FROM frames WHERE line=? AND rev<? AND state IS NOT NULL ORDER BY rev DESC LIMIT 1",
                (name, row["rev"]),
            ).fetchone()
            w = decode(base, self.model)
            self.verify(db, name, w, base["rev"], row["rev"])
            return row["rev"], w

    def fork(self, name: str, new: str, rev: int | None = None) -> None:
        base, w = self.load(name, rev)
        self.start(new, w, name, base)

    def pause(self, name: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE pending SET paused=1 WHERE line=?", (name,))

    def recorder(self, w: W, name: str, rev: int, answers: dict[str, str], ask: Ask | None) -> Ask:
        lock = Lock()

        def obtain(t: Task) -> Proposal | Ruling:
            key = json.dumps([t.actor, t.role, content_digest([rev, digest(t), w.routes])])
            if ask is None:
                if key not in answers:
                    raise Invalid("Missing recorded input")
                return reply(t, answers.pop(key))
            with self.connect() as db:
                self.guard(db, name, rev)
                saved = db.execute(
                    "SELECT response FROM work WHERE line=? AND rev=? AND key=?",
                    (name, rev, key),
                ).fetchone()
            if saved:
                raw = saved[0]
            else:
                raw = ask(t).model_dump_json(exclude_defaults=True)
                with self.connect() as db:
                    db.execute("INSERT INTO work VALUES(?,?,?,?)", (name, rev, key, raw))
            with lock:
                answers[key] = raw
            return reply(t, raw)

        return obtain

    def run(
        self,
        name: str,
        cmd: Command | None = None,
        *,
        expected: int | None = None,
        workers: int = 4,
        ask: Ask | None = None,
    ) -> tuple[int, W]:
        with self.writer(name):
            rev, w = self.load(name)
            if expected is not None and rev != expected:
                raise Conflict("Stale revision")
            if w.routes and ask is None:
                raise Unavailable("Live branch needs an explicit budget")
            with self.connect() as db:
                old = db.execute("SELECT * FROM pending WHERE line=?", (name,)).fetchone()
                if cmd is None:
                    if old is None:
                        raise Invalid("Nothing pending")
                    cmd = Command.model_validate_json(old["cmd"])
                    db.execute("UPDATE pending SET paused=0 WHERE line=?", (name,))
                elif old:
                    raise Conflict("Resume pending work first")
                else:
                    if cmd.kind in {"wait", "advance"} and cmd.until <= w.at:
                        raise Invalid("Choose a future time")
                    db.execute(
                        "INSERT INTO pending VALUES(?,?,?,0)", (name, rev, cmd.model_dump_json())
                    )
            while True:
                answers: dict[str, str] = {}
                step = self.frame(w, self.recorder(w, name, rev, answers, ask or self.offline), workers)
                try:
                    step.step(cmd)
                except Invalid:
                    with self.connect() as db:
                        db.execute("DELETE FROM pending WHERE line=?", (name,))
                        db.execute("DELETE FROM work WHERE line=?", (name,))
                    raise
                done = cmd.kind not in {"wait", "advance"} or w.at >= cmd.until or step.interrupt
                with self.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    self.guard(db, name, rev)
                    if self.last(db, name)["rev"] != rev:
                        raise Conflict("Lost revision")
                    db.execute(
                        "INSERT INTO frames VALUES(?,?,?,?,?,?,?,?)",
                        (
                            name,
                            rev + 1,
                            w.at,
                            encode(w) if done or (rev + 1) % self.checkpoint_every == 0 else None,
                            cmd.model_dump_json(),
                            EVENTS.dump_json(step.events).decode(),
                            json.dumps(answers, sort_keys=True),
                            digest(w),
                        ),
                    )
                    db.execute("DELETE FROM work WHERE line=?", (name,))
                    if done:
                        db.execute("DELETE FROM pending WHERE line=?", (name,))
                    else:
                        db.execute("UPDATE pending SET rev=rev+1 WHERE line=?", (name,))
                rev += 1
                if done:
                    return rev, w

    @staticmethod
    def guard(db: Connection, name: str, rev: int) -> None:
        if not db.execute(
            "SELECT 1 FROM pending WHERE line=? AND rev=? AND paused=0", (name, rev)
        ).fetchone():
            raise Unavailable("Paused")

    def replay(self, name: str) -> int:
        rev, w = self.load(name, 0)
        with self.connect() as db:
            return self.verify(db, name, w, rev, self.last(db, name)["rev"])

    def verify(self, db: Connection, name: str, w: W, rev: int, end: int) -> int:
        for row in db.execute(
            "SELECT * FROM frames WHERE line=? AND rev>? AND rev<=? ORDER BY rev", (name, rev, end)
        ):
            answers = json.loads(row["replies"])

            step = self.frame(w, self.recorder(w, name, rev, answers, None), 1)
            step.step(Command.model_validate_json(row["cmd"]))
            rev += 1
            if (
                answers
                or rev != row["rev"]
                or digest(w) != row["hash"]
                or row["state"] is not None
                and decode(row, self.model) != w
                or row["at"] != w.at
                or step.events != EVENTS.validate_json(row["events"])
            ):
                raise Invalid(f"Replay diverged at {rev}")
        if rev != end:
            raise Invalid("Missing frame")
        return rev


class Archive(Journal[Society]):
    model = Society

    def __init__(self, root: Path) -> None:
        super().__init__(root / "societies", "simulation.sqlite3", SCHEMA)

    def frame(self, w: Society, ask: Ask, workers: int) -> Frame:
        return Round(w, ask, workers)
