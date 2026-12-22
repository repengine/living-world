"""Offline-only integrity, dispatch forecast and private-view checks across five annual seeds."""

import json
from collections import Counter

from living_world.domain import DAY, digest
from living_world.societies.model import Command
from living_world.societies.region.engine import Session
from living_world.societies.region.state import build
from living_world.societies.region.views import perspective


def measure(seed: int, both: bool) -> None:
    w = build(seed, both)
    s = Session(w)
    counts: Counter[str] = Counter()
    for day in range(1, 366):
        cmd = Command(kind="advance", until=day * DAY)
        while w.at < cmd.until:
            s.step(cmd)
        counts.update(e.kind for e in s.events)
        assert all(e.at <= w.at and all(0 < i < e.number for i in e.causes) for e in s.events)
        s.events.clear()
        if day not in {1, 7, 30, 90, 365}:
            continue
        for n, p in w.people.items():
            packet = perspective(w, n)
            assert not any(q.private and q.private in packet for k, q in w.people.items() if k != n)
            assert not p.task and p.alive and p.food >= 0
        print(
            json.dumps(
                dict(
                    people=len(w.people),
                    seed=seed,
                    days=day,
                    events=w.serial,
                    reviews=counts["choice"],
                    production=w.production,
                    consumption=w.consumption,
                    spoilage=w.lost,
                    shortages=counts["shortage"],
                    distress=counts["distress"],
                    cash=w.cash(),
                    food=w.food(),
                    min_reviews=min(p.reviews for p in w.people.values()),
                    sha=digest(w),
                )
            ),
            flush=True,
        )
    assert all(p.age > 10 and p.reviews > 0 for p in w.people.values())


if __name__ == "__main__":
    measure(42, False)
    for seed in range(42, 47):
        measure(seed, True)
