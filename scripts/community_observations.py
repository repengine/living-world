"""Separate event-time transfers from rates per completed day on verified histories."""

import argparse
import json
from collections import Counter
from pathlib import Path

from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import DAY, Event, World


class Assistance:
    """Measure recorded gifts and deliveries. Request acknowledgments can overlap them."""

    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()
        self.partners: Counter[tuple[str, str]] = Counter()
        self.houses: set[str] = set()
        self.last: dict[tuple[str, str], int] = {}
        self.private = 0

    def events(self, rows: list[Event]) -> None:
        for event in rows:
            if event.kind == "deliberation":
                self.private += 1
                self.counts["will offered"] += int("arrange an inheritance" in event.changes)
                self.counts["will chosen"] += int(event.choice == "arrange an inheritance")
            if event.kind == "assistance":
                self.counts["request responses"] += 1
            m = event.movement
            if not m or event.kind == "dispatch":
                continue
            n, k = m.sender, m.recipient
            if not m.sender_home or not m.recipient_home:
                self.counts["unclassified"] += 1
                continue
            if m.sender_home == m.recipient_home:
                self.counts["same household"] += 1
                continue
            self.partners[n, k] += 1
            self.houses.update([m.sender_home, m.recipient_home])
            self.counts["cross household"] += 1
            self.counts[{"food": "portions", "water": "drinks"}.get(m.item, m.item)] += m.amount
            self.counts["hours"] -= event.changes.get("hours", 0)
            if (k, n) in self.last and event.at - self.last[k, n] >= 91 * DAY:
                self.counts["reverse after season"] += 1
            self.last[n, k] = event.at

    def day(self, w: World, revision: int) -> None:
        if not w.at:
            return
        active = [x for x in w.economy.exposures.values() if x.day == w.day]
        period = "short" if any(x.missed or x.missed_drinks for x in active) else "quiet"
        self.counts[period + " days"] += 1
        self.counts[period + " adult-days"] += sum(x.age >= 18 for x in active)
        self.counts[period + " private"] += self.private
        self.private = 0


def study(home: Path, line: str) -> dict[str, object]:
    a = Ledger(home)
    _, start = a.load(line, 0)
    log = Assistance()
    revision = a.replay(line, observe_day=log.day, observe_events=log.events)
    _, w = a.load(line, revision)
    results = log.counts
    results["unsettled private"] = log.private
    counted = results["short private"] + results["quiet private"] + log.private
    assert counted == w.counters.get("deliberation", 0) - start.counters.get("deliberation", 0)
    assert results["short days"] + results["quiet days"] == w.day - start.day
    return dict(
        revision=revision,
        counts=results,
        households=len(log.houses),
        pairs=len(log.partners),
        repeat=sum(v > 1 for v in log.partners.values()),
        sources=w.counters,
        missed_drinks=w.economy.missed_drinks,
        required=w.economy.required_meals,
        resident_days=w.economy.ration_days,
        causes=w.economy.deaths_by_cause,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, required=True)
    p.add_argument("--line", required=True)
    args = p.parse_args()
    print(json.dumps(study(args.home, args.line)))
