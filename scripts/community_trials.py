"""Predeclared survival panel and staged local history. No deleted outliers."""

import argparse
import json
import os
import platform
import resource
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from community_losses import Losses

from living_world.domain import DAY, digest
from living_world.societies.communities import clock, decisions, freight, politics
from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import Command, World, opening

SEEDS = tuple(range(41, 61))
HOLDOUT = (107, 233, 381, 613, 907, 1279)
CHECKPOINTS = (1, 30, 365, 5 * 365, 50 * 365)


def metrics(w: World) -> dict[str, object]:
    e = w.economy
    active = [p for p in w.people.values() if p.alive]
    return dict(
        seed=w.seed,
        days=w.day,
        serial=w.serial,
        people=len(w.people),
        alive=len(active),
        population=dict(Counter(p.town for p in active)),
        generations=dict(Counter(p.generation for p in active)),
        deaths=w.counters.get("death", 0),
        hunger_deaths=e.hunger_deaths,
        missed=e.missed_meals,
        arrears=sum(p.arrears for p in w.people.values()),
        in_kind=sum(e.in_kind.values()),
        routes=e.routes,
        deliveries=e.deliveries,
        shipped_outside=e.outside_routes,
        professions=dict(Counter(p.work for p in active)),
        age_bands=dict(
            Counter("child" if p.age < 18 else "adult" if p.age < 65 else "elder" for p in active)
        ),
        journeys=w.society.journeys,
        arrivals=w.society.arrivals,
        departures=w.society.departures,
        adoptions=w.society.adoptions,
        apprenticeships=w.society.apprenticeships,
        kept=w.society.kept,
        broken=w.society.broken,
        harm=sum(b.resentment > 0 for p in active for b in p.bonds.values()),
        sources=w.counters,
        births=w.society.births,
        unions=w.society.unions,
        projects=w.society.projects,
        tenure=w.counters.get("election", 0),
        work=e.work,
        offices=w.civic.leaders,
        treasury=w.treasury,
        domestic=sum(p.coins for p in w.people.values())
        + sum(w.treasury.values())
        + sum(v for k, v in e.cash.items() if k != "outside"),
        outside=e.cash["outside"],
        prices={t: m.prices["food"] for t, m in e.markets.items()},
        fallback={t: m.fallback for t, m in e.markets.items()},
        digest=digest(w),
    )


