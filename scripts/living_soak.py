"""Seeded offline endurance. No provider, no campaign writes."""

import json
from collections import Counter

from living_world.domain import DAY, digest
from living_world.societies.living.engine import Day
from living_world.societies.living.world import World, opening
from living_world.societies.model import Command


def run(seed: int, both: bool, stress: bool, days: int) -> None:
    w = opening(seed, both)
    if stress:
        w.hours_delayed = 72
        w.titles["Sea Lark"].condition = 0
        w.stock["Greyhaven"] = 40
        w.initial_food = w.food()
    s = Day(w)
    events: Counter[str] = Counter()
    for day in range(1, days + 1):
        c = Command(kind="advance", until=day * DAY)
        while w.at < c.until:
            s.step(c)
        assert all(
            e.at <= w.at
            and set(e.audience) <= w.people.keys()
            and all(0 < i < e.number for i in e.causes)
            for e in s.events
        )
        events.update(e.kind for e in s.events)
        s.events.clear()
        if day in {1, 7, 30, 90, 365, days}:
            w.check()
            assert World.model_validate_json(w.model_dump_json()) == w
            print(
                json.dumps(
                    dict(
                        seed=seed,
                        population=len(w.people),
                        stress=stress,
                        days=day,
                        sha=digest(w),
                        decisions=events["choice"],
                        deliveries=events["receipt"],
                        stock=w.stock,
                        cash=w.cash(),
                        hungry={n: p.shortfalls for n, p in w.people.items() if p.shortfalls},
                        missed=events["missed"],
                        food=w.food(),
                        events=w.serial,
                        worn=[k for k, t in w.titles.items() if not t.condition],
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    run(42, False, False, 365)
    for i in range(42, 47):
        run(i, True, True, 90)
        run(i, True, False, 5 * 365 if i == 42 else 365)
