"""The D database cannot open an A, B or C line. Snapshots are sparse between commands."""

from pathlib import Path
from typing import Never

from ...domain import Invalid
from ..archive import SCHEMA, Journal
from ..engine import Ask
from ..model import Command
from .engine import Clock
from .world import World, validate_name


class Ledger(Journal[World]):
    model = World
    checkpoint_every = 4

    def __init__(self, root: Path) -> None:
        super().__init__(root / "life", "life.sqlite3", SCHEMA)

    def frame(self, w: World, ask: Ask, workers: int) -> Clock:
        return Clock(w, ask, workers)

    def enter(
        self, name: str, new: str, actor: str = "", visitor: str = "", rev: int | None = None
    ) -> tuple[int, World]:
        revision, w = self.load(name, rev)
        if w.player and w.people[w.player].alive or w.ended or not bool(actor) ^ bool(visitor):
            raise Invalid("Select one available entry")
        if actor and (actor not in w.people or not w.people[actor].alive):
            raise Invalid("Choose a living resident")
        if visitor:
            validate_name(w, visitor)
        self.start(new, w, name, revision)
        return self.run(new, Command(kind="enter", actor=actor, text=visitor), ask=forbid)


def forbid(task: object) -> Never:
    raise Invalid("No inference permitted during entry")
