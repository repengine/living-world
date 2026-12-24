"""The spatial boundary shared by perception, access and physical work."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import World


def walking(w: World, n: str) -> bool:
    # The origin remains the fallback if the walk fails. It is not the
    # walker's physical address while they are between places.
    task = w.tasks.get(n)
    return bool(task and task.verb == "move")


def present(w: World, n: str, town: str, site: str = "") -> bool:
    """An absent resident cannot be reached through their nominal address."""
    p = w.people.get(n)
    return bool(
        p
        and p.alive
        and not p.away
        and n not in w.travel
        and not walking(w, n)
        and p.town == town
        and (not site or site == p.site)
    )


def together(w: World, n: str, k: str) -> bool:
    p = w.people.get(n)
    return bool(p and n != k and present(w, n, p.town) and present(w, k, p.town, p.site))


def at_service(w: World, n: str, service: str) -> bool:
    """Use a named service point in the current settlement, never a nominal home town."""
    p = w.people[n]
    site = w.services.get(p.town, {}).get(service)
    return bool(site and present(w, n, p.town, site))


def at_home(w: World, n: str) -> str:
    p = w.people[n]
    h = w.economy.homes.get(p.home)
    return p.home if h and present(w, n, h.town, h.site) else ""
