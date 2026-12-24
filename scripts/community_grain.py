"""Follow destination-specific grain mandates, payments and cargo through each command."""

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from living_world.domain import accounts
from living_world.domain.state import DAY, Command, Event, World
from living_world.settings.coast import opening
from living_world.simulation import clock, play
from living_world.simulation.decisions import disabled


@dataclass
class Shipments:
    town: str
    counts: Counter[str] = field(default_factory=Counter)
    cargo: dict[int, int] = field(default_factory=dict)
    actions: list[tuple[int, int, str, str]] = field(default_factory=list)
    outside: int = 0

    def collect(self, events: list[Event]) -> None:
        for e in events:
            if e.kind == "dispatch" and (m := e.movement) and m.item == "grain":
                if m.sender == "outside":
                    self.outside += m.amount
                if m.destination != self.town or m.recipient != self.town + " market":
                    continue
                self.cargo[e.number] = m.amount
                self.counts["sent"] += m.amount
                self.counts["paid"] += e.changes["price"] + e.changes["toll"]
                self.counts["imports" if m.sender == "outside" else "regional"] += m.amount
            elif e.kind == "delivery" and any(k in self.cargo for k in e.causes):
                src = next(k for k in e.causes if k in self.cargo)
                if self.cargo.pop(src) != e.changes["grain"]:
                    raise ValueError("The delivered amount differs from dispatch.")
                self.counts["received"] += e.changes["grain"]
            elif e.town != self.town or e.kind not in {
                "supply decision",
                "grain order",
                "unfilled order",
            }:
                continue
            kind = next(iter(e.changes)) if e.kind == "grain order" else e.kind
            self.counts[kind] += 1
            self.actions.append((e.number, e.at, kind, e.actor))

    def reconcile(self, w: World) -> None:
        assert self.cargo == {
            x.source: x.units
            for x in w.economy.freight
            if x.buyer == self.town + " market" and x.item == "grain"
        }
        assert sum(self.cargo.values()) + self.counts["received"] == self.counts["sent"]
        assert self.outside == w.economy.outside_sold.get("grain", 0)


def scenario(label: str) -> dict[str, object]:
    w = opening()
    town = "Greyhaven"
    shop = town + " market"
    e = w.economy
    merchant = e.markets[town].delegate
    trace = Shipments(town)

    def issue(cmd: Command) -> None:
        play.step(w, cmd, disabled)
        trace.collect(w.events)

    if label != "quiet":
        accounts.consume(w, shop, "grain", e.stock[shop]["grain"] - 390)
        accounts.consume(w, shop, "food", 60)
    if label == "closed":
        clock.block(w, "outside", 20)
        clock.block(w, "road", 20)
    if label == "insolvent":
        accounts.transfer(w, shop, town, "coins", e.cash[shop])
    if label == "no specialist":
        w.civic.imprisoned[merchant] = 15 * DAY
    if label in {"early", "late", "wait", "cancel"}:
        play.enter(w, merchant, "")
        issue(Command(kind="order", text="authorize routines"))
    for day in range(1, 34):
        if label in {"early", "late", "cancel"} and day == (12 if label == "late" else 1):
            issue(Command(kind="action", text="reserve grain"))
        if label == "cancel" and day == 2:
            # This arm cancels *future* orders after one actual shipment.
            # Leave time for the current loading shift, including any warning.
            if (job := w.tasks.get(merchant)) and job.verb == "dispatch":
                while w.at < job.due:
                    issue(Command(kind="wait", text="until finished", until=job.due))
            issue(Command(kind="action", text="reserve cancel"))
        while w.at < day * DAY and (not w.player or w.people[w.player].alive):
            start = w.at
            issue(Command(kind="wait" if w.player else "advance", until=day * DAY))
            if w.at <= start:
                raise RuntimeError("No progress during wait")
        w.check()
        trace.reconcile(w)
        if w.player and not w.people[w.player].alive:
            break
    totals = e.rollups["town:" + town]
    return dict(
        case=label,
        town=town,
        day=w.day,
        orders=trace.counts["signed"],
        supplied=trace.counts["received"],
        freight=trace.counts,
        in_transit=sum(trace.cargo.values()),
        missed=totals.missed,
        drinks=totals.missed_drinks,
        deaths=e.markets[town].casualties,
        actual_meals=totals.eaten,
        market=e.cash[shop],
        actions=trace.actions,
        original_delegate=merchant,
    )


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4, max_tasks_per_child=1) as pool:
        for row in pool.map(
            scenario,
            [
                "quiet",
                "policy",
                "early",
                "late",
                "wait",
                "cancel",
                "closed",
                "insolvent",
                "no specialist",
            ],
        ):
            print(json.dumps(row))
