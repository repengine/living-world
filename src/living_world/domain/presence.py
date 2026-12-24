"""The spatial boundary shared by perception, access and physical work."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import World


def present(w: World, n: str, town: str, site: str = "") -> bool:
    """An absent resident cannot be reached through their nominal address."""
    p = w.people.get(n)
    return bool(
        p
        and p.alive
        and not p.away
        and n not in w.travel
        and p.town == town
        and (not site or site == p.site)
    )


def together(w: World, n: str, k: str) -> bool:
    p = w.people.get(n)
    return bool(p and n != k and present(w, n, p.town) and present(w, k, p.town, p.site))
