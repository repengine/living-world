"""Whether to seek an invitation from a particular correspondent."""

from dataclasses import dataclass

from ..domain.presence import at_service, crossing_time, together
from ..domain.state import H, Invalid, Task, World
from . import directions, housing, itineraries, journeys, lodging, postage
from .proposals import Submit


@dataclass(frozen=True)
class Prospect:
    host: str
    town: str
    known: int
    relief: int
    postage: int
    setback: int

    @property
    def value(self) -> int:
        return self.known + self.relief - self.postage - self.setback


def _expectation(w: World, n: str, k: str) -> Prospect:
    p = w.people[n]
    town = postage.address(w, n, k)
    bond = p.bonds.get(k)
    familiar = p.reputation.get(k, 0) + (bond.trust - bond.resentment if bond else 0)
    if k in p.contacts or k in p.known_children or k in p.parents:
        familiar += 10
    charge = 0 if together(w, n, k) else postage.fee(answer=True)
    # A shortage here can favor searching elsewhere. After a crossing the
    # same experience says little about conditions at the destination.
    pressure = p.hunger * 3 + p.thirst * 6 + int(p.arrears > 0) * 4
    away = town != p.town
    leaving = away and w.economy.homes[p.home].town == p.town
    relief = pressure if leaving else 0
    travel = crossing_time(w, p.town) // H if away else 0
    # A reply can cease to block contact while it still makes another
    # approach more promising. A new observation can reverse that.
    previous = p.lodging_retry.get(k)
    setback = max(0, 10 - (w.day - previous)) if previous is not None else 0
    chart = p.directions.get(town)
    if chart and any(
        room.offer.host == k and room.places and room.source > p.lodging_evidence.get(k, 0)
        for room in chart.rooms.values()
    ):
        setback = 0
    return Prospect(k, town, familiar, relief - travel, charge, setback)


def _attempt(w: World, n: str, option: Prospect, count: int, *, submit: Submit) -> bool:
    p = w.people[n]
    k = option.host
    source = w.emit(
        n,
        "housing decision",
        f"{n} will ask {k} about a place in {option.town}. "
        + (
            "I want to try another settlement after the shortages here."
            if option.relief > 0
            else "I know someone there."
            if option.known > 0
            else "I can reach this address."
        ),
        choice=k,
        audience=[n],
        causes=[p.about_move, p.last_appeal, p.lodging_evidence.get(k, 0), p.formation],
        changes={
            "known": option.known,
            "recent setback": option.setback,
            "relief after travel": option.relief,
            "postage": option.postage,
            "candidates": count,
        },
    )
    task = Task(actor=n, verb="shelter", target=k, cause=source, decision=source)
    if not option.postage or at_service(w, n, "post"):
        submit(w, task)
        return True
    stop = journeys.destination(w, task)
    stops = [stop]
    if w.economy.homes[p.home].town == p.town:
        stops.append(itineraries.home(w, n))
    why = journeys.consider(
        w,
        n,
        f"ask {k} for lodging",
        stops,
        value=12 + option.value + 4 * p.hunger + 6 * p.thirst,
        decision=source,
        reason=f"Postage with a return costs {option.postage}.",
        submit=submit,
    )
    if why and why != "chose to stay":
        housing.contact_failed(w, n, k, w.serial)
        return False
    return True


def inquire(w: World, n: str, *, submit: Submit) -> None:
    p = w.people[n]
    directions.learn(w, n)
    options = [_expectation(w, n, k) for k in lodging.hosts(w, n) if p.lodging_retry.get(k, 0) <= w.day]
    closed = w.blocked.get("road", 0)
    if closed > w.day and any(o.town != p.town for o in options):
        if p.route_notice != closed:
            p.about_move = w.emit(
                n,
                "route unavailable",
                f"{n} cannot send a lodging request across the closed pass.",
                causes=[p.about_move, p.last_appeal],
            )
            p.route_notice = closed
        options = [o for o in options if o.town == p.town]
    else:
        p.route_notice = 0
    affordable = [x for x in options if p.coins >= x.postage]
    for option in sorted(affordable, key=lambda o: -o.value):
        try:
            if _attempt(w, n, option, len(affordable), submit=submit):
                return
        except Invalid as exc:
            k = option.host
            report = w.emit(
                n, "contact unavailable", f"{n} could not reach {k}. {exc}", causes=[p.about_move]
            )
            housing.contact_failed(w, n, k, report)
    p.about_move = w.emit(
        n,
        "no lodging",
        f"{n} has no reachable invitation at present.",
        causes=[p.last_appeal, p.formation, p.about_move, w.economy.injury.get(n, 0)],
        changes={"unaffordable": len(options) - len(affordable)},
    )
    p.next_move = min(
        [w.day + (1 if options else 14), *[x for x in [closed, *p.lodging_retry.values()] if x > w.day]]
    )
