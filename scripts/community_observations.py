"""Count assistance and model attention at the end of each day of a verified journal."""

import argparse
import json
from collections import Counter
from pathlib import Path

from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import World


def study(home: Path, line: str) -> dict[str, object]:
    a = Ledger(home)
    results: Counter[str] = Counter()
    partners: Counter[tuple[str, str]] = Counter()
    houses: set[str] = set()
    last: dict[tuple[str, str], int] = {}

    def day(w: World, revision: int) -> None:
        if not w.day:
            return
        e = w.economy
        active = [x for x in e.exposures.values() if x.day == w.day]
        period = "short" if any(x.missed or x.missed_drinks for x in active) else "quiet"
        results[period + " days"] += 1
        results[period + " adult-days"] += sum(x.age >= 18 for x in active)
        for event in w.events:
            if event.kind == "deliberation":
                results[period + " private"] += 1
                if "arrange an inheritance" in event.changes:
                    results["will offered"] += 1
                if "chose to arrange an inheritance." in event.text:
                    results["will chosen"] += 1
            if event.kind not in {"water aid", "food aid", "aid"}:
                continue
            n = event.actor
            who = [k for k in event.audience if k != n]
            if len(who) != 1 or n not in w.people:
                results["unclassified"] += 1
                continue
            k = who[0]
            if w.people[k].home == w.people[n].home:
                results["same household"] += 1
                continue
            partners[n, k] += 1
            houses.update([w.people[n].home, w.people[k].home])
            results["cross household"] += 1
            results["portions"] += event.changes.get("food", 0)
            results["drinks"] += event.changes.get("water", 0)
            results["hours"] -= event.changes.get("hours", 0)
            if (k, n) in last and w.day - last[k, n] >= 91:
                results["reverse after season"] += 1
            last[n, k] = w.day

    revision = a.replay(line, observe_day=day)
    _, w = a.load(line, revision)
    assert results["short private"] + results["quiet private"] == w.counters.get("deliberation", 0)
    return dict(
        revision=revision,
        counts=results,
        households=len(houses),
        pairs=len(partners),
        repeat=sum(v > 1 for v in partners.values()),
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
