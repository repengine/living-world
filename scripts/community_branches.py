"""Inspect commitments already open at durable checkpoints and run three real branches each."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from living_world.domain import DAY
from living_world.societies.communities import appeals, kin
from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import Command, World


@dataclass(frozen=True)
class Opportunity:
    revision: int
    source: int
    kind: str
    resident: str
    other: str
    timely: str
    different: str


def openings(w: World, rev: int) -> list[Opportunity]:
    result = []
    for a in w.society.offers:
        n, k = a.target, a.actor
        if a.accepted or not kin.near(w, n, k) or w.people[n].labor < 1 or w.people[n].age < 18:
            continue
        if a.kind in kin.FAMILY and not kin.eligible(w, k, n, a.kind, a.item):
            continue
        result.append(Opportunity(rev, a.event, a.kind, n, k, "accept " + k, "decline " + k))
    for o in w.civic.orders:
        for n in w.living():
            if (
                w.people[n].age >= 18
                and w.people[n].town == o.town
                and n not in o.support + o.opposition
            ):
                result.append(
                    Opportunity(
                        rev,
                        o.source,
                        o.subject,
                        n,
                        o.person,
                        "support " + o.person,
                        "oppose " + o.person,
                    )
                )
                break
    for r in w.appeals.values():
        for n in r.witnesses:
            if (
                appeals.present(w, r, n)
                and w.people[n].age >= 18
                and w.people[n].inventory.get(r.item, 0) >= r.amount
            ):
                result.append(
                    Opportunity(
                        rev,
                        r.source,
                        r.item,
                        n,
                        r.person,
                        f"answer {r.amount} {r.item} {r.person}",
                        "refuse " + r.person,
                    )
                )
                break
    return result


def select(a: Ledger, parent: str, count: int) -> list[Opportunity]:
    last, _ = a.load(parent)
    kinds: Counter[str] = Counter()
    seen: set[int] = set()
    chosen: list[Opportunity] = []
    # Systematic spacing. Prefer different opportunities over repeated visits.
    for start in range(1, 30):
        for rev in range(start, last + 1, 29):
            _, w = a.load(parent, rev)
            for case in sorted(openings(w, rev), key=lambda c: kinds[c.kind]):
                if kinds[case.kind] >= 3 or case.source in seen:
                    continue
                seen.add(case.source)
                chosen.append(case)
                kinds[case.kind] += 1
                if len(chosen) >= count:
                    return chosen
                break
    raise ValueError(f"Only {len(chosen)} distinct qualifying opportunities")


def observation(w: World, c: Opportunity) -> dict[str, object]:
    p = w.people[c.other]
    q = w.people[c.resident]
    b = p.bonds.get(q.name)
    return dict(
        day=w.day,
        relationship=(b.trust, b.resentment, b.affection, b.obligation) if b else (0, 0, 0, 0),
        assets=(p.coins, q.coins, p.inventory.get("food", 0), q.inventory.get("food", 0)),
        household=(p.home, q.home, p.partner, q.partner, len(p.children), len(q.children)),
        health=(p.health, q.health),
        livelihood=(p.work, q.work),
        life=(p.alive, q.alive),
        rights=(w.civic.custody, w.civic.construction, w.civic.rate, w.civic.leaders),
        public=(w.society.births, w.society.projects, w.society.unions),
    )


def branch(a: Ledger, parent: str, line: str, c: Opportunity, action: str) -> dict[str, object]:
    _, w = a.enter(parent, line, c.resident, rev=c.revision)
    start = w.at
    _, w = a.run(line, Command(kind="order", text="authorize routines"))
    effects: list[str] = []
    if action:
        _, w = a.run(line, Command(kind="action", text=action))
        effects = [e.kind for e in w.events]
    row: dict[str, object] = {"line": line, "effects": effects}
    for days in [0, 7, 90]:
        at = start + max(120, days * DAY)
        while w.at < at and w.people[c.resident].alive:
            _, w = a.run(line, Command(kind="wait", until=at))
        row[str(days)] = observation(w, c)
    row["verified"] = a.replay(line)
    row["cost"] = a.usage(line)
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=Path.home() / ".dnd-engine/v4-lab")
    p.add_argument("--line", default="e-generations")
    p.add_argument("--prefix", default="e-intervention")
    p.add_argument("--count", type=int, default=12)
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--list", action="store_true")
    args = p.parse_args()
    a = Ledger(args.home)
    cases = select(a, args.line, args.count)
    for i, c in enumerate(cases, 1):
        if i < args.first:
            continue
        print(json.dumps(asdict(c) | {"index": i}), flush=True)
        if args.list:
            continue
        for suffix, action in [("timely", c.timely), ("different", c.different), ("ignore", "")]:
            print(
                json.dumps(branch(a, args.line, f"{args.prefix}-{i}-{suffix}", c, action)), flush=True
            )


if __name__ == "__main__":
    main()
