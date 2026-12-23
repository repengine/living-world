"""Compressed monthly history and replayable interruptions, in a separate SQLite database."""

from __future__ import annotations

import json
import sqlite3
import time
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path

from pydantic import TypeAdapter

from ...domain import content_digest, digest
from ...persistence import Database
from ...providers import Unavailable
from ..archive import SCHEMA
from . import decisions
from .decisions import Ask, Question, Receipt, Reply
from .state import Command, Conflict, Event, Invalid, World

EXTRA = """
CREATE TABLE IF NOT EXISTS expenses(line TEXT,rev INTEGER,calls INTEGER,tokens_in INTEGER,
 tokens_out INTEGER,ms INTEGER,wall REAL,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS bounds(line TEXT,rev INTEGER,last INTEGER,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS witnesses(line TEXT, rev INTEGER, viewer TEXT, first INTEGER, PRIMARY KEY(line,viewer,rev));
CREATE INDEX IF NOT EXISTS chronological ON bounds(line,last);
"""
EVENTS = TypeAdapter(list[Event])


def checksum(w: World, cmd: str, events: bytes, replies: str) -> str:
    return content_digest([digest(w), cmd, events.hex(), replies])


class Ledger(Database):
    def __init__(self, root: Path, provider: Callable[[Question], Receipt] = decisions.request) -> None:
        super().__init__(root / "communities", "generations.sqlite3", SCHEMA + EXTRA)
        self.provider = provider

    def lines(self) -> list[str]:
        with self.connect() as db:
            return [r[0] for r in db.execute("SELECT name FROM lines ORDER BY name")]

    def start(self, line: str, w: World, parent: str = "", base: int = 0) -> None:
        if not line.strip() or len(line) > 80 or len(line.splitlines()) != 1:
            raise Invalid("Use a short branch name.")
        w.check()
        try:
            with self.connect() as db:
                db.execute("INSERT INTO lines VALUES(?,?,?)", (line, parent, base))
                self._write(db, line, 0, w, "", {}, 0)
        except sqlite3.IntegrityError as exc:
            raise Invalid("This story name is taken.") from exc

    def _write(
        self,
        db: sqlite3.Connection,
        line: str,
        rev: int,
        w: World,
        cmd: str,
        replies: dict[str, Receipt],
        elapsed: float,
    ) -> None:
        events = zlib.compress(EVENTS.dump_json(w.events, exclude_defaults=True), 1)
        samples = json.dumps({k: r.model_dump() for k, r in replies.items()}, sort_keys=True)
        blob = zlib.compress(w.model_dump_json().encode(), 1)
        db.execute(
            "INSERT INTO frames VALUES(?,?,?,?,?,?,?,?)",
            (line, rev, w.at, blob, cmd, events, samples, checksum(w, cmd, events, samples)),
        )
        db.execute("INSERT INTO bounds VALUES(?,?,?)", (line, rev, w.serial))
        first: dict[str, int] = {}
        for event in w.events:
            for viewer in event.audience:
                first.setdefault(viewer, event.number)
        db.executemany(
            "INSERT INTO witnesses VALUES(?,?,?,?)", ((line, rev, n, i) for n, i in first.items())
        )
        cost = decisions.usage(list(replies.values()))
        db.execute(
            "INSERT INTO expenses VALUES(?,?,?,?,?,?,?)",
            (
                line,
                rev,
                cost["calls"],
                cost["input_tokens"],
                cost["output_tokens"],
                cost["milliseconds"],
                elapsed,
            ),
        )

    def load(self, line: str, rev: int | None = None) -> tuple[int, World]:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM frames WHERE line=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
                (line, rev, rev),
            ).fetchone()
        if not row:
            raise Invalid("This revision does not exist.")
        w = World.model_validate_json(zlib.decompress(row["state"]))
        if row["hash"] != checksum(w, row["cmd"], row["events"], row["replies"]) or w.at != row["at"]:
            raise Invalid("Checkpoint verification failed.")
        return row["rev"], w

    def checkpoint_at(self, line: str, at: int) -> int:
        with self.connect() as db:
            result = db.execute(
                "SELECT MAX(rev) FROM frames WHERE line=? AND at<=?", (line, at)
            ).fetchone()[0]
            if result is None:
                raise Invalid("No checkpoint on or before this date.")
            return int(result)

    def fork(self, parent: str, new: str, rev: int | None = None) -> None:
        base, w = self.load(parent, rev)
        self.start(new, w, parent, base)

    def enter(
        self, parent: str, new: str, actor: str = "", visitor: str = "", rev: int | None = None
    ) -> tuple[int, World]:
        from .play import validate_entry

        base, w = self.load(parent, rev)
        validate_entry(w, actor, visitor)
        self.start(new, w, parent, base)
        return self.run(new, Command(kind="enter", target=actor, text=visitor), expected=0)

    def _frames(self, line: str, before: int | None, viewer: str) -> Iterator[bytes]:
        with self.connect() as db:
            cap = None
            while line:
                for row in db.execute(
                    """SELECT f.events FROM frames f JOIN bounds b ON f.line=b.line AND f.rev=b.rev
                     WHERE f.line=? AND (? IS NULL OR f.rev<=?)
                     AND (?='' OR EXISTS(SELECT 1 FROM witnesses x WHERE x.line=f.line AND x.rev=f.rev AND x.viewer=? AND (? IS NULL OR x.first<?)))
                     AND (? IS NULL OR f.rev=0 OR (SELECT last FROM bounds WHERE line=f.line AND rev=f.rev-1)<?)
                     ORDER BY f.rev DESC""",
                    (line, cap, cap, viewer, viewer, before, before, before, before),
                ):
                    yield row[0]
                row = db.execute("SELECT parent,base FROM lines WHERE name=?", (line,)).fetchone()
                if not row:
                    raise Invalid("Unknown timeline")
                line, cap = row

    def history(
        self, line: str, *, limit: int = 100, viewer: str = "", before: int | None = None
    ) -> list[Event]:
        rows = []
        for block in self._frames(line, before, viewer):
            for e in reversed(EVENTS.validate_json(zlib.decompress(block))):
                if (not viewer or viewer in e.audience) and (before is None or e.number < before):
                    rows.append(e)
                    if len(rows) >= limit:
                        return rows[::-1]
        return rows[::-1]

    def usage(self, line: str) -> dict[str, int]:
        with self.connect() as db:
            r = db.execute(
                "SELECT SUM(calls),SUM(tokens_in),SUM(tokens_out),SUM(ms),SUM(wall) FROM expenses WHERE line=?",
                (line,),
            ).fetchone()
        return dict(
            calls=r[0] or 0,
            input_tokens=r[1] or 0,
            output_tokens=r[2] or 0,
            milliseconds=r[3] or 0,
            wall_ms=round((r[4] or 0) * 1000),
        )

    def pending(self, line: str) -> bool:
        with self.connect() as db:
            return bool(db.execute("SELECT 1 FROM pending WHERE line=?", (line,)).fetchone())

    def pause(self, line: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE pending SET paused=1 WHERE line=?", (line,))

    def _guard(self, db: sqlite3.Connection, line: str, rev: int) -> None:
        if not db.execute(
            "SELECT 1 FROM pending WHERE line=? AND rev=? AND paused=0", (line, rev)
        ).fetchone():
            raise Unavailable("Paused. Resume this computation.")

    def _ask(self, line: str, rev: int, replies: dict[str, Receipt]) -> Ask:
        def invoke(q: Question) -> Reply:
            key = q.key()
            with self.connect() as db:
                self._guard(db, line, rev)
                row = db.execute(
                    "SELECT response FROM work WHERE line=? AND rev=? AND key=?", (line, rev, key)
                ).fetchone()
            if row:
                receipt = Receipt.model_validate_json(row[0])
                result = receipt.answer(q)
            else:
                receipt = self.provider(q)
                try:
                    result = receipt.answer(q)
                except ValueError as exc:
                    raise Unavailable("Invalid personal reply. Resume locally.") from exc
                with self.connect() as db:
                    db.execute(
                        "INSERT INTO work VALUES(?,?,?,?)", (line, rev, key, receipt.model_dump_json())
                    )
            replies[key] = receipt
            return result

        return invoke

    def run(self, line: str, cmd: Command | None, *, expected: int | None = None) -> tuple[int, World]:
        from .play import prepare, step

        with self.writer(line):
            rev, w = self.load(line)
            if expected is not None and rev != expected:
                raise Conflict("Stale revision")
            with self.connect() as db:
                old = db.execute("SELECT * FROM pending WHERE line=?", (line,)).fetchone()
                if cmd is None:
                    if old is None:
                        raise Invalid("No pending work.")
                    cmd = Command.model_validate_json(old["cmd"])
                    db.execute("UPDATE pending SET paused=0 WHERE line=?", (line,))
                else:
                    if old:
                        raise Conflict("Resume pending work first.")
                    cmd = prepare(w, cmd)
                    db.execute(
                        "INSERT INTO pending VALUES(?,?,?,0)", (line, rev, cmd.model_dump_json())
                    )
            wall = self.usage(line)["wall_ms"] / 1000
            while True:
                replies: dict[str, Receipt] = {}
                start = time.monotonic()
                try:
                    done = step(w, cmd, self._ask(line, rev, replies))
                    w.check()
                except Invalid:
                    with self.connect() as db:
                        db.execute("DELETE FROM work WHERE line=?", (line,))
                        db.execute("DELETE FROM pending WHERE line=?", (line,))
                    raise
                elapsed = time.monotonic() - start
                with self.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    self._guard(db, line, rev)
                    rev += 1
                    self._write(db, line, rev, w, cmd.model_dump_json(), replies, elapsed)
                    db.execute("DELETE FROM work WHERE line=?", (line,))
                    if done:
                        db.execute("DELETE FROM pending WHERE line=?", (line,))
                    else:
                        db.execute("UPDATE pending SET rev=? WHERE line=?", (rev, line))
                if done:
                    return rev, w
                wall += elapsed
                if w.local and not w.player and wall >= 43200:
                    self.pause(line)
                    raise Unavailable("Twelve hours reached. Review before resuming.")

    def replay(self, line: str) -> int:
        from .play import step

        rev, w = self.load(line, 0)
        with self.connect() as db:
            parent, base = db.execute("SELECT parent,base FROM lines WHERE name=?", (line,)).fetchone()
            if parent and self.load(parent, base)[1] != w:
                raise Invalid("The parent checkpoint differs.")
            for row in db.execute("SELECT * FROM frames WHERE line=? AND rev>0 ORDER BY rev", (line,)):
                saved = decisions.parse(row["replies"])

                def again(q: Question, saved: dict[str, Receipt] = saved) -> Reply:
                    if q.key() not in saved:
                        raise Invalid("No recorded decision.")
                    return saved.pop(q.key()).answer(q)

                step(w, Command.model_validate_json(row["cmd"]), again)
                rev += 1
                if (
                    saved
                    or rev != row["rev"]
                    or w.at != row["at"]
                    or w.events != EVENTS.validate_json(zlib.decompress(row["events"]))
                    or w.model_dump_json().encode() != zlib.decompress(row["state"])
                    or row["hash"] != checksum(w, row["cmd"], row["events"], row["replies"])
                ):
                    raise Invalid(f"Replay diverged at {rev}")
                w.events = []
        return rev
