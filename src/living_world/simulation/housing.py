"""Invitation authority, actual capacity and the end of a lodging agreement."""

from ..domain.invariants import ADULT, related
from ..domain.state import World
from ..domain.ties import Lodging
from ..domain.ways import Party
from . import needs


def residents(w: World, home: str) -> int:
    return sum(1 for p in w.people.values() if p.home == home and p.alive and not p.away)


def adult(w: World, n: str, *, continuing: bool = False) -> bool:
    return (
        n in w.people
        and w.people[n].alive
        and not w.people[n].away
        and w.people[n].age >= ADULT
        and n not in w.travel
        and n not in w.civic.imprisoned
        and w.people[n].health > 15
        and (continuing or w.people[n].labor > 0)
        and n not in w.tasks
    )


def room(w: World, h: Lodging, size: int = 1, *, returning: bool = False) -> bool:
    p = w.people[h.host]
    home = w.economy.homes.get(h.home)
    return bool(
        home
        and p.alive
        and not p.away
        and h.host not in w.travel
        and h.host not in w.civic.imprisoned
        and (p.town == h.town or returning and p.former_home == h.home)
        and h.town == home.town
        and h.host in {home.owner, home.delegate}
        and (p.home == h.home or p.former_home == h.home)
        and (not (roof := w.economy.assets.get(h.home + " roof")) or roof.condition > 0)
        and residents(w, h.home) + size <= home.capacity
    )


def accepts(w: World, k: str, n: str, *, continuing: bool = False) -> bool:
    q = w.people[k]
    b = q.bonds.get(n)
    regard = q.reputation.get(n, 0) + (b.trust - b.resentment if b else 0)
    concern = q.traits.get("empathy", 50) + q.customs.get("care", 50) // 3
    kinship = 20 if related(w, k, n) or q.partner == n else 0

    pressure = (
        q.thirst * 12 + q.hunger * 6 + max(0, needs.requirement(w, k) - q.inventory.get("food", 0)) * 4
    )
    return bool(
        adult(w, k, continuing=continuing)
        and k != w.player
        and regard + concern + kinship >= 60 + pressure
    )


def close(w: World, n: str, h: Lodging) -> None:
    w.society.lodging.pop(n, None)
    p = w.people[h.guardian or n]
    p.next_move = w.day + (1 if h.declined or not h.moving else 5)
    if not h.moving:
        p.lodging_retry[h.host] = w.day + (7 if h.obstacle == "declined" else 2)
        p.lodging_evidence[h.host] = h.consent if not h.due and h.consent else h.source
    p.about_move = h.consent if not h.due and h.consent else h.source
    if p.focus:
        p.focus.next_review = w.day


def release(w: World, party: Party) -> None:
    """End only the agreement that underwrote this attempt."""
    terms = party.invitation
    if not terms:
        return
    for n in party.guests:
        w.people[n].seeking_home = ""
        h = w.society.lodging.get(n)
        if h and h.moving and h.consent == terms.consent.get(n):
            close(w, n, h)
