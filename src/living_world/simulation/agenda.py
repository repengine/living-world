"""Value the other things a person could still do after spending time and effort."""

from dataclasses import dataclass

from ..domain import rations
from ..domain.resources import PACK
from ..domain.state import DAY, H, Invalid, Need, Stop, World
from . import directions, itineraries, needs, prices, timing


@dataclass(frozen=True)
class Purpose:
    name: str
    stop: Stop
    value: int
    earliest: int


@dataclass(frozen=True)
class Loss:
    value: int
    forgone: tuple[str, ...]
    sources: tuple[int, ...] = ()


@dataclass(frozen=True)
class Commitment:
    purpose: str
    site: str
    at: int
    value: int
    source: int

    def reachable(self, w: World, n: str, after: itineraries.Estimate) -> bool:
        if w.at + after.duration > self.at:
            return False
        if self.site == after.site:
            return True
        try:
            itineraries.estimate(
                w, n, [Stop(destination="site:" + self.site)], due=self.at, after=after
            )
        except Invalid:
            return False
        return True


def meetings(w: World, n: str) -> list[Commitment]:
    """Consider heard appointments. An unsolicited delivery cannot command another person's day."""
    p = w.people[n]
    slots: dict[int, Commitment] = {}

    def expect(other: str, item: str, at: int, site: str, value: int, source: int) -> None:
        if (
            w.at <= at < (w.day + 1) * DAY
            and value > 0
            and (at not in slots or (slots[at].value, -slots[at].source) < (value, -source))
        ):
            slots[at] = Commitment(f"meeting {other} about {item}", site, at, value, source)

    for other, due in p.deliveries.items():
        if due.town != p.town or due.at < w.at or other in p.losses:
            continue
        wanted = 0
        if due.item == "food":
            wanted = needs.meal_value(w, n, rations.need(w, n))
        if due.item == "water":
            wanted = needs.need_to_travel(w, n, "drink")
        own = p.requests.get(n)
        if own and due.agreement == own.source and own.pending(w.at):
            # Use the value of the open balance. The promised quantity can still disappoint.
            price = max(1, prices.estimate(w, n, due.item))
            wanted = max(wanted, 5 * price * min(PACK, own.amount))
        tie = p.bonds.get(other)
        trust = tie.trust - tie.resentment if tie else 0
        weight = max(0, min(100, 50 + trust // 2))
        expect(other, due.item, due.at, due.site, wanted * weight // 100, due.source)
    for request in p.requests.values():
        if not request.promised or request.town != p.town or request.person in p.losses:
            continue
        if when := request.appointment(w.at):
            value = p.traits.get("honesty", 50) // 4 + p.traits.get("empathy", 50) // 5
            expect(
                request.person, request.item, when, request.statements[-1].site, value, request.promised
            )
    return [slots[key] for key in sorted(slots)]


class Agenda:
    """One review from personal knowledge. Nothing here binds a time or an item."""

    def __init__(self, w: World, n: str, *, seeking: Need | None = None) -> None:
        self.w = w
        self.actor = n
        directions.learn(w, n)
        self.due = (w.day + 1) * DAY
        self.purposes: list[Purpose] = []
        self.meetings = [
            obligation
            for obligation in meetings(w, n)
            if obligation.reachable(w, n, itineraries.estimate(w, n, []))
        ]
        if seeking != "food" and (food := needs.need_to_travel(w, n, "food")):
            self.purposes.append(
                Purpose(
                    "provisions",
                    Stop(destination="market", seconds=H + timing.MINUTES["eat"] * 60, effort=1),
                    food,
                    w.day * DAY + timing.MEALS[0] * H,
                )
            )
        if seeking != "drink" and (water := needs.need_to_travel(w, n, "drink")):
            hour = next((h for h in timing.DRINKS if h * H >= w.at % DAY), None)
            if hour is not None:
                self.purposes.append(
                    Purpose("drinking water", timing.labor("water", 1), water, w.day * DAY + hour * H)
                )
        self.purposes.sort(key=lambda g: g.earliest)
        if address := w.people[n].home:
            self.purposes.append(
                Purpose("shelter", Stop(destination="home:" + address), needs.home_value(w, n), 0)
            )
        self._quotes: dict[tuple[str, int, int, int], tuple[Purpose, ...]] = {}
        self.before = self._best(itineraries.estimate(w, n, [itineraries.home(w, n)]))

    def _best(self, after: itineraries.Estimate) -> tuple[Purpose, ...]:
        """Keep the most valuable reachable combination, including getting back indoors."""
        key = (after.site, after.duration, after.walking, after.effort)
        if key in self._quotes:
            return self._quotes[key]
        best: tuple[Purpose, ...] = ()
        value = 0
        # A short horizon. At most one collection per need and a final return.
        for mask in range((1 << len(self.purposes)) - 1, 0, -1):
            goals = tuple(g for i, g in enumerate(self.purposes) if mask & (1 << i))
            total = sum(g.value for g in goals)
            if total <= value:
                continue
            trip = after
            try:
                for g in goals:
                    trip = itineraries.estimate(
                        self.w, self.actor, [g.stop], due=self.due, after=trip, earliest=g.earliest
                    )
            except Invalid:
                continue
            best = goals
            value = total
            if len(best) == len(self.purposes):
                break
        self._quotes[key] = best
        return best

    def displaced(self, plan: itineraries.Estimate) -> Loss:
        """An already unreachable errand is no argument for declining this offer."""
        after = self._best(plan)
        cost = sum(g.value for g in self.before) - sum(g.value for g in after)
        missed = [a for a in self.meetings if not a.reachable(self.w, self.actor, plan)]
        forgone = [g.name for g in self.before if g not in after]
        return Loss(
            max(0, cost) + sum(a.value for a in missed),
            (*forgone, *(a.purpose for a in missed)),
            tuple(a.source for a in missed),
        )
