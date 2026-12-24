"""Weigh an observed place to sleep against staying put. Never inspect a distant bed."""

from dataclasses import dataclass

from ..domain import rations
from ..domain.presence import capable_adult
from ..domain.recovery import SleepSearch
from ..domain.state import H, Invalid, Stop, Task, World
from ..domain.ways import RoomReport
from . import accommodation, attendance, directions, itineraries, journeys, needs, prices, stays
from .proposals import Submit


@dataclass(frozen=True)
class Place:
    destination: str
    location: str
    value: int
    cost: int
    walk: int
    hours: int
    source: int
    notice: RoomReport | None

    @property
    def net(self) -> int:
        return self.value - self.cost


def _weigh(
    w: World, n: str, search: SleepSearch, label: str, notice: RoomReport | None, source: int
) -> Place | None:
    key = "home:" + label
    if key in search.tried:
        return None
    p = w.people[n]
    try:
        route = itineraries.estimate(w, n, [Stop(destination=key)], due=search.before)
    except Invalid:
        return None
    if not notice and route.site == p.site:
        # Already at this address but without a bed.
        search.tried.append(key)
        return None
    charge = 0
    delay = 0
    if notice:
        if notice.places == 0 and (notice.site == p.site or notice.at >= search.started):
            search.tried.append(key)
            return None
        k = notice.offer.host
        price = notice.offer.fee
        spare = p.coins - rations.need(w, n) * max(1, prices.estimate(w, n, "food"))
        if k == n or price > spare or not attendance.welcomes(w, n, k):
            return None
        # Compare the fraction of discretionary money spent with an hour of sound sleep.
        charge = (price * 6 + spare - 1) // spare
        delay = attendance.HANDOFF
    available = search.before - w.at
    hours = min(search.hours, (available - route.duration - delay) // H)
    if hours <= 0:
        return None
    rough = min(search.hours, available // H)
    # A dry floor protects the sleeper. An uncovered house adds a reason to leave.
    uncovered = not (here := accommodation.here(w, n)) or not accommodation.dry(w, here)
    cold = w.weather[p.town] == "frost" and not p.clothing.condition
    gain = (3 if cold else 6) * hours - 3 * rough
    if uncovered:
        gain += needs.home_value(w, n)
    return Place(key, route.site, gain - charge, route.cost, route.walking, hours, source, notice)


def choices(w: World, n: str, search: SleepSearch) -> list[Place]:
    p = w.people[n]
    chart = directions.learn(w, n)
    if chart.paths[p.site].directory:
        search.consulted = True
    homes = {p.home: chart.sources.get("home:" + p.home, 0)}
    if paid := w.society.stays.get(n):
        homes[paid.home] = paid.source
    places = []
    for name, src in homes.items():
        if "home:" + name in chart.destinations and (place := _weigh(w, n, search, name, None, src)):
            places.append(place)
    for name, report in chart.rooms.items():
        if name not in homes and (place := _weigh(w, n, search, name, report, report.source)):
            places.append(place)
    return sorted(places, key=lambda q: (-q.net, q.walk, q.destination))


def _directory(w: World, n: str, search: SleepSearch) -> Place | None:
    if search.consulted:
        return None
    search.consulted = True
    site = directions.directory(w, n)
    if not site:
        return None
    key = "site:" + site
    try:
        trip = itineraries.estimate(w, n, [Stop(destination=key, seconds=H)], due=search.before)
    except Invalid:
        return None
    return Place(key, site, needs.home_value(w, n), trip.cost, trip.walking, 0, 0, None)


def _admit(w: World, n: str, search: SleepSearch, option: Place, why: int, *, submit: Submit) -> bool:
    label = option.destination.removeprefix("home:")
    notice = option.notice
    if not notice:
        return False
    if n in w.society.stays:
        # Release only after a conscious decision. A new offer can still fail.
        submit(w, Task(actor=n, verb="check out", decision=why))
    booking = stays.booking(n, label, notice)
    visit = Stop(destination=option.destination, review="shelter", sleep=search)
    result = journeys.embark(
        w,
        n,
        f"take a bed at {label}",
        [journeys.destination(w, booking), visit],
        decision=why,
        due=search.before,
        submit=submit,
    )
    return result.result is None


def seek(w: World, n: str, search: SleepSearch, source: int, *, submit: Submit) -> int | None:
    """Return the last reason to rest here, or leave a live search on the clock."""
    p = w.people[n]
    if (
        n == w.player
        or w.weather[p.town] not in {"frost", "rain", "storm"}
        or not capable_adult(w, p.town, n)
        or accommodation.bed(w, n)
    ):
        return source
    while True:
        ignored = len(search.tried)
        options = choices(w, n, search)
        for key in search.tried[ignored:]:
            name = key.removeprefix("home:")
            seen = p.directions[p.town].rooms.get(name)
            if seen and p.site == seen.site and seen.places == 0:
                reason = "the roof let rain in" if not seen.dry else "no bed remained"
                source = w.emit(
                    n,
                    "no lodging",
                    f"{n} saw that {reason} at {name}.",
                    causes=[source, seen.source],
                    audience=[n],
                )
        best = options[0] if options else _directory(w, n, search)
        if not best or best.net <= 0:
            return w.emit(
                n,
                "shelter review",
                f"{n} preferred to sleep here."
                if options
                else f"{n} knew of no other affordable place in reach before the next duty.",
                audience=[n],
                causes=[source, *[c.source for c in options]],
                choice="stay" if options else "",
                changes={"other places": len(options)},
            )
        fee = best.notice.offer.fee if best.notice else 0
        purpose = (
            f"look for a room notice at {best.location}"
            if not best.hours
            else f"seek shelter at {best.destination.removeprefix('home:')}"
        )
        why = w.emit(
            n,
            "shelter review",
            f"{n} considered leaving to {purpose}.",
            changes={
                "other places": len(options),
                "hours": best.hours,
                "walk": best.walk,
                "price": fee,
                "value": best.value,
                "burden": best.cost,
            },
            audience=[n],
            causes=[source, best.source, *[q.source for q in options]],
            until=search.before,
        )
        if best.walk:
            visit = Stop(
                destination=best.destination,
                review="shelter",
                sleep=search,
                seconds=best.hours * H + (attendance.HANDOFF if best.notice else 0),
            )
            refusal = journeys.consider(
                w,
                n,
                purpose,
                [visit],
                value=best.value,
                decision=why,
                due=search.before,
                reason="I could sleep under cover."
                if best.hours
                else "The notices may tell me where to go.",
                seek=False,
                submit=submit,
            )
            if not refusal:
                return None
        elif _admit(w, n, search, best, why, submit=submit):
            return None
        # A failed handoff, inaccessible route or refusal changes the alternatives now.
        search.tried.append(best.destination)
        source = w.serial
