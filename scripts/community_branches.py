"""Inspect commitments already open at durable checkpoints and run three real branches each."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from living_world.domain import DAY
from living_world.societies.communities import appeals, decisions, kin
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
    for n in w.living():
        p = w.people[n]
        if p.age < 18 or p.labor < 1 or n in w.travel or n in w.civic.imprisoned:
            continue
        for k in p.parents + p.children + ([p.partner] if p.partner else []):
            q = w.people[k]
            if (
                q.home == p.home
                and kin.near(w, n, k)
                and q.sick_until > w.day
                and q.illness_source
                and q.care_day < w.day
                and k not in w.civic.imprisoned
                and not any({n, k} == {a.actor, a.target} for a in w.society.offers)
            ):
                result.append(
                    Opportunity(rev, q.illness_source, "care", n, k, "care " + k, "visit " + k)
                )
        roof = w.economy.assets.get(p.home + " roof")
        if (
            roof
            and roof.town == p.town
            and roof.condition <= 4
            and roof.source
            and p.labor >= 2
            and (p.inventory.get("boards") or p.inventory.get("wood", 0) >= 2)
        ):
            result.append(Opportunity(rev, roof.source, "roof", n, n, "repair roof", "rest 2"))
    from living_world.societies.communities.play import claims

    for k, e in w.society.probate.items():
        if not e.heir or e.coin < 2 or e.contested_by or w.day > e.at + 30:
            continue
        for n in e.claimants:
            if (
                w.people[n].age >= 18
                and w.people[n].labor > 0
                and k in claims(w, n)
                and w.people[n].coins > 0
                and e.heir not in w.civic.imprisoned
            ):
                result.append(
                    Opportunity(
                        rev, e.event, "estate", n, e.heir, "contest " + k, "give 1 coins " + e.heir
                    )
                )
                break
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


def select(a: Ledger, parent: str, count: int, through: int | None = None) -> list[Opportunity]:
    last, _ = a.load(parent, through)
    seen: set[int] = set()
    chosen: list[Opportunity] = []
    candidates: dict[str, list[Opportunity]] = {}
    # Take one of each available kind before repeating. No downstream result can qualify a case.
    for start in range(1, 30):
        for rev in range(start, last + 1, 29):
            _, w = a.load(parent, rev)
            for case in openings(w, rev):
                if (
                    case.source in seen
                    or case.resident in w.travel
                    or case.resident in w.civic.imprisoned
                ):
                    continue
                seen.add(case.source)
                candidates.setdefault(case.kind, []).append(case)
        if len(candidates) >= 9 and sum(min(len(x), 2) for x in candidates.values()) >= count:
            break
    for slot in range(count):
        for options in candidates.values():
            if slot < len(options):
                candidate = options[slot]
                event = a.history(parent, before=candidate.source + 1, limit=1)[0]
                if candidate.resident not in event.audience:
                    continue
                chosen.append(candidate)
                if len(chosen) == count:
                    return chosen
    raise ValueError(f"Only {len(chosen)} distinct qualifying opportunities")


def observation(w: World, c: Opportunity) -> dict[str, object]:
    p = w.people[c.other]
    q = w.people[c.resident]
    b = p.bonds.get(q.name)
    return dict(
        day=w.day,
        relationship=(b.trust, b.resentment, b.affection, b.obligation) if b else (0, 0, 0, 0),
        assets=(p.coins, q.coins, p.inventory.get("food", 0), q.inventory.get("food", 0)),
        household=(
            p.home,
            q.home,
            p.partner,
            q.partner,
            len(p.children),
            len(q.children),
            bool(p.pregnancy),
            bool(q.pregnancy),
        ),
        business=[
            (a.actor, a.target, a.kind, bool(a.accepted))
            for a in w.society.offers
            if {a.actor, a.target} == {p.name, q.name}
        ],
        hearing=[
            (c.resident in o.support, c.resident in o.opposition)
            for o in w.civic.orders
            if o.source == c.source
        ],
        health=(p.health, q.health),
        shelter=w.economy.assets[p.home + " roof"].condition if p.home in w.economy.homes else None,
        livelihood=(p.work, q.work),
        life=(p.alive, q.alive),
        probate=[
            (k, e.ruling, e.contested_by)
            for k, e in w.society.probate.items()
            if c.resident in e.claimants and c.other == e.heir
        ],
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
        at = start + max(7200, days * DAY)
        while w.at < at and w.people[c.resident].alive:
            _, w = a.run(line, Command(kind="wait", until=at))
        row[str(days)] = observation(w, c)
    row["verified"] = a.replay(line)
    row["cost"] = a.usage(line)
    return row


class Matched:
    """Hold identical private inputs fixed across one matched experiment only."""

    def __init__(self, archive: Ledger, line: str, revision: int) -> None:
        self.saved: dict[str, decisions.Receipt] = {}
        self.new: list[decisions.Receipt] = []
        with archive.connect() as db:
            for row in db.execute(
                "SELECT replies FROM frames WHERE line=? AND rev>? ORDER BY rev LIMIT 4",
                (line, revision),
            ):
                self.saved.update(decisions.parse(row["replies"]))

    def __call__(self, q: decisions.Question) -> decisions.Receipt:
        key = q.key()
        if key not in self.saved:
            self.saved[key] = decisions.request(q)
            self.new.append(self.saved[key])
        return self.saved[key]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=Path.home() / ".dnd-engine/v4-lab")
    p.add_argument("--line", default="e-generations")
    p.add_argument("--prefix", default="e-intervention")
    p.add_argument("--count", type=int, default=12)
    p.add_argument("--first", type=int, default=1)
    p.add_argument(
        "--through", type=int, help="Limit sampling to an immutable prefix ending at this revision"
    )
    p.add_argument("--list", action="store_true")
    args = p.parse_args()
    a = Ledger(args.home)
    cases = select(a, args.line, args.count, args.through)
    for i, c in enumerate(cases, 1):
        if i < args.first:
            continue
        print(json.dumps(asdict(c) | {"index": i}), flush=True)
        if args.list:
            continue
        matched = Matched(a, args.line, c.revision)
        siblings = Ledger(args.home, matched)
        for suffix, action in [("timely", c.timely), ("different", c.different), ("ignore", "")]:
            matched.new.clear()
            row = branch(siblings, args.line, f"{args.prefix}-{i}-{suffix}", c, action)
            row["new_local"] = decisions.usage(matched.new)
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
