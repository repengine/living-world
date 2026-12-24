"""The spatial boundary shared by perception, access and physical work."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid
from .calendar import H

ADULT = 18

if TYPE_CHECKING:
    from .resources import Asset
    from .state import Appeal, Person, World


def asleep(w: World, n: str) -> bool:
    task = w.tasks.get(n)
    return bool(task and task.rest)


def walking(w: World, n: str) -> bool:
    # The origin remains the fallback if the walk fails. It is not the
    # walker's physical address while they are between places.
    task = w.tasks.get(n)
    return bool(task and task.walking)


def can_address(w: World, n: str, k: str) -> bool:
    """A nearby listener can hear an approach without promising to engage."""
    return (
        n != k
        and witness(w, n)
        and witness(w, k, w.people[n].town, w.people[n].site)
        and k not in w.civic.imprisoned
    )


def can_answer(w: World, a: Appeal, n: str) -> bool:
    return (
        n in a.witnesses
        and w.people[n].town == a.town
        and n not in w.civic.imprisoned
        and can_address(w, n, a.person)
    )


def check_pair(w: World, n: str, k: str) -> None:
    if not can_address(w, n, k):
        raise Invalid("The other person is unavailable here.")


def free_listener(w: World, n: str, k: str) -> bool:
    """Beginning an exchange also needs the listener's time."""
    return can_address(w, n, k) and k not in w.tasks


def in_town(w: World, n: str, town: str) -> bool:
    """A local walk stays within the town. Crossing the pass leaves it."""
    p = w.people.get(n)
    return bool(p and p.alive and not p.away and n not in w.travel and p.town == town)


def present(w: World, n: str, town: str, site: str = "") -> bool:
    """An absent resident cannot be reached through their nominal address."""
    return in_town(w, n, town) and not walking(w, n) and (not site or w.people[n].site == site)


def witness(w: World, n: str, town: str = "", site: str = "") -> bool:
    """Being at a place is necessary but insufficient for inspecting it or responding."""
    p = w.people.get(n)
    return bool(p and present(w, n, town or p.town, site) and not asleep(w, n))


def capable_adult(w: World, town: str, n: str) -> bool:
    p = w.people.get(n)
    return bool(
        p and present(w, n, town) and p.age >= ADULT and n not in w.civic.imprisoned and p.health > 15
    )


def together(w: World, n: str, k: str) -> bool:
    p = w.people.get(n)
    return bool(p and n != k and present(w, n, p.town) and present(w, k, p.town, p.site))


def tool_here(w: World, n: str, asset: Asset) -> bool:
    """A right to equipment is independent of being able to handle it."""
    if not witness(w, n) or not asset.original or asset.tool == "roof" or asset.depot:
        return False
    if asset.site:
        return present(w, n, asset.town, asset.site)
    return present(w, n, asset.town) and (asset.owner == n or together(w, n, asset.owner))


def at_service(w: World, n: str, service: str) -> bool:
    """Use a named service point in the current settlement, never a nominal home town."""
    p = w.people[n]
    site = w.services.get(p.town, {}).get(service)
    return bool(site and witness(w, n, p.town, site))


def at_home(w: World, n: str) -> str:
    p = w.people[n]
    h = w.economy.homes.get(p.home)
    return p.home if h and present(w, n, h.town, h.site) else ""


def enough_effort(p: Person, seconds: int, work: int = 0) -> bool:
    """Walking accumulates across stops. Immediate transactions can need no exertion."""
    return (not (seconds or work) or p.health > 15) and (p.on_foot + seconds) // H + work <= p.labor


def can_work(w: World, n: str) -> bool:
    p = w.people[n]
    return (
        p.alive
        and not p.away
        and p.age >= 12
        and p.health > 15
        and p.labor > 0
        and n not in w.tasks
        and n not in w.travel
        and n not in w.civic.imprisoned
    )


def crossing_time(w: World, town: str) -> int:
    """Time on foot from one settlement to the next, including a courier."""
    return (6 + 2 * int(w.weather[town] in {"rain", "storm", "frost"})) * H
