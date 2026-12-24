"""The places a roof protects, residents' claims and other named reservations."""

from ..domain.making import Piece
from ..domain.presence import at_home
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
    for guest, offer in w.society.lodging.items():
        if offer.home == home and offer.consent and not offer.declined and offer.expires > w.day:
            held.update([guest, *offer.companions])
    for task in w.tasks.values():
        move = task.move
        if move and move.home == home and move.kind in {"title", "return", "ward"}:
            held.add(move.guest)
    return held


def vacant(w: World, home: str, guests: list[str]) -> bool:
    return len(reserved(w, home).union(guests)) <= places(w, home)


def resident_beds(w: World, home: str) -> list[str]:
    """Resolve a loss of places in order of tenancy, then the ordinary claim order."""
    residents = households.members(w, home)
    residents.sort(key=lambda k: (w.people[k].household_since, w.people[k].claim_order))
    return residents[: places(w, home)]


def bed(w: World, n: str, claims: dict[str, list[str]] | None = None) -> str:
    home = at_home(w, n)
    if not home:
        return ""
    if claims is None:
        claims = {}
    if home not in claims:
        claims[home] = resident_beds(w, home)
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
