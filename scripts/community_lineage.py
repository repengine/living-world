"""Read a founding community journal and verify up to three distinct generational paths."""

from __future__ import annotations

import argparse
import json
import sqlite3
import zlib
from collections import Counter, deque
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from living_world.application.journal import EVENTS, checksum
from living_world.application.library import JOURNAL
from living_world.application.library import home as campaign_home
from living_world.domain.state import DAY, Event, Invalid, World

# Search only explicitly linked family and vocational events. The complete sequence,
# including unrelated events, must still have consecutive numbers and earlier sources.
KIN = {
    "birth",
    "death",
    "guardian",
    "dependent care",
    "custom",
    "adoption",
    "apprenticeship",
    "learned trade",
    "learned",
    "lesson",
    "method",
    "adulthood",
    "partnership",
    "expecting",
    "inheritance",
    "will",
    "estate ruling",
    "settled",
    "offered lodging",
    "family notice",
    "separation",
}


@dataclass
class Evidence:
    events: dict[int, Event] = field(default_factory=dict)
    unlinked: set[int] = field(default_factory=set)
    serial: int = 0
    at: int = 0

    def append(self, events: list[Event]) -> None:
        for e in events:
            if (
                e.number != self.serial + 1
                or e.at < self.at
                or any(not 1 <= k < e.number for k in e.causes)
            ):
                raise Invalid(f"Broken source sequence at event {e.number}")
            self.serial = e.number
            self.at = e.at
            if e.kind in KIN:
                self.events[e.number] = e

    def path(self, start: int, end: int) -> tuple[int, ...]:
        """Shortest recorded sequence, never inferred from proximity in time."""
        if not start or end < start:
            return ()
        queue: deque[tuple[int, ...]] = deque([(end,)])
        visited = {end}
        while queue:
            route = queue.popleft()
            if route[0] == start:
                return route
            for cause in sorted(self.events[route[0]].causes):
                if cause in self.events and cause >= start and cause not in visited:
                    visited.add(cause)
                    queue.append((cause, *route))
        return ()


@dataclass(frozen=True)
class Lesson:
    teacher: str
    student: str
    skill: str
    level: int
    proof: tuple[int, int, int]


@dataclass(frozen=True)
class Chain:
    kind: str
    people: tuple[str, str, str]
    route: tuple[int, ...]
    proof: tuple[int, ...]
    result: str


def lessons(w: World, data: Evidence) -> dict[int, Lesson]:
    result = {}
    for i, e in data.events.items():
        if e.kind != "learned trade":
            continue
        witness = [k for k in e.audience if k != e.actor]
        if len(witness) != 1 or e.actor not in w.people or witness[0] not in w.people:
            raise Invalid(f"Missing instructor at {i}")
        teacher = witness[0]
        skill = e.text.removeprefix(f"{e.actor} gained a level in ").removesuffix(f" from {teacher}.")
        gained = [
            data.events[x] for x in e.causes if x in data.events and data.events[x].kind == "learned"
        ]
        if not gained and any(x in data.events and data.events[x].kind == "method" for x in e.causes):
            # A method and a proficiency gain can coincide. Exclude a broken
            # edge and disclose it rather than guessing from event order.
            data.unlinked.add(i)
            continue
        if len(gained) != 1:
            raise Invalid(f"Missing skill gain at {i}")
        gain = gained[0]
        level = gain.changes.get("proficiency", 0)
        source = data.events.get(gain.causes[0]) if gain.causes else None
        if (
            gain.actor != e.actor
            or gain.at != e.at
            or not 0 < level <= w.people[e.actor].skills.get(skill, 0)
            or not source
            or source.kind != "lesson"
            or source.actor != teacher
            or e.actor not in source.audience
            or source.at != gain.at
            or not source.text.startswith(f"{teacher} demonstrated {skill} to {e.actor} ")
            or source.changes.get("level", 0) < level
        ):
            raise Invalid(f"Unsupported skill gain at {i}")
        result[i] = Lesson(teacher, e.actor, skill, level, (source.number, gain.number, i))
    return result


