"""Portable loads and physical access to an inter-settlement crossing."""

from ..domain.presence import at_service
from ..domain.resources import PACK
from ..domain.state import Crossing, H, Invalid, Task, World
from . import needs, outcomes


def portable(w: World, n: str, extra: int = 0) -> bool:
    """A person must carry the entire load, including any newly collected goods."""
    items = w.people[n].inventory
    goods = sum(items.values())
    pieces = sum(x.holder == n and not x.installed for x in w.workshop.pieces.values())
    equipment = sum(a.owner == n and a.carried for a in w.economy.assets.values())
    load = goods + pieces + equipment
    return n not in w.economy.loads and 0 <= extra <= PACK - load


def packed(w: World, n: str) -> bool:
    return bool(w.people[n].inventory.get("food") and portable(w, n))


def require_pack(w: World, n: str) -> None:
    if not packed(w, n):
        raise Invalid(f"Pack a meal and no more than {PACK} units including carried tools and objects.")


def duration(w: World, n: str) -> int:
    return (6 + 2 * int(w.weather[w.people[n].town] in {"rain", "storm", "frost"})) * H


def check(w: World, n: str, town: str, *, departure: bool = True) -> None:
    p = w.people[n]
    if (
        n in w.travel
        or n in w.tasks
        or town not in w.towns
        or town == p.town
        or departure
        and w.blocked.get("road", 0) > w.day
    ):
        raise Invalid("Choose a reachable destination across the pass.")
    if not p.alive or p.away or n in w.civic.imprisoned:
        raise Invalid("You cannot travel now.")
    require_pack(w, n)
    if departure and not at_service(w, n, "crossing"):
        raise Invalid("Reach the road entrance before setting out.")


def refreshment(w: World, leg: Crossing, *, after: str = "") -> Task | None:
    """A rest stop fits inside the pass time. Only personal, packed stores come along."""
    n = leg.actor
    e = w.economy
    if not after and not needs.assisted(w, n) and e.eaten.get(n, 0) < 4:
        return Task(actor=n, verb="eat", item="food", cause=leg.cause)
    if after != "drink" and not e.drink_credit.get(n) and e.jar.get(n, 0):
        return Task(actor=n, verb="drink", item="water", cause=leg.cause)
    return None


def close(w: World, n: str, *, loss: int = 0) -> Task:
    """End the same accepted crossing after arrival, reversal or death."""
    t = w.travel[n]
    p = w.people[n]
    if loss:
        if p.alive or not 0 < loss <= w.serial:
            raise Invalid("The traveler is still alive.")
    elif w.at != t.due or not p.alive:
        raise Invalid("The traveler is not due yet.")
    if t.stopover:
        raise Invalid("A stop is still in progress.")
    dest = t.destination
    del w.travel[n]
    first = len(w.events)
    if loss:
        w.emit(
            n, "interrupted journey", f"{n} never reached {dest}.", audience=[], causes=[t.cause, loss]
        )
    elif t.interrupted:
        w.emit(n, "returned", f"{n} reaches {p.town} again.", causes=[t.cause, t.interrupted])
    else:
        p.town = dest
        for asset in w.economy.assets.values():
            if asset.carried and asset.owner == n:
                asset.town = dest
        p.site = w.services[dest]["crossing"]
        w.emit(n, "arrived", f"{n} reaches {dest}.", public=True, causes=[t.cause])
    interrupted = bool(loss or t.interrupted)
    outcomes.receipt(w, t, first, not interrupted, interrupted=interrupted)

    if interrupted and t.journey:
        outcomes.conclude(w, n, "The crossing was interrupted.", w.serial, cancelled=True)
    return t
