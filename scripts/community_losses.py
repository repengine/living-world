"""Track loss windows using daily residence and individual exposures."""

import argparse
import json
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor

from living_world.domain import DAY, digest
from living_world.societies.communities import clock
from living_world.societies.communities.state import World, opening


class Losses:
    def __init__(self, w: World) -> None:
        self.history = {
            t: deque([(sum(p.town == t and p.alive for p in w.people.values()), 0)], maxlen=31)
            for t in w.towns
        }
        self.first: dict[str, int] = {}
        self.alerts: list[dict[str, int | str]] = []
        self.severe: set[str] = set()
        self.peaks: Counter[str] = Counter()
        self.months: Counter[str] = Counter()
        self.seasonal: list[list[int]] = []
        self.bottlenecks: Counter[str] = Counter()
        self.petitions: Counter[str] = Counter()
        self.dry_deaths = 0
        self.dry: dict[str, int] = {}
        self.deaths: list[list[int | str]] = []

    def observe(self, w: World) -> None:
        e = w.economy
        residents = Counter(p.town for p in w.people.values() if p.alive and not p.away)
        for t, series in self.history.items():
            total = e.markets[t].casualties
            if not e.land[t].resources["water"].stock:
                self.dry[t] = w.day
            self.months[f"{t}-{(w.day - 1) // 30}"] += total - series[-1][1]
            if w.day - self.dry.get(t, -50) <= 10:
                self.dry_deaths += total - series[-1][1]
            series.append((residents[t], total))
            pop, then = series[0]
            lost = total - then
            self.peaks[t] = max(self.peaks[t], lost)
            if residents[t] == 0 and series[-2][0]:
                self.first.setdefault(t, w.day)
                self.alerts.append(dict(town=t, day=w.day, kind="empty"))
            elif residents[t] and not series[-2][0]:
                self.alerts.append(dict(town=t, day=w.day, kind="resettled"))
            if lost >= 20 or (pop and residents[t] * 4 <= pop * 3):
                if t not in self.severe:
                    self.alerts.append(
                        dict(town=t, day=w.day, kind="severe", start=pop, end=residents[t], deaths=lost)
                    )
                self.severe.add(t)
            else:
                self.severe.discard(t)
        for event in w.events:
            if event.kind == "petition":
                # The order persists for two days. Never infer the issue from prose.
                subject = next(
                    (o.subject for o in w.civic.orders if o.source == event.number), "unknown"
                )
                self.petitions[subject] += 1
            if event.kind == "death":
                self.deaths.append([w.day, event.town, event.actor, event.text])
        if hasattr(e, "exposures"):
            for exposure in e.exposures.values():
                if exposure.day == w.day and exposure.limits:
                    self.bottlenecks.update(exposure.limits)
        if w.day % 365 in (91, 182, 273, 0):
            self.seasonal.append(
                [
                    w.day,
                    *[residents[t] for t in w.towns],
                    e.missed_meals,
                    getattr(e, "missed_drinks", 0),
                    e.hunger_deaths,
                ]
            )

    def report(self, w: World) -> dict[str, object]:
        e = w.economy
        result: dict[str, object] = dict(
            first_empty=self.first,
            peaks=self.peaks,
            alerts=self.alerts,
            months={k: v for k, v in self.months.items() if v},
            seasonal=self.seasonal,
            bottlenecks=self.bottlenecks,
            petitions=self.petitions,
            deaths_log=self.deaths,
            near_empty_spring=self.dry_deaths,
        )
        if hasattr(e, "rollups"):
            cohorts = {k: v.model_dump() for k, v in e.rollups.items()}
            for attr in ("days", "required", "missed", "drank", "missed_drinks"):
                assert (
                    len(
                        {
                            sum(v[attr] for k, v in cohorts.items() if k.startswith(kind + ":"))
                            for kind in ("town", "home", "person", "age", "wealth")
                        }
                    )
                    == 1
                )
            result.update(
                cohorts=cohorts,
                causes=e.deaths_by_cause,
                required=e.required_meals,
                days_exposed=e.ration_days,
                missed_drinks=e.missed_drinks,
                away_days=e.away_days,
            )
        return result


def compare(seed: int) -> dict[str, object]:
    w = opening(seed)
    losses = Losses(w)
    while w.day < 50 * 365:
        clock.advance(w, w.at + DAY)
        losses.observe(w)
        w.events.clear()
        if w.day % 90 == 0:
            w.check()
    w.check()
    return losses.report(w) | dict(seed=w.seed, digest=digest(w))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("seeds", nargs="*", type=int, default=[44, 48])
    args = p.parse_args()
    with ProcessPoolExecutor(max_workers=4, max_tasks_per_child=1) as pool:
        for row in pool.map(compare, args.seeds):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