def succession(w: World, data: Evidence) -> dict[int, tuple[str, str, int, int]]:
    result = {}
    for i, e in data.events.items():
        if e.kind != "inheritance":
            continue
        estate = w.society.probate[e.actor]
        heir = estate.heir
        if not heir:
            continue
        if (
            w.society.estates.get(e.actor) != heir
            or w.people[e.actor].alive
            or estate.at != e.at // DAY
            or not any(
                k in data.events and data.events[k].kind == "death" and data.events[k].actor == e.actor
                for k in e.causes
            )
            or not e.text.startswith(
                f"{heir} succeeded to {e.actor}'s estate with {estate.coin} coins and {estate.debt} unpaid debt"
            )
        ):
            raise Invalid(f"Unsupported estate at {i}")
        result[i] = (e.actor, heir, estate.coin, estate.debt)
    return result


def candidates(w: World, data: Evidence) -> list[Chain]:
    outcomes = lessons(w, data)
    estates = succession(w, data)
    found: list[Chain] = []
    for n, p in w.people.items():
        if p.generation:
            birth = data.events.get(p.origin)
            if (
                not birth
                or birth.kind != "birth"
                or n not in birth.audience
                or birth.actor not in p.parents
                or birth.at // DAY != p.born
                or birth.text != f"{birth.actor} gave birth to {n} in {birth.town}."
            ):
                raise Invalid(f"Missing birth history for {n}")
    for i, b in outcomes.items():
        for cause in data.events[i].causes:
            first = outcomes.get(cause)
            if first and first.student == b.teacher and first.skill == b.skill:
                found.append(
                    Chain(
                        "teaching relay",
                        (first.teacher, b.teacher, b.student),
                        (cause, i),
                        first.proof + b.proof,
                        f"{first.skill} reached level {first.level} for {first.student} and level {b.level} for {b.student}.",
                    )
                )
            if cause in estates:
                deceased, heir, coins, debt = estates[cause]
                if heir == b.teacher and coins + debt:
                    found.append(
                        Chain(
                            "heir teaches",
                            (deceased, heir, b.student),
                            (cause, i),
                            (cause, *b.proof),
                            f"{heir} inherited {coins} coins and {debt} unpaid debt. {b.student} later learned {b.skill} to level {b.level}.",
                        )
                    )
        child = w.people[b.student]
        if child.generation < 2:
            continue
        path = data.path(child.origin, i)
        if not path:
            continue
        # Two recorded births. Require a direct link to the parent's own birth
        # as well as a later gain by the grandchild on the recorded family path.
        for k in child.parents:
            parent = w.people[k]
            if not parent.origin or parent.origin not in data.events[child.origin].causes:
                continue
            grandparent = data.events[parent.origin].actor
            found.append(
                Chain(
                    "family apprenticeship",
                    (grandparent, k, b.student),
                    (parent.origin, *path),
                    (parent.origin, child.origin, *b.proof),
                    f"{b.student} learned {b.skill} to level {b.level} from {b.teacher}.",
                )
            )
    for i, (dead, heir, cash, debt) in estates.items():
        parent = w.people[dead]
        if parent.origin and heir in parent.children and cash + debt:
            for cause in data.events[i].causes:
                death = data.events.get(cause)
                if death and death.kind == "death" and parent.origin in death.causes:
                    route = (parent.origin, cause, i)
                    found.append(
                        Chain(
                            "family succession",
                            (data.events[parent.origin].actor, dead, heir),
                            route,
                            route,
                            f"{heir} inherited {cash} coins and {debt} unpaid debt from parent {dead}.",
                        )
                    )
        for previous_id in data.events[i].causes:
            if previous_id not in estates:
                continue
            previous, successor, coins, liability = estates[previous_id]
            if successor == dead and cash + debt and coins + liability:
                found.append(
                    Chain(
                        "estate relay",
                        (previous, dead, heir),
                        (previous_id, i),
                        (previous_id, i),
                        f"{dead} inherited {coins} coins and {liability} unpaid debt. {heir} later inherited {cash} coins and {debt} unpaid debt.",
                    )
                )
    return [
        x
        for x in found
        if len(set(x.people)) == 3
        and all(
            w.people[a].generation < w.people[b].generation
            for a, b in zip(x.people, x.people[1:], strict=False)
        )
    ]


