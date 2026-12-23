"""Reconstruct exceptional losses. Compare matched copies with changed spring recharge."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

from living_world.domain import digest
from living_world.societies.communities import clock, politics
from living_world.societies.communities.state import DAY, World, opening


def follow(w: World) -> dict[str, object]:
    dry = {t: 0 for t in w.towns}
    initial = {t: w.economy.markets[t].casualties for t in w.towns}
    warning = {t: 0 for t in w.towns}
    peaks = {t: 0 for t in w.towns}
    at = {t: 0 for t in w.towns}
    first = {t: 0 for t in w.towns}
    while w.day < 50 * 365:
        clock.advance(w, w.at + DAY)
        for e in w.events:
            if e.kind == "starvation risk" and "water" in e.text:
                warning[e.town] += 1
        for t in w.towns:
            if not w.economy.land[t].resources["water"].stock:
                dry[t] += 1
                if not first[t]:
                    first[t] = w.day
            deaths = w.economy.markets[t].casualties
            if deaths - initial[t] > peaks[t]:
                peaks[t] = deaths - initial[t]
                at[t] = w.day
            initial[t] = deaths
        w.events = []
        if w.day % 30 == 0:
            w.check()
    w.check()
    return dict(
        days_empty=dry,
        first_empty=first,
        warning=warning,
        peak_day_deaths=peaks,
        peak_at=at,
        deaths=initial,
        missing=w.economy.missed_meals,
        living={t: sum(w.people[n].town == t for n in w.living()) for t in w.towns},
        digest=digest(w),
    )


def compare(seed: int) -> dict[str, object]:
    w = opening(seed)
    for _ in range(42):
        clock.advance(w, w.at + 365 * DAY)
        w.check()
        w.events = []
    other = w.model_copy(deep=True)
    for land in other.economy.land.values():
        land.resources["water"].growth *= 2
    reserve = w.model_copy(deep=True)
    for chair in reserve.civic.leaders.values():
        politics.reserve(reserve, chair, True)
    return dict(seed=seed, base=follow(w), recharge=follow(other), reserve=follow(reserve))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("seeds", nargs="*", type=int, default=[44, 48])
    args = p.parse_args()
    with ProcessPoolExecutor(max_workers=4) as pool:
        for row in pool.map(compare, args.seeds):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
