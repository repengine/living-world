"""Portable loads and physical access to an inter-settlement crossing."""

from ..domain.presence import at_service
from ..domain.state import H, Invalid, World

PACK = 12


def packed(w: World, n: str) -> bool:
    """A single pack and a meal are required to cross the pass or leave the region."""
    items = w.people[n].inventory
    load = sum(items.values()) + sum(
        x.holder == n and not x.installed for x in w.workshop.pieces.values()
    )
    return bool(n not in w.economy.loads and items.get("food") and load <= PACK)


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
    if not packed(w, n):
        raise Invalid(f"Pack a meal and no more than {PACK} units before leaving.")
    if departure and not at_service(w, n, "crossing"):
        raise Invalid("Reach the road entrance before setting out.")