def impose(w: World, condition: str) -> None:
    """Feasibility control only. Never invoked by the game or scored as voluntary."""
    for town in w.towns:
        e = w.economy
        m = e.markets[town]
        people = max(1, m.needs["food"] // 4)
        chair = w.civic.leaders[town]
        if (
            condition in {"priority", "imposed"}
            and chair
            and e.land[town].resources["water"].stock < 2 * people
            and not w.civic.service.get("water " + town)
        ):
            if chair in politics.local(w, town) and chair not in w.civic.imprisoned:
                politics.reserve(w, chair, True)
        if (
            condition in {"grain", "imposed"}
            and not w.civic.service.get("grain " + town)
            and e.stock[town + " market"]["grain"] < freight.grain_target(w, town)
        ):
            if m.delegate in politics.local(w, town) and m.delegate not in w.civic.imprisoned:
                freight.commission(w, m.delegate, True)


def control(spec: tuple[int, int, bool, str]) -> dict[str, object]:
    seed, days, both, label = spec
    start = time.monotonic()
    w = opening(seed, both)
    if label.startswith("cut-"):
        for item in label.split("-")[1:]:
            if item != "none":
                clock.block(w, item, days + 1)
    if label in {"neither", "parts", "flour", "both"}:
        clock.block(w, "outside", days + 1)
        if label == "neither":
            clock.block(w, "road", days + 1)
        for k in (
            "parts",
            "flour",
            "food",
            "grain",
            "wood",
            "ore",
            "wool",
            "fuel",
            "fish",
            "boards",
            "cloth",
            "scrap",
        ):
            if k != label and not (label == "both" and k in {"parts", "flour"}):
                w.blocked[k] = days + 1
    losses = Losses(w)
    try:
        annual = []
        while w.day < days:
            if label in {"priority", "grain", "imposed"}:
                impose(w, label)
            clock.advance(w, (w.day + 1) * DAY)
            losses.observe(w)
            if not w.day % 90 or w.day == days:
                w.check()
            if w.day % 365 == 0:
                annual.append(
                    [
                        sum(p.alive and not p.away and p.town == t for p in w.people.values())
                        for t in w.towns
                    ]
                    + [w.society.births, w.economy.hunger_deaths, w.economy.missed_meals]
                )
            w.events = []
    except Exception as exc:
        return {"error": repr(exc), "seed": seed, "label": label, "day": w.day, "target": days}
    return (
        metrics(w)
        | losses.report(w)
        | dict(label=label, annual=annual, seconds=round(time.monotonic() - start, 3))
    )


def matrix(held: bool) -> list[tuple[int, int, bool, str]]:
    if held:
        return [(s, 18250, True, "confirmation") for s in HOLDOUT]
    return (
        [(s, 365, False, "village") for s in SEEDS]
        + [(s, d, True, "region") for d in (1825, 18250) for s in SEEDS]
        + [(s, 36500, True, "century") for s in SEEDS[:5]]
    )


def history(a: Ledger, line: str, limit: int) -> None:
    if line not in a.lines():
        w = opening()
        w.local = True
        w.model = decisions.MODEL
        a.start(line, w)
    _, w = a.load(line)
    if w.seed != 42 or not w.local or w.player:
        raise ValueError("Select a fresh seed-42 local benchmark")
    for days in CHECKPOINTS:
        if days > limit:
            break
        if days <= w.day:
            continue
        if days == 18250:
            cost = a.usage(line)["wall_ms"] / 1000
            projected = cost * days / w.day * max(1, len(w.living()) / 60)
            if w.day < 1825 or projected >= 43200 or len(set(w.people[n].town for n in w.living())) < 2:
                raise ValueError("Review population and measured five-year forecast before scaling.")
        rev, w = a.run(line, None if a.pending(line) else Command(kind="advance", until=days * DAY))
        if w.day != days:
            raise ValueError("Recheck pending target.")
        row = metrics(w) | dict(
            revision=rev,
            usage=a.usage(line),
            rss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            stored_bytes=a.path.stat().st_size,
        )
        print(json.dumps(row), flush=True)
        verified = a.replay(line)
        assert verified == rev
        print("verified", rev, flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "mode",
        choices=[
            "matrix",
            "freight",
            "history",
            "holdout",
            "development",
            "confirmation",
            "followup",
            "century",
            "quick",
            "imposed",
            "priority",
            "grain",
        ],
    )
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--home", type=Path, default=Path.home() / ".dnd-engine/v4-lab")
    p.add_argument("--line", default="e-generations")
    p.add_argument("--days", type=int, choices=CHECKPOINTS, default=1825)
    p.add_argument("--reverse", action="store_true")
    args = p.parse_args()
    if args.mode == "history":
        history(Ledger(args.home), args.line, args.days)
        return
    specs = (
        matrix(args.mode == "holdout")
        if args.mode != "freight"
        else [
            (42, 33, True, k)
            for k in [
                "cut-none",
                "cut-parts",
                "cut-flour",
                "cut-parts-flour",
                "neither",
                "parts",
                "flour",
                "both",
            ]
        ]
    )
    if args.mode in {
        "development",
        "confirmation",
        "followup",
        "century",
        "quick",
        "imposed",
        "priority",
        "grain",
    }:
        seeds = tuple(range(81101, 81121)) if args.mode == "confirmation" else SEEDS
        if args.mode == "followup":
            seeds = tuple(range(81201, 81221))
        if args.mode == "century":
            seeds = SEEDS[:5]
        specs = [(s, 36500 if args.mode == "century" else 18250, True, args.mode) for s in seeds]
        if args.mode == "quick":
            specs = [(42, n, True, "quick") for n in (1, 33, 91, 365, 1825)]
    if args.reverse:
        specs.reverse()
    failed = False
    with ProcessPoolExecutor(max_workers=args.workers, max_tasks_per_child=1) as pool:
        tasks = [(s, pool.submit(control, s)) for s in specs]
        for (seed, days, both, label), job in tasks:
            try:
                result = job.result()
            except Exception as exc:
                result = {"error": repr(exc), "seed": seed, "target": days, "label": label}
            failed |= "error" in result
            result.update(
                python=platform.python_version(),
                hash_seed=os.getenv("PYTHONHASHSEED", "random"),
                mode="policy",
                towns=2 if both else 1,
            )
            print(json.dumps(result), flush=True)
    if failed:
        raise SystemExit("Failed rows retained")


if __name__ == "__main__":
    main()
