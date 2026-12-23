"""Locate the shortest intervention window on a fresh policy history."""

import argparse
import json
from collections import Counter
from pathlib import Path

from living_world.domain.state import DAY, World
from living_world.settings.coast import opening
from living_world.simulation import clock, economy, politics, water


def trace(w: World, t: str) -> dict[str, object]:
    e = w.economy
    shop = t + " market"
    active = [p for p in w.people.values() if p.alive and p.town == t and not p.away]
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
    if w.seed != args.seed or w.day > args.day:
        raise ValueError("Mismatched checkpoint")
    t = args.town
    while w.day < args.end:
        if w.day == args.day and args.fix:
            if args.fix == "conserve":
                for person in w.living():
                    resident = w.people[person]
                    if (
                        resident.town == t
                        and economy.can_work(w, person)
                        and resident.age >= 18
                        and not w.economy.conserved.get(person)
                    ):
                        economy.perform(w, person, "conserve", "water", "", 1)
                        print(json.dumps({"intervention": "conserve", "actor": person, "when": w.day}))
            elif args.fix in {"priority", "open"}:
                politics.reserve(w, w.civic.leaders[t], args.fix == "priority")
            else:
                for kind in ["well", "cistern"] if args.fix == "both" else [args.fix]:
                    names = [
                        n
                        for n in w.living()
                        if w.people[n].town == t
                        and w.people[n].age >= 18
                        and w.people[n].labor >= 3
                        and w.people[n].coins >= w.economy.markets[t].prices["parts"] + 5
                        and economy.can_work(w, n)
                    ]
                    if names and w.economy.stock[t + " market"]["parts"]:
                        n = max(names, key=lambda k: w.people[k].skills.get("build", 0))
                        economy.perform(w, n, "buy", "parts", "", 1)
                        economy.perform(w, n, "repair", kind, "", 1)
                        print(json.dumps({"intervention": kind, "actor": n, "when": w.day}))
                    else:
                        print(json.dumps({"failed": kind, "when": w.day}))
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
