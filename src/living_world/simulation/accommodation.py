"""The places a roof protects, residents' claims and other named reservations."""

from ..domain.making import Piece
from ..domain.presence import at_home, present
from ..domain.state import World
from . import households


def covering(w: World, home: str) -> Piece | None:
    return next((x for x in w.workshop.pieces.values() if x.installed == home and x.condition), None)


def dry(w: World, home: str) -> bool:
    roof = w.economy.assets.get(home + " roof")
    return not roof or bool(roof.condition or covering(w, home))


def places(w: World, home: str) -> int:
    return w.economy.homes[home].beds if dry(w, home) else 0


def reserved(w: World, home: str) -> set[str]:
    """A resident or a named reservation counts once, including on approach."""
    held = set(households.members(w, home))
    held.update(k for k, s in w.society.stays.items() if s.home == home and s.until > w.at)
    for guest, offer in w.society.lodging.items():
        if offer.home == home and offer.consent and not offer.declined and offer.expires > w.day:
            held.update([guest, *offer.companions])
    for task in w.tasks.values():
        if task.verb == "lodge" and task.item == home:
            held.add(task.actor)
        move = task.move
        if move and move.home == home and move.kind in {"title", "return", "ward"}:
            held.add(move.guest)
    return held


def vacant(w: World, home: str, guests: list[str]) -> bool:
    return len(reserved(w, home).union(guests)) <= places(w, home)


def assigned(w: World, home: str) -> list[str]:
    """Resolve a loss of places in order of tenancy, then the ordinary claim order."""
    residents = households.members(w, home)
    residents.sort(key=lambda k: (w.people[k].household_since, w.people[k].claim_order))
    guests = sorted(
        (s.admitted, w.people[k].claim_order, k)
        for k, s in w.society.stays.items()
        if s.home == home and s.until > w.at and k not in residents
    )
    return (residents + [k for _, _, k in guests])[: places(w, home)]


def bed(w: World, n: str, claims: dict[str, list[str]] | None = None) -> str:
    home = here(w, n)
    if not home:
        return ""
    if claims is None:
        claims = {}
    if home not in claims:
        claims[home] = assigned(w, home)
    if n in claims[home]:
        return home
    return ""


def directory(w: World) -> dict[str, str]:
    """Published correspondence addresses. These say nothing about vacancy."""
    return {h.offer.host: h.town for h in w.economy.homes.values() if h.offer}


def named(w: World, town: str, subject: str) -> str:
    """Resolve a building by its proper name or an unambiguous public sign."""
    choices = [
        name
        for name, h in w.economy.homes.items()
        if h.town == town and subject and subject.casefold() in {name.casefold(), h.sign.casefold()}
    ]
    return choices[0] if len(choices) == 1 else ""


def here(w: World, n: str) -> str:
    stay = w.society.stays.get(n)
    if stay and stay.until > w.at:
        h = w.economy.homes[stay.home]
        if h.site == stay.site and present(w, n, h.town, h.site):
            return stay.home
    return at_home(w, n)


def free(w: World, home: str) -> int:
    return max(0, places(w, home) - len(reserved(w, home)))