def report(w: World, data: Evidence, proofs: set[int] | None = None) -> dict[str, object]:
    w.check()
    if data.serial != w.serial or data.at > w.at:
        raise Invalid("Incomplete history")
    pool = candidates(w, data)
    counts = Counter(c.kind for c in pool)
    selected: list[dict[str, object]] = []
    used: set[str] = set()
    kinds: set[str] = set()
    priority = (
        "teaching relay",
        "estate relay",
        "family succession",
        "family apprenticeship",
        "heir teaches",
    )
    while pool and len(selected) < 3:
        best = min(
            pool,
            key=lambda c: (
                c.kind in kinds,
                len(used.intersection(c.people)),
                priority.index(c.kind),
                c.route[-1],
                len(c.route),
                c.people,
            ),
        )
        if any(
            first not in data.events[last].causes
            for first, last in zip(best.route, best.route[1:], strict=False)
        ):
            raise Invalid("Missing direct cause")
        if proofs is not None:
            proofs.update(best.route)
            proofs.update(best.proof)
        used.update(best.people)
        kinds.add(best.kind)
        selected.append(
            dict(
                kind=best.kind,
                people=best.people,
                generations=[w.people[k].generation for k in best.people],
                route=best.route,
                consequence=best.result,
                evidence=[
                    dict(number=i, day=data.events[i].at // DAY, text=data.events[i].text)
                    for i in best.proof
                ],
            )
        )
        pool = [c for c in pool if c.people[2] != best.people[2]]
    return dict(
        seed=w.seed,
        days=w.day,
        local=w.local,
        events=w.serial,
        counts=counts,
        excluded_skill_links=sorted(data.unlinked),
        chains=selected,
        shortfall=3 - len(selected),
    )


def checkpoint(row: sqlite3.Row) -> World:
    w = World.model_validate_json(zlib.decompress(row["state"]))
    if row["hash"] != checksum(w, row["cmd"], row["events"], row["replies"]) or w.at != row["at"]:
        raise Invalid(f"Invalid checkpoint {row['rev']}")
    return w


def audit(home: Path, line: str) -> dict[str, object]:
    """Open the saved journal read-only. Full offline replay is a separate acceptance check."""
    path = home / JOURNAL
    data = Evidence()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        root = db.execute("SELECT parent FROM lines WHERE name=?", (line,)).fetchone()
        if not root or root[0]:
            raise Invalid("Choose an existing founding line")
        if db.execute("SELECT 1 FROM pending WHERE line=?", (line,)).fetchone():
            raise Invalid("Wait for the pending advance to finish")
        last = db.execute(
            "SELECT * FROM frames WHERE line=? ORDER BY rev DESC LIMIT 1", (line,)
        ).fetchone()
        if not last:
            raise Invalid("No community history")
        w = checkpoint(last)
        ends = []
        for rev, row in enumerate(
            db.execute("SELECT rev,events FROM frames WHERE line=? ORDER BY rev", (line,))
        ):
            if row["rev"] != rev:
                raise Invalid("Missing journal revision")
            data.append(EVENTS.validate_json(zlib.decompress(row["events"])))
            ends.append(data.serial)
        proofs: set[int] = set()
        result = report(w, data, proofs)
        checked = []
        for rev, end in enumerate(ends):
            batch = {i for i in proofs if i <= end}
            if not batch:
                continue
            row = db.execute("SELECT * FROM frames WHERE line=? AND rev=?", (line, rev)).fetchone()
            frame = checkpoint(row)
            if frame.serial != end:
                raise Invalid("Incorrect event count in source frame")
            checked.append(rev)
            proofs.difference_update(batch)
        if proofs:
            raise Invalid("Missing source frame")
    return (
        dict(line=line, revision=last["rev"], checkpoint=last["hash"], verified_source_frames=checked)
        | result
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=campaign_home())
    parser.add_argument("--line", default="e-generations")
    args = parser.parse_args()
    print(json.dumps(audit(args.home, args.line), indent=2))


if __name__ == "__main__":
    main()
