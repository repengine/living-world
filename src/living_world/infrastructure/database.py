"""Single-writer transactions shared by the campaign library and private histories."""

import fcntl
import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..domain import Conflict

SCHEMA = """
CREATE TABLE IF NOT EXISTS lines(name TEXT PRIMARY KEY,parent TEXT,base INTEGER);
CREATE TABLE IF NOT EXISTS frames(line TEXT,rev INTEGER,at INTEGER,state BLOB,cmd TEXT,
 events TEXT,replies TEXT,hash TEXT,PRIMARY KEY(line,rev));
CREATE TABLE IF NOT EXISTS pending(line TEXT PRIMARY KEY,rev INTEGER,cmd TEXT,paused INTEGER);
CREATE TABLE IF NOT EXISTS work(line TEXT,rev INTEGER,key TEXT,response TEXT,PRIMARY KEY(line,rev,key));
"""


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
