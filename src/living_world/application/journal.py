"""Compressed monthly history and replayable interruptions, in a separate SQLite database."""

from __future__ import annotations

import json
import sqlite3
import time
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from ..domain import content_digest, digest
from ..domain.inference import Unavailable
from ..domain.state import DAY, Command, Conflict, Event, Invalid, World
from ..infrastructure.database import SCHEMA
from ..simulation import decisions
from ..simulation.decisions import Ask, Question, Reply
from . import answers
from .answers import Receipt
from .library import CATALOG, JOURNAL, Library

EXTRA = """
CREATE TABLE IF NOT EXISTS expenses(line TEXT,rev INTEGER,calls INTEGER,tokens_in INTEGER,
 tokens_out INTEGER,ms INTEGER,wall REAL,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS effort(line TEXT,rev INTEGER,started REAL,elapsed REAL,status TEXT);
CREATE INDEX IF NOT EXISTS runtimes ON effort(line,rev);
CREATE TABLE IF NOT EXISTS bounds(line TEXT,rev INTEGER,last INTEGER,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS witnesses(line TEXT, rev INTEGER, viewer TEXT, first INTEGER, PRIMARY KEY(line,viewer,rev));
CREATE TABLE IF NOT EXISTS submissions(line TEXT, rev INTEGER, key TEXT, role TEXT, actor TEXT,
 status TEXT, tokens_in INTEGER, tokens_out INTEGER, seconds REAL, response TEXT);
CREATE INDEX IF NOT EXISTS dispatches ON submissions(line,rev);
CREATE INDEX IF NOT EXISTS chronological ON bounds(line,last);
"""
EVENTS = TypeAdapter(list[Event])
LOCAL_LIMIT = 12 * 3600
BENCHMARKS = (1, 30, 365, 5 * 365)


def checksum(w: World, cmd: str, events: bytes, replies: str) -> str:
    return content_digest([digest(w), cmd, events.hex(), replies])


@dataclass
class Preview:
    base: int
    state: World
    advance: Command | None = None
    used: dict[str, Receipt] | None = None


def _recorded(saved: dict[str, Receipt], used: dict[str, Receipt]) -> Ask:
    def take(q: Question) -> Reply:
        key = q.key()
        if key not in saved:
            raise Invalid("No recorded decision.")
        used[key] = saved[key]
        return saved[key].answer(q)

    return take


