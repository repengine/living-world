"""Value the other things a person could still do after spending time and effort."""

from dataclasses import dataclass

from ..domain.state import DAY, H, Invalid, Need, Stop, World
from . import directions, itineraries, needs, timing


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


class Agenda:
    """One review from personal knowledge. Nothing here binds a time or an item."""

    def __init__(self, w: World, n: str, *, seeking: Need | None = None) -> None:
        self.w = w
        self.actor = n
        directions.learn(w, n)
        self.due = (w.day + 1) * DAY
        self.purposes: list[Purpose] = []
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
        return Loss(max(0, cost), tuple(g.name for g in self.before if g not in after))
