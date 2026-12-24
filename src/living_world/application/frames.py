"""One checkpoint codec. A verified frame establishes integrity, replay establishes reproduction."""

from __future__ import annotations

import json
import sqlite3
import zlib
from collections.abc import Iterator
from dataclasses import dataclass

from pydantic import TypeAdapter, ValidationError

from ..domain import content_digest, digest
from ..domain.state import Command, Event, Invalid, World
from . import answers
from .answers import Receipt

_EVENTS = TypeAdapter(list[Event])


def checksum(w: World, cmd: str, events: bytes, replies: str) -> str:
    return content_digest([digest(w), cmd, events.hex(), replies])


def encode(w: World, cmd: str, replies: dict[str, Receipt]) -> tuple[bytes, bytes, str, str]:
    events = zlib.compress(_EVENTS.dump_json(w.events, exclude_defaults=True), 1)
    samples = json.dumps({k: r.model_dump() for k, r in replies.items()}, sort_keys=True)
    state = zlib.compress(w.model_dump_json().encode(), 1)
    return state, events, samples, checksum(w, cmd, events, samples)


@dataclass(frozen=True)
class Checkpoint:
    """One verified row. Decode the bound command, events or replies only on demand."""

    revision: int
    state: World
    digest: str
    _state: bytes
    _command: str
    _events: bytes
    _replies: str

    def command(self) -> Command:
        if not self.revision:
            raise Invalid("The initial checkpoint has no command.")
        try:
            return Command.model_validate_json(self._command)
        except ValidationError as exc:
            raise Invalid("Unreadable command.") from exc

    def events(self) -> list[Event]:
        try:
            events = _EVENTS.validate_json(zlib.decompress(self._events))
        except (ValidationError, zlib.error) as exc:
            raise Invalid("Unreadable event history.") from exc
        first = self.state.serial - len(events) + 1
        if first < 1 or any(e.number != i or e.at > self.state.at for i, e in enumerate(events, first)):
            raise Invalid("Event history does not match the checkpoint.")
        return events

    def replies(self) -> dict[str, Receipt]:
        try:
            return answers.parse(self._replies)
        except (ValueError, AttributeError) as exc:
            raise Invalid("Unreadable decision records.") from exc

    def reproduced(self, w: World) -> bool:
        return self._state == w.model_dump_json().encode() and self.events() == w.events


def verify(row: sqlite3.Row) -> Checkpoint:
    if any(
        not isinstance(row[key], kind)
        for key, kind in (
            ("rev", int),
            ("at", int),
            ("state", bytes),
            ("cmd", str),
            ("events", bytes),
            ("replies", str),
            ("hash", str),
        )
    ):
        raise Invalid("Unreadable checkpoint fields.")
    try:
        raw = zlib.decompress(row["state"])
        w = World.model_validate_json(raw)
    except (ValidationError, zlib.error) as exc:
        raise Invalid("Unreadable checkpoint. Older histories require their original engine.") from exc
    if w.version != World.model_fields["version"].default:
        raise Invalid("Unsupported community revision. Open this history with its original engine.")
    w.check()
    cmd, events, samples = row["cmd"], row["events"], row["replies"]
    if row["hash"] != checksum(w, cmd, events, samples) or w.at != row["at"]:
        raise Invalid("Checkpoint verification failed.")
    return Checkpoint(row["rev"], w, row["hash"], raw, cmd, events, samples)


def read(db: sqlite3.Connection, line: str, revision: int | None = None) -> Checkpoint:
    row = db.execute(
        "SELECT * FROM frames WHERE line=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
        (line, revision, revision),
    ).fetchone()
    if not row:
        raise Invalid("This revision does not exist.")
    return verify(row)


def ancestry(db: sqlite3.Connection, line: str) -> Iterator[tuple[str, int | None]]:
    """Walk backwards, bounding each ancestor at the exact fork revision."""
    seen: set[str] = set()
    cap: int | None = None
    while line:
        row = db.execute("SELECT parent,base FROM lines WHERE name=?", (line,)).fetchone()
        if not row or line in seen:
            raise Invalid("Unknown timeline or loop in branch ancestry.")
        seen.add(line)
        yield line, cap
        line, cap = row


def series(
    db: sqlite3.Connection, line: str, after: int = -1, through: int | None = None
) -> Iterator[Checkpoint]:
    """This branch only. No implicit ancestry or unverified prefix is returned."""
    last = after
    for row in db.execute(
        "SELECT * FROM frames WHERE line=? AND rev>? AND (? IS NULL OR rev<=?) ORDER BY rev",
        (line, after, through, through),
    ):
        if row["rev"] != last + 1:
            raise Invalid("Missing journal revision.")
        last += 1
        yield verify(row)
    if last < 0 or through is not None and last < through:
        raise Invalid("This revision does not exist.")
