"""Long controls keep rolling event totals while discarding transient journal buffers."""

import argparse
import json
import time
from collections import Counter

from living_world.domain import DAY, digest
from living_world.societies.life import material
from living_world.societies.life.engine import Clock
from living_world.societies.life.journal import forbid
from living_world.societies.life.world import World, opening


def soak(both: bool, days: int, shock: str = "") -> None:
    w = opening(both=both)
    if shock:
        material.shock(w, shock, 12)
    start = time.monotonic()
    counts: Counter[str] = Counter()
    for day in range(1, days + 1):
        Clock(w, forbid).advance(day * DAY)
        counts.update(e.kind for e in w.events)
        w.events.clear()
        if day in (1, 7, 30, 90, 365, 1825, days):
            restored = World.model_validate_json(w.model_dump_json())
            restored.check()
            assert digest(w) == digest(restored)
            print(
                json.dumps(
                    dict(
                        day=day,
                        population=len(w.people),
                        alive=sum(p.alive for p in w.people.values()),
                        events=w.serial,
                        work=counts["output"],
                        failures=counts["failed"],
                        stocks=w.stock,
                        food=w.food(),
                        cash=w.cash(),
                        unpaid=sum(p.wage_due for p in w.people.values()),
                        seconds=round(time.monotonic() - start, 2),
                        hash=digest(w),
                    )
                ),
                flush=True,
            )
            w = restored


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--village", action="store_true")
    p.add_argument("--days", type=int, default=1825)
    p.add_argument("--shock", default="")
    args = p.parse_args()
    soak(not args.village, args.days, args.shock)
