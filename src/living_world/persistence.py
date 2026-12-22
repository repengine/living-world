"""Immutable revisions, durable model work and optimistic publication."""

from __future__ import annotations

import fcntl
import hashlib
import json
import sqlite3
import sys
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .domain import Command, Invalid, Premise, Turn, World, content_digest, digest
from .game import play, present
from .generation import compile_pack
from .projections import record, scene
from .providers import Brain, Line, Unavailable

SCHEMA = """
CREATE TABLE IF NOT EXISTS branches(id TEXT PRIMARY KEY, title TEXT, parent TEXT, base INTEGER);
CREATE TABLE IF NOT EXISTS history(branch TEXT,rev INTEGER, actor TEXT,at INTEGER,world BLOB,turn BLOB,cmd TEXT,answers TEXT,checksum TEXT,op TEXT,PRIMARY KEY(branch,rev),UNIQUE(branch,op));
CREATE INDEX IF NOT EXISTS personal_history ON history(branch,actor,rev);
CREATE TABLE IF NOT EXISTS resolved(job TEXT PRIMARY KEY,world BLOB,turn BLOB,answers TEXT);
CREATE TABLE IF NOT EXISTS marks(branch TEXT,rev INTEGER,label TEXT,PRIMARY KEY(branch,rev,label));
CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY,input TEXT,world BLOB);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,branch TEXT,input TEXT,paused INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS replies(job TEXT,packet TEXT,result TEXT,PRIMARY KEY(job,packet));
"""


class Conflict(RuntimeError):
    pass


def unpack(blob: bytes) -> World:
    return World.model_validate_json(zlib.decompress(blob))


def pack(value: World | Turn) -> bytes:
    return zlib.compress(value.model_dump_json().encode(), level=2)


def key() -> str:
    return uuid4().hex


def arrival(w: World) -> Turn:
    t = Turn()
    t.emit(
        w,
        "Arrival",
        w.premise
        + "\n\n"
        + w.places[w.start].detail
        + "\n\n"
        + next(
            (f"“{a.greeting}” — {n}" for n, a in w.people.items() if a.place == w.start and a.greeting),
            "",
        ),
    )
    return t


