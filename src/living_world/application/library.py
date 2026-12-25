"""The public campaign index. A private experiment is never implicitly listed."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ..domain import Conflict, Invalid
from ..infrastructure.database import Database
from ..infrastructure.paths import default_home

CATALOG = """
CREATE TABLE IF NOT EXISTS books(
    story INTEGER PRIMARY KEY, line TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL, setting TEXT NOT NULL,
    FOREIGN KEY(line) REFERENCES lines(name));
CREATE TABLE IF NOT EXISTS marks(
    line TEXT, rev INTEGER, label TEXT, PRIMARY KEY(line,rev,label),
    FOREIGN KEY(line,rev) REFERENCES frames(line,rev));
CREATE TABLE IF NOT EXISTS requests(
    line TEXT, token TEXT, base INTEGER, input TEXT, published INTEGER,
    PRIMARY KEY(line,token));
CREATE UNIQUE INDEX IF NOT EXISTS active_request ON requests(line) WHERE published IS NULL;
"""

JOURNAL = Path("campaigns") / "worlds.sqlite3"


def home() -> Path:
    root = os.environ.get("LIVING_WORLD_HOME")
    return Path(root) if root else default_home()


@dataclass(frozen=True)
class Book:
    story: int
    line: str
    label: str
    setting: str
    revision: int
    at: int
    pending: bool


class Library(Database):
    @staticmethod
    def catalog(db: sqlite3.Connection, line: str, label: str, setting: str) -> None:
        if not label.strip() or len(label) > 60 or len(label.splitlines()) != 1:
            raise Invalid("Use a short story title.")
        db.execute("INSERT INTO books(line,label,setting) VALUES(?,?,?)", (line, label, setting))

    def shelf(self) -> list[Book]:
        with self.connect() as db:
            return [
                Book(row[0], row[1], row[2], row[3], row[4], row[5], bool(row[6]))
                for row in db.execute(
                    """SELECT b.story,b.line,b.label,b.setting,f.rev,f.at,p.line IS NOT NULL
                    FROM books b JOIN frames f ON f.line=b.line AND
                    f.rev=(SELECT MAX(rev) FROM frames WHERE line=b.line)
                    LEFT JOIN pending p ON p.line=b.line ORDER BY b.story DESC"""
                )
            ]

    def mark(self, line: str, rev: int, label: str) -> None:
        if not label.strip() or len(label) > 60 or len(label.splitlines()) != 1:
            raise Invalid("Use a short bookmark label.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if rev != db.execute("SELECT MAX(rev) FROM frames WHERE line=?", (line,)).fetchone()[0]:
                raise Conflict("Stale revision")
            db.execute("INSERT OR IGNORE INTO marks VALUES(?,?,?)", (line, rev, label))

    def bookmarks(self, line: str) -> list[tuple[int, str]]:
        with self.connect() as db:
            return [
                (r[0], r[1])
                for r in db.execute(
                    "SELECT rev,label FROM marks WHERE line=? ORDER BY rev DESC,label", (line,)
                )
            ]