class Ledger(Library):
    def __init__(
        self,
        root: Path,
        provider: Callable[[Question], Receipt] = answers.request,
        *,
        cached: Callable[[Question], Receipt | None] | None = None,
    ) -> None:
        super().__init__(root / JOURNAL.parent, JOURNAL.name, SCHEMA + EXTRA + CATALOG)
        self.provider = provider
        self.cached = cached

    def lines(self) -> list[str]:
        with self.connect() as db:
            return [r[0] for r in db.execute("SELECT name FROM lines ORDER BY name")]

    def start(
        self, line: str, w: World, parent: str = "", base: int = 0, *, title: str | None = None
    ) -> None:
        with self.connect() as db:
            self._create(db, line, w, parent, base)
            if title is not None:
                self.catalog(db, line, title, w.setting)

    def _create(self, db: sqlite3.Connection, line: str, w: World, parent: str, base: int) -> None:
        if not line.strip() or len(line) > 80 or len(line.splitlines()) != 1:
            raise Invalid("Use a short branch name.")
        w.check()
        try:
            db.execute("INSERT INTO lines VALUES(?,?,?)", (line, parent, base))
        except sqlite3.IntegrityError as exc:
            raise Invalid("This story name is taken.") from exc
        self._write(db, line, 0, w, "", {}, 0)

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
        cost = answers.usage(list(replies.values()))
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
        try:
            w = World.model_validate_json(zlib.decompress(row["state"]))
        except (ValidationError, zlib.error) as exc:
            raise Invalid(
                "Unreadable checkpoint. Older histories require their original engine."
            ) from exc
        if w.version != World.model_fields["version"].default:
            raise Invalid("Unsupported community revision. Open this history with its original engine.")
        w.check()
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

    def fork(
        self,
        parent: str,
        new: str,
        rev: int | None = None,
        *,
        at: int | None = None,
        title: str | None = None,
    ) -> None:
        view = self._view(parent, rev, at)
        with self.connect() as db:
            self._fork(db, parent, new, view, title)

    def _view(self, parent: str, rev: int | None, at: int | None) -> Preview:
        if at is None:
            return Preview(*self.load(parent, rev))
        view = self.preview(parent, at)
        if rev is not None and rev != view.base:
            raise Invalid("The selected date and revision disagree.")
        return view

    def _fork(
        self, db: sqlite3.Connection, parent: str, new: str, view: Preview, title: str | None
    ) -> int:
        origin = self.load(parent, view.base)[1] if view.advance else view.state
        self._create(db, new, origin, parent, view.base)
        if title is not None:
            if not db.execute("SELECT 1 FROM books WHERE line=?", (parent,)).fetchone():
                raise Invalid("Cannot list a private history.")
            self.catalog(db, new, title, origin.setting)
        if not view.advance:
            return 1
        answers = view.used or {}
        self._write(db, new, 1, view.state, view.advance.model_dump_json(), answers, 0)
        for key, r in answers.items():
            self._reuse(db, new, 0, key, r)
        return 2

    def preview(self, parent: str, at: int) -> Preview:
        """Replay just the requested prefix, with no provider and no write to either branch."""
        from ..simulation.play import step

        if not 0 <= at <= self.load(parent)[1].at:
            raise Invalid("Choose a date within the saved history.")
        base, w = self.load(parent, self.checkpoint_at(parent, at))
        if w.player:
            raise Invalid("Choose a history without a player.")
        if at == w.at:
            return Preview(base, w)
        self.load(parent, base + 1)  # Verify the source frame before trusting its receipts.
        with self.connect() as db:
            row = db.execute(
                "SELECT cmd,events,replies FROM frames WHERE line=? AND rev=?", (parent, base + 1)
            ).fetchone()
        cmd = Command.model_validate_json(row["cmd"])
        if cmd.kind != "advance" or cmd.until < at:
            raise Invalid("No autonomous interval covers this date.")
        cmd = cmd.model_copy(update={"until": at})
        used: dict[str, Receipt] = {}
        step(w, cmd, _recorded(answers.parse(row["replies"]), used))
        expected = [e for e in EVENTS.validate_json(zlib.decompress(row["events"])) if e.at <= at]
        if w.at != at or w.events != expected:
            raise Invalid("The saved history does not match this date.")
        w.check()
        return Preview(base, w, cmd, used)

    def enter(
        self,
        parent: str,
        new: str,
        actor: str = "",
        visitor: str = "",
        rev: int | None = None,
        *,
        at: int | None = None,
        title: str | None = None,
    ) -> tuple[int, World]:
        """Create and enter one child atomically, including its verified historical prefix."""
        from ..simulation.play import step, validate_entry

        view = self._view(parent, rev, at)
        w = view.state
        validate_entry(w, actor, visitor)
        with self.connect() as db:
            index = self._fork(db, parent, new, view, title)
            cmd = Command(kind="enter", target=actor, text=visitor)
            step(w, cmd, decisions.disabled)
            w.check()
            self._write(db, new, index, w, cmd.model_dump_json(), {}, 0)
        return index, w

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
            spent, interrupted = db.execute(
                """SELECT SUM(elapsed), SUM(status='abandoned') FROM effort WHERE line=?""",
                (line,),
            ).fetchone()
            r = db.execute(
                "SELECT SUM(calls),SUM(tokens_in),SUM(tokens_out),SUM(ms),SUM(wall) FROM expenses WHERE line=?",
                (line,),
            ).fetchone()
            log = db.execute(
                """
                SELECT SUM(status!='reused'),SUM(status='reused'),SUM(status='failed'),
                SUM(status='interrupted'),SUM(status='pending'),
                SUM(status!='reused' AND tokens_in IS NULL),SUM(tokens_in),SUM(tokens_out),SUM(seconds)
                FROM submissions WHERE line=?""",
                (line,),
            ).fetchone()
        return dict(
            submissions=log[0] or 0,
            reused=log[1] or 0,
            failed=log[2] or 0,
            interrupted=log[3] or 0,
            in_flight=log[4] or 0,
            unpriced=log[5] or 0,
            submitted_input_tokens=log[6] or 0,
            submitted_output_tokens=log[7] or 0,
            submitted_ms=round((log[8] or 0) * 1000),
            calls=r[0] or 0,
            input_tokens=r[1] or 0,
            output_tokens=r[2] or 0,
            milliseconds=r[3] or 0,
            accepted_ms=round((r[4] or 0) * 1000),
            abandoned_frames=interrupted or 0,
            wall_ms=round((spent or 0) * 1000),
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

    @staticmethod
    def _reuse(db: sqlite3.Connection, line: str, rev: int, key: str, r: Receipt) -> None:
        db.execute(
            "INSERT INTO submissions VALUES(?,?,?,?,?,'reused',NULL,NULL,NULL,NULL)",
            (line, rev, key, r.role, r.actor),
        )

    def _ask(self, line: str, rev: int, replies: dict[str, Receipt], deadline: float | None) -> Ask:
        def invoke(q: Question) -> Reply:
            key = q.key()
            with self.connect() as db:
                self._guard(db, line, rev)
                row = db.execute(
                    "SELECT response FROM work WHERE line=? AND rev=? AND key=?", (line, rev, key)
                ).fetchone()
                receipt = (
                    Receipt.model_validate_json(row[0])
                    if row
                    else self.cached(q)
                    if self.cached
                    else None
                )
                if receipt:
                    result = receipt.answer(q)
                    self._reuse(db, line, rev, key, receipt)
                    if not row:
                        db.execute(
                            "INSERT INTO work VALUES(?,?,?,?)",
                            (line, rev, key, receipt.model_dump_json()),
                        )
                    replies[key] = receipt
                    return result
                if deadline is not None and time.monotonic() >= deadline:
                    raise Unavailable("Twelve hours reached. No further local submissions.")
                attempt = db.execute(
                    "INSERT INTO submissions VALUES(?,?,?,?,?,'pending',NULL,NULL,NULL,NULL)",
                    (line, rev, key, q.role, q.actor),
                ).lastrowid
            # Commit dispatch before inference. A crash leaves an unpriced, resumable attempt.
            try:
                receipt = self.provider(q)
                result = receipt.answer(q)
            except (ValueError, Unavailable) as exc:
                self._finish(attempt, line, rev, key, receipt, False)
                if isinstance(exc, Unavailable):
                    raise
                raise Unavailable("Invalid personal reply. Resume locally.") from exc
            self._finish(attempt, line, rev, key, receipt, True)
            replies[key] = receipt
            return result

        return invoke

    def _finish(
        self, attempt: int | None, line: str, rev: int, key: str, r: Receipt | None, valid: bool
    ) -> None:
        sample = r.sample if r else None
        encoded = r.model_dump_json() if r else None
        with self.connect() as db:
            db.execute(
                """UPDATE submissions SET status=?,tokens_in=?,tokens_out=?,seconds=?,response=? WHERE rowid=?""",
                (
                    "answered" if valid else "failed",
                    sample.input_tokens if sample else None,
                    sample.output_tokens if sample else None,
                    sample.seconds if sample else None,
                    encoded,
                    attempt,
                ),
            )
            if valid:
                db.execute("INSERT INTO work VALUES(?,?,?,?)", (line, rev, key, encoded))

    def _spent(self, line: str) -> float:
        """Called with the writer lock. A crashed frame can only be bounded from above."""
        with self.connect() as db:
            now = time.time()
            db.execute(
                """UPDATE effort SET status='abandoned',
                   elapsed=CASE WHEN started<=? THEN ?-started ELSE ? END
                   WHERE line=? AND elapsed IS NULL""",
                (now, now, LOCAL_LIMIT, line),
            )
            return float(
                db.execute("SELECT SUM(elapsed) FROM effort WHERE line=?", (line,)).fetchone()[0] or 0
            )

    @staticmethod
    def _forecast(db: sqlite3.Connection, line: str, w: World, until: int, wall: float) -> None:
        if until <= BENCHMARKS[-1] * DAY:
            return
        checkpoints = {
            row[0]
            for row in db.execute(
                "SELECT at FROM frames WHERE line=? AND at<=?", (line, BENCHMARKS[-1] * DAY)
            )
        }
        if not all(day * DAY in checkpoints for day in BENCHMARKS):
            raise Unavailable("Benchmark days 1, 30, 365 and 1825 before a longer local history.")
        projected = wall * until / w.at * max(1, len(w.living()) / 60)
        if projected >= LOCAL_LIMIT or not all(w.population().values()):
            raise Unavailable("Review the measured forecast and population before a longer history.")

    def run(
        self, line: str, cmd: Command | None, *, expected: int | None = None, token: str = ""
    ) -> tuple[int, World]:
        """The response to a repeated submission is its original accepted checkpoint.

        An unfinished operation can only be resumed explicitly. No receipt is
        reused with a different intent, starting revision or timeline.
        """
        from ..simulation.play import prepare, step

        with self.writer(line):
            rev, w = self.load(line)
            if token:
                if len(token) > 100 or not token.strip() or cmd is None or expected is None:
                    raise Invalid("Use a request key with the original turn and revision.")
                original = cmd.model_dump_json()
                with self.connect() as db:
                    request = db.execute(
                        "SELECT base,input,published FROM requests WHERE line=? AND token=?",
                        (line, token),
                    ).fetchone()
                if request:
                    if request[:2] != (expected, original):
                        raise Conflict("This request key belongs to another turn.")
                    if request[2] is None:
                        raise Conflict("Resume pending work first.")
                    return self.load(line, request[2])
            if expected is not None and rev != expected:
                raise Conflict("Stale revision")
            wall = self._spent(line)
            limited = w.local and not w.player
            if limited and wall >= LOCAL_LIMIT:
                raise Unavailable("Twelve hours reached. Review this history offline.")
            with self.connect() as db:
                old = db.execute("SELECT * FROM pending WHERE line=?", (line,)).fetchone()
                if cmd is None:
                    if old is None:
                        raise Invalid("No pending work.")
                    db.execute(
                        "UPDATE submissions SET status='interrupted' WHERE line=? AND status='pending'",
                        (line,),
                    )
                    cmd = Command.model_validate_json(old["cmd"])
                    db.execute("UPDATE pending SET paused=0 WHERE line=?", (line,))
                else:
                    if cmd.kind == "enter":
                        raise Invalid("Enter on a new branch.")
                    if old:
                        raise Conflict("Resume pending work first.")
                    if token:
                        db.execute(
                            "INSERT INTO requests VALUES(?,?,?,?,NULL)", (line, token, rev, original)
                        )
                    cmd = prepare(w, cmd)
                    db.execute(
                        "INSERT INTO pending VALUES(?,?,?,0)", (line, rev, cmd.model_dump_json())
                    )
                if limited:
                    self._forecast(db, line, w, cmd.until, wall)
            while True:
                replies: dict[str, Receipt] = {}
                start = time.monotonic()
                deadline = start + LOCAL_LIMIT - wall if limited else None
                with self.connect() as db:
                    frame = db.execute(
                        "INSERT INTO effort VALUES(?,?,?,NULL,'active')", (line, rev, time.time())
                    ).lastrowid
                try:
                    done = step(w, cmd, self._ask(line, rev, replies, deadline))
                    w.check()
                    with self.connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        self._guard(db, line, rev)
                        self._write(db, line, rev + 1, w, cmd.model_dump_json(), replies, 0)
                        db.execute("DELETE FROM work WHERE line=?", (line,))
                        if done:
                            db.execute(
                                "UPDATE requests SET published=? WHERE line=? AND published IS NULL",
                                (rev + 1, line),
                            )
                            db.execute("DELETE FROM pending WHERE line=?", (line,))
                        else:
                            db.execute("UPDATE pending SET rev=? WHERE line=?", (rev + 1, line))
                        elapsed = time.monotonic() - start
                        db.execute(
                            "UPDATE expenses SET wall=? WHERE line=? AND rev=?",
                            (elapsed, line, rev + 1),
                        )
                        db.execute(
                            "UPDATE effort SET elapsed=?,status='accepted' WHERE rowid=?",
                            (elapsed, frame),
                        )
                except BaseException as exc:
                    with self.connect() as db:
                        db.execute(
                            "UPDATE effort SET elapsed=?,status='failed' WHERE rowid=?",
                            (time.monotonic() - start, frame),
                        )
                        if isinstance(exc, Invalid):
                            db.execute(
                                "DELETE FROM requests WHERE line=? AND published IS NULL", (line,)
                            )
                            db.execute("DELETE FROM work WHERE line=?", (line,))
                            db.execute("DELETE FROM pending WHERE line=?", (line,))
                    raise
                rev += 1
                wall += elapsed
                if limited and (wall > LOCAL_LIMIT or (wall == LOCAL_LIMIT and not done)):
                    self.pause(line)
                    raise Unavailable("Twelve hours reached. The accepted checkpoint is retained.")
                if done:
                    return rev, w

    def replay(
        self,
        line: str,
        *,
        through: int | None = None,
        observe_day: Callable[[World, int], None] | None = None,
        observe_events: Callable[[list[Event]], None] | None = None,
    ) -> int:
        """A study observer may inspect every day on an autonomous replay.

        The same reconstructed states, events and receipts must still match at each frame.
        """
        from ..simulation.play import step

        rev, w = self.load(line, 0)
        if observe_day and w.at == 0:
            observe_day(w, 0)
        with self.connect() as db:
            parent, base = db.execute("SELECT parent,base FROM lines WHERE name=?", (line,)).fetchone()
            if parent and self.load(parent, base)[1] != w:
                raise Invalid("The parent checkpoint differs.")
            for row in db.execute("SELECT * FROM frames WHERE line=? AND rev>0 ORDER BY rev", (line,)):
                if through is not None and rev >= through:
                    break
                saved = answers.parse(row["replies"])

                used: dict[str, Receipt] = {}
                cmd = Command.model_validate_json(row["cmd"])
                take = _recorded(saved, used)
                if observe_day:
                    if (
                        cmd.kind != "advance"
                        or w.player
                        or row["at"] != min(cmd.until, w.at + 30 * DAY)
                        or row["at"] <= w.at
                    ):
                        raise Invalid("Daily observers require an autonomous history.")
                    events: list[Event] = []
                    while w.at < row["at"]:
                        end = min(row["at"], (w.day + 1) * DAY)
                        step(w, cmd.model_copy(update={"until": end}), take)
                        if observe_events:
                            observe_events(w.events)
                        if w.at % DAY == 0:
                            observe_day(w, rev + int(w.at == row["at"]))
                        events.extend(w.events)
                    w.events = events
                else:
                    step(w, cmd, take)
                    if observe_events:
                        observe_events(w.events)
                rev += 1
                if (
                    used != saved
                    or rev != row["rev"]
                    or w.at != row["at"]
                    or w.events != EVENTS.validate_json(zlib.decompress(row["events"]))
                    or w.model_dump_json().encode() != zlib.decompress(row["state"])
                    or row["hash"] != checksum(w, row["cmd"], row["events"], row["replies"])
                ):
                    raise Invalid(f"Replay diverged at {rev}")
                w.events = []
        return rev
