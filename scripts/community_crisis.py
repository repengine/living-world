"""Locate the shortest intervention window on a fresh policy history."""

import argparse
import json
from collections import Counter
from pathlib import Path

from living_world.domain.presence import can_work, in_town
from living_world.domain.state import DAY, Task, World
from living_world.research.interventions import submit
from living_world.settings.coast import opening
from living_world.simulation import clock, water


def trace(w: World, t: str) -> dict[str, object]:
    e = w.economy
    shop = t + " market"
    active = [p for n, p in w.people.items() if in_town(w, n, t)]
    rows = [x for x in e.exposures.values() if x.town == t and x.day == w.day]
    return dict(
        day=w.day,
        town=t,
        pop=len(active),
        food=e.stock[shop]["food"],
        grain=e.stock[shop]["grain"],
        flour=e.stock[shop]["flour"],
        fuel=e.stock[shop]["fuel"],
        coins=e.cash[shop],
        spring=e.land[t].resources["water"].stock,
        water=water.available(w, t),
        reserved=bool(water.priority(w, t)),
        missing=sum(x.missed for x in rows),
        dry=sum(x.missed_drinks for x in rows),
        injured=sum(bool(x.food_injury or x.water_injury) for x in rows),
        able=sum(p.health > 15 and p.age >= 12 for p in active),
        deaths=e.markets[t].casualties,
        chair=w.civic.leaders[t],
        merchant=e.markets[t].delegate,
        limits=Counter(k for x in rows for k in x.limits),
        orders=[
            x.text
            for x in w.events
            if x.town == t
            and x.kind
            in {"water order", "water rights", "waterworks", "supply decision", "grain order"}
        ],
        works={
            k: [j.condition, j.stored, j.remaining, j.flow]
            for k, j in e.projects.items()
            if j.town == t
        },
    )


def intervene(w: World, town: str, remedy: str) -> list[dict[str, object]]:
    """A feasibility control deliberately selects the person and task. Costs and failures stand."""
    actions = []

    def assign(task: Task, *continuation: Task) -> None:
        status = submit(w, task, *continuation)
        actions.append(
            dict(control=remedy, actor=task.actor, operation=task.verb, at=w.at, status=status)
        )

    if remedy == "conserve":
        for n in w.living():
            p = w.people[n]
            if p.town == town and p.age >= 18 and not w.economy.conserved.get(n):
                assign(Task(actor=n, verb="conserve", item="water"))
    elif remedy in {"priority", "open"}:
        assign(
            Task(
                actor=w.civic.leaders[town],
                verb="reserve",
                item="water" if remedy == "priority" else "abolish",
            )
        )
    else:
        for kind in ("well", "cistern") if remedy == "both" else (remedy,):
            names = [
                n
                for n in w.living()
                if w.people[n].town == town
                and w.people[n].age >= 18
                and can_work(w, n)
                and w.people[n].labor >= water.PROJECT_HOURS + 1
                and w.people[n].coins >= w.economy.markets[town].prices["parts"] + 5
            ]
            if not names:
                actions.append(dict(control=kind, at=w.at, status="no candidate"))
                continue
            n = max(names, key=lambda k: w.people[k].skills.get("build", 0))
            assign(Task(actor=n, verb="buy", item="parts"), Task(actor=n, verb="repair", item=kind))
    return actions


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("seed", type=int)
    p.add_argument("day", type=int)
    p.add_argument("end", type=int)
    p.add_argument("--town", default="Greyhaven")
    p.add_argument("--cache", type=Path)
    p.add_argument("--restore", type=Path)
    p.add_argument("--fix", choices=["well", "cistern", "priority", "open", "both", "conserve"])
    args = p.parse_args()
    w = World.model_validate_json(args.restore.read_bytes()) if args.restore else opening(args.seed)
    w.check()
    if w.player or w.local or w.seed != args.seed or w.day > args.day:
        raise ValueError("Mismatched checkpoint")
    t = args.town
    while w.day < args.end:
        if w.day == args.day and args.fix:
            for assignment in intervene(w, t, args.fix):
                print(json.dumps(assignment))
        clock.advance(w, (w.day + 1) * DAY)
        if w.day >= args.day:
            print(json.dumps(trace(w, args.town)), flush=True)
        w.events = []
        if w.day == args.day and args.cache:
            with args.cache.open("x") as f:
                f.write(w.model_dump_json())
        if w.day % 90 == 0:
            w.check()
    w.check()


if __name__ == "__main__":
    main()