class Database:
    _active: set[Path] = set()

    def __init__(self, root: Path, filename: str, schema: str, page_size: int | None = None) -> None:
        if page_size is not None and page_size < 1:
            raise ValueError("History pages must have at least one turn.")
        self.page_size = page_size
        root.mkdir(mode=0o700, exist_ok=True, parents=True)
        self.path = root / filename
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(schema)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def lock_path(self, branch: str) -> Path:
        return self.path.with_name(hashlib.sha256(branch.encode()).hexdigest() + ".lock")

    @contextmanager
    def writer(self, branch: str) -> Iterator[None]:
        # A process death releases the lock. Never hold a SQL transaction across a model call.
        path = self.lock_path(branch)
        with path.open("ab") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Conflict("This timeline is already processing a request.") from exc
            self._active.add(path)
            try:
                yield
            finally:
                self._active.discard(path)

    def running(self, branch: str) -> bool:
        path = self.lock_path(branch)
        if path in self._active:
            return True
        # A different process may be handling this job after reconnect.
        with path.open("ab") as probe:
            try:
                fcntl.flock(probe, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False


class Store(Database):
    def __init__(self, root: Path, *, page_size: int | None = None) -> None:
        super().__init__(root, "world.sqlite3", SCHEMA, page_size)

    @staticmethod
    def check_pause(db: sqlite3.Connection, job: str) -> None:
        state = db.execute("SELECT paused FROM jobs WHERE id=?", (job,)).fetchone()
        if not state or state[0]:
            raise Unavailable("Paused. Resume to finish.")

    def brain(self, job: str, models: dict[str, str]) -> Brain:
        def cache(packet: str, value: str | None) -> str | None:
            with self.connect() as db:
                if value is not None:
                    db.execute("INSERT OR IGNORE INTO replies VALUES(?,?,?)", (job, packet, value))
                status = db.execute("SELECT paused FROM jobs WHERE id=?", (job,)).fetchone()
                row = db.execute(
                    "SELECT result FROM replies WHERE job=? AND packet=?", (job, packet)
                ).fetchone()
            # Commit a response that arrived during a pause before unwinding the job.
            if status and status[0]:
                raise Unavailable("Paused. Resume to finish.")
            return str(row[0]) if row else None

        return Brain(models, cache)

    def begin(self, job: str, branch: str, raw: str) -> None:
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO jobs(id,branch,input) VALUES(?,?,?)", (job, branch, raw))
            row = db.execute("SELECT input,branch FROM jobs WHERE id=?", (job,)).fetchone()
            if tuple(row) != (raw, branch):
                raise Conflict("This request key already belongs to another operation.")

    def pending(self) -> list[dict[str, object]]:
        with self.connect() as db:
            return [
                dict(row, running=self.running(row["branch"] or row["id"].removeprefix("opening:")))
                for row in db.execute(
                    "SELECT id,branch,paused,(SELECT count(*) FROM replies WHERE job=id) completed FROM jobs"
                )
            ]

    def pause(self, job: str, paused: bool) -> None:
        with self.connect() as db:
            db.execute("UPDATE jobs SET paused=? WHERE id=?", (paused, job))

    def resume(self, job: str) -> dict[str, object]:
        with self.connect() as db:
            row = db.execute("SELECT branch,input FROM jobs WHERE id=?", (job,)).fetchone()
        if not row:
            raise Invalid("No unfinished job.")
        branch = row[0] or job.removeprefix("opening:")
        with self.writer(branch):
            if row[0]:
                c = Command.model_validate_json(row[1])
                with self.connect() as db:
                    if self.latest(db, branch)["rev"] != c.revision:
                        self.finish(job)
                        raise Conflict("An intervening turn superseded this job.")
                self.pause(job, False)
                return self._command(branch, c)
            self.pause(job, False)
            if job.startswith("opening:"):
                return self._approve(branch)
            return self._preview(Premise.model_validate_json(row[1]), job)

    def preview(self, p: Premise, job: str) -> dict[str, object]:
        with self.writer(job):
            return self._preview(p, job)

    def _preview(self, p: Premise, job: str) -> dict[str, object]:
        raw = p.model_dump_json()
        self.begin(job, "", raw)
        try:
            with self.connect() as db:
                old = db.execute("SELECT input,world FROM drafts WHERE id=?", (job,)).fetchone()
            if old:
                if old[0] != raw:
                    raise Conflict("Different draft at this key.")
                w = unpack(old[1])
            else:
                w = compile_pack(p, self.brain(job, p.models))
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                self.check_pause(db, job)
                db.execute("INSERT OR IGNORE INTO drafts VALUES(?,?,?)", (job, raw, pack(w)))
        finally:
            if not isinstance(sys.exception(), Unavailable):
                self.finish(job)
        return dict(
            draft=job,
            title=w.title,
            premise=w.premise,
            place=w.start,
            detail=w.places[w.start].detail,
            player=w.player,
            background=w.pc.occupation,
            public=w.mystery.rumour,
            culture=w.culture.model_dump(),
        )

    def finish(self, job: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM jobs WHERE id=?", (job,))
            db.execute("DELETE FROM resolved WHERE job=?", (job,))
            db.execute("DELETE FROM replies WHERE job=?", (job,))

    def approve(self, draft: str) -> dict[str, object]:
        with self.writer(draft):
            return self._approve(draft)

    def _approve(self, draft: str) -> dict[str, object]:
        with self.connect() as db:
            row = db.execute("SELECT world FROM drafts WHERE id=?", (draft,)).fetchone()
            if not row:
                raise Invalid("Unknown draft.")
            if db.execute("SELECT 1 FROM branches WHERE id=?", (draft,)).fetchone():
                return self.view(draft)
            w = unpack(row[0])
            t = arrival(w)
            job = "opening:" + draft
            self.begin(job, "", draft)
            brain = self.brain(job, w.models)
            present(w, t, brain, "Scene")
            db.execute("BEGIN IMMEDIATE")
            self.check_pause(db, job)
            if db.execute("SELECT 1 FROM branches WHERE id=?", (draft,)).fetchone():
                return self.view(draft)
            db.execute("INSERT INTO branches VALUES(?,?,NULL,NULL)", (draft, w.title))
            self.append(db, draft, 0, w, t, None, brain.used)
            db.execute("DELETE FROM jobs WHERE id=?", (job,))
            db.execute("DELETE FROM resolved WHERE job=?", (job,))
            db.execute("DELETE FROM replies WHERE job=?", (job,))
        return self.view(draft)

    def append(
        self,
        db: sqlite3.Connection,
        branch: str,
        rev: int,
        w: World,
        t: Turn,
        c: Command | None,
        answers: dict[str, str],
    ) -> None:
        # Check referential integrity on the serialized boundary as well as generation.
        World.model_validate_json(w.model_dump_json())
        db.execute(
            "INSERT INTO history VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                branch,
                rev,
                w.player,
                w.at,
                pack(w),
                pack(t),
                c.model_dump_json() if c else "",
                json.dumps(answers),
                digest(w),
                c.key if c else "",
            ),
        )

    def latest(self, db: sqlite3.Connection, branch: str, rev: int | None = None) -> sqlite3.Row:
        row = db.execute(
            "SELECT * FROM history WHERE branch=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
            (branch, rev, rev),
        ).fetchone()
        if row is None:
            raise Invalid("Unknown timeline or revision.")
        assert isinstance(row, sqlite3.Row)
        return row

    def list(self) -> list[dict[str, object]]:
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT id,title,parent,base,actor,at,rev FROM branches b JOIN history h ON h.branch=b.id WHERE h.rev=(SELECT max(rev) FROM history WHERE branch=b.id) ORDER BY h.rowid DESC"
                )
            ]

    def view(self, branch: str, before: int | None = None) -> dict[str, object]:
        with self.connect() as db:
            db.execute("BEGIN")
            row = self.latest(db, branch)
            w = unpack(row["world"])
            history: list[dict[str, object]] = []
            ceiling = row["rev"] if before is None else max(-1, min(before - 1, row["rev"]))
            earlier = False
            for h in db.execute(
                "SELECT rev,at,turn,cmd FROM history WHERE branch=? AND actor=? AND rev<=? ORDER BY rev DESC LIMIT ?",
                (branch, w.player, ceiling, self.page_size + 1 if self.page_size else -1),
            ):
                if len(history) == self.page_size:
                    earlier = True
                    break
                line = Turn.model_validate_json(zlib.decompress(h["turn"]))
                history.append(
                    record(
                        line,
                        w.player,
                        h["rev"],
                        h["at"],
                        Command.model_validate_json(h["cmd"]).text if h["cmd"] else "",
                    )
                )
            marks = [
                dict(m)
                for m in db.execute(
                    "SELECT m.rev, CASE WHEN h.actor=? THEN m.label ELSE 'Earlier life · Turn ' || m.rev END AS label "
                    "FROM marks m JOIN history h ON h.branch=m.branch AND h.rev=m.rev "
                    "WHERE m.branch=? GROUP BY m.rev,2 ORDER BY m.rev",
                    (w.player, branch),
                )
            ]
        history.reverse()
        return dict(
            branch=branch,
            revision=row["rev"],
            world=scene(w),
            history=history,
            earlier=earlier,
            marks=marks,
        )

    def command(self, branch: str, c: Command) -> dict[str, object]:
        with self.writer(branch):
            return self._command(branch, c)

    def _command(self, branch: str, c: Command) -> dict[str, object]:
        job = branch + ":" + c.key
        raw = c.model_dump_json()
        with self.connect() as db:
            old = db.execute(
                "SELECT cmd FROM history WHERE branch=? AND op=?", (branch, c.key)
            ).fetchone()
            if old:
                if old[0] != raw:
                    raise Conflict("Request key reused.")
                return self.view(branch)
            last = self.latest(db, branch)
            if last["rev"] != c.revision:
                raise Conflict("Timeline changed. Reload before deciding.")
            w = unpack(last["world"])
        self.begin(job, branch, raw)
        try:
            b = self.brain(job, w.models if c.models is None else c.models)
            with self.connect() as db:
                resolved = db.execute("SELECT * FROM resolved WHERE job=?", (job,)).fetchone()
            if resolved:
                w = unpack(resolved["world"])
                t = Turn.model_validate_json(zlib.decompress(resolved["turn"]))
                b.used.update(json.loads(resolved["answers"]))
            else:
                t = play(w, c, b)
                # Freeze the rolled result before narration, even if the client dies.
                with self.connect() as db:
                    db.execute(
                        "INSERT OR IGNORE INTO resolved VALUES(?,?,?,?)",
                        (job, pack(w), pack(t), json.dumps(b.used)),
                    )
            present(w, t, b, c.pace)
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                self.check_pause(db, job)
                if self.latest(db, branch)["rev"] != c.revision:
                    raise Conflict("Another turn finished first.")
                self.append(db, branch, c.revision + 1, w, t, c, b.used)
                if w.at - last["at"] >= 86400 or not w.pc.alive:
                    db.execute(
                        "INSERT OR IGNORE INTO marks VALUES(?,?,?)",
                        (branch, c.revision, "Before " + c.text[:48]),
                    )
                db.execute("DELETE FROM jobs WHERE id=?", (job,))
                db.execute("DELETE FROM resolved WHERE job=?", (job,))
                db.execute("DELETE FROM replies WHERE job=?", (job,))
        except (ValueError, Conflict):
            self.finish(job)
            raise
        return self.view(branch)

    def mark(self, branch: str, rev: int, label: str) -> dict[str, object]:
        with self.connect() as db:
            self.latest(db, branch, rev)
            db.execute("INSERT OR IGNORE INTO marks VALUES(?,?,?)", (branch, rev, label))
        return self.view(branch)

    def fork(self, branch: str, rev: int) -> dict[str, object]:
        target = key()
        with self.connect() as db:
            self.latest(db, branch, rev)
            db.execute(
                "INSERT INTO branches SELECT ?,title,?,? FROM branches WHERE id=?",
                (target, branch, rev, branch),
            )
            db.execute(
                "INSERT INTO history SELECT ?,rev,actor,at,world,turn,cmd,answers,checksum,op FROM history WHERE branch=? AND rev<=?",
                (target, branch, rev),
            )
            db.execute(
                "INSERT INTO marks SELECT ?,rev,label FROM marks WHERE branch=? AND rev<=?",
                (target, branch, rev),
            )
        return self.view(target)

    def guide(self, branch: str, question: str) -> str:
        with self.connect() as db:
            w = unpack(self.latest(db, branch)["world"])
        return (
            Brain(w.models)
            .ask(
                "Guide",
                "Offer private possibilities. No changes to history.",
                w.premise + "\n" + question,
                Line(
                    text="Try a conversation about work, or follow a route you have yet to take. Direction can establish an escape, capture, injury or arrival."
                ),
            )
            .text
        )

    def replay(self, branch: str) -> int:
        with self.connect() as db:
            w = unpack(self.latest(db, branch, 0)["world"])
            last = -1
            for row in db.execute("SELECT * FROM history WHERE branch=? ORDER BY rev", (branch,)):
                if row["rev"] != last + 1:
                    raise Invalid("Missing revision.")
                if bool(row["cmd"]) != (row["rev"] > 0):
                    raise Invalid("Missing or misplaced command.")
                c = Command.model_validate_json(row["cmd"]) if row["cmd"] else None
                if c and (c.key != row["op"] or c.revision != last):
                    raise Invalid("Command divergence.")
                answers: dict[str, str] = json.loads(row["answers"])

                def read(k: str, v: str | None, entries: dict[str, str] = answers) -> str:
                    if k not in entries:
                        raise Invalid("Missing recorded decision.")
                    return entries[k]

                b = Brain(c.models if c and c.models is not None else w.models, read)
                if c is None:
                    # The compiled setting is the replay origin, before anyone has spoken.
                    w.pc.experiences.clear()
                    w.pc.recent_details.clear()
                    turn = arrival(w)
                else:
                    turn = play(w, c, b)
                present(w, turn, b, c.pace if c else "Scene")
                if (
                    turn != Turn.model_validate_json(zlib.decompress(row["turn"]))
                    or w.player != row["actor"]
                    or w.at != row["at"]
                    or b.used != answers
                ):
                    raise Invalid("Event divergence.")
                # Authenticate the original payload before applying new optional field defaults.
                raw = zlib.decompress(row["world"])
                if content_digest(json.loads(raw)) != row["checksum"] or w != World.model_validate_json(
                    raw
                ):
                    raise Invalid("State divergence.")
                last = row["rev"]
            return last
