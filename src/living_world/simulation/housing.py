"""Invitation authority, actual capacity and the end of a lodging agreement."""

from ..domain.invariants import related
from ..domain.presence import ADULT, capable_adult, present, together
from ..domain.resources import Asset, Home
from ..domain.state import Invalid, World
from ..domain.ties import Lodging
from ..domain.ways import Move, Party
from . import needs
from .biography import milestone


def residents(w: World, home: str) -> int:
    return sum(1 for p in w.people.values() if p.home == home and p.alive and not p.away)


def adult(w: World, n: str, *, continuing: bool = False) -> bool:
    return (
        n in w.people
        and capable_adult(w, w.people[n].town, n)
        and (continuing or w.people[n].labor > 0)
        and n not in w.tasks
    )


def vacant(w: World, home: str, guests: list[str]) -> bool:
    """A resident or a named reservation counts once, including during the approach."""
    house = w.economy.homes[home]
    if (roof := w.economy.assets.get(home + " roof")) and not roof.condition:
        return False
    held = {k for k, p in w.people.items() if p.home == home and p.alive}
    for k, offer in w.society.lodging.items():
        if offer.home == home and offer.consent and not offer.declined and offer.expires > w.day:
            held.update([k, *offer.companions])
    for task in w.tasks.values():
        move = task.move
        if move and move.home == home and move.kind in {"title", "return", "ward"}:
            held.add(move.guest)
    return len(held.union(guests)) <= house.capacity


def room(w: World, h: Lodging, guests: list[str], *, returning: bool = False) -> bool:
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
        and (not h.site or h.site == home.site)
        and h.host in {home.owner, home.delegate}
        and (p.home == h.home or p.former_home == h.home)
        and vacant(w, h.home, guests)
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


def build(w: World, label: str, n: str) -> None:
    if w.edition != "E2":
        return
    e = w.economy
    home = e.homes[label]
    rank = w.people[n].skills.get("build", 0)
    life = 30 + rank * 5
    e.assets[label + " roof"] = Asset(
        town=home.town,
        owner=home.owner,
        tool="roof",
        maker=n,
        quality=rank,
        original=life,
        condition=12 + sum(map(ord, label)) % (life - 11),
    )


def register(w: World, n: str, town: str, home: str) -> None:
    p = w.people[n]
    e = w.economy
    if home and home not in e.homes:
        e.homes[home] = Home(town=town, site=p.site, delegate=n, owner=n)
        e.cash[home + " pantry"] = 0
        e.stock[home + " pantry"] = {}
        build(w, home, n)
    e.pledge.setdefault(n, p.traits.get("independence", 50) < 90)
    e.donate.setdefault(n, p.traits.get("empathy", 50) + p.traits.get("loyalty", 50) >= 65)
    e.extra_shift.setdefault(n, p.traits.get("diligence", 50) + p.traits.get("empathy", 50) >= 68)
    e.cultivate.setdefault(n, p.traits.get("diligence", 50) + p.traits.get("ambition", 50) >= 55)
    if not p.claim_order:
        e.sequence += 1
        p.claim_order = e.sequence
    e.enrollment[n] = w.day


def admission(w: World, guardian: str, guest: str) -> Move:
    """A legal guardian may offer a bed directly only where entitled to do so."""
    p = w.people[guardian]
    q = w.people.get(guest)
    h = w.economy.homes.get(p.home)
    if (
        not q
        or q.age >= ADULT
        or q.guardian != guardian
        or not adult(w, guardian)
        or guest == w.player
        or not together(w, guardian, guest)
        or guest in w.tasks
        or guest in w.suspended
        or guest in w.civic.imprisoned
        or not h
        or h.town != p.town
        or q.home == p.home
        or guardian not in {h.owner, h.delegate}
        or not vacant(w, p.home, [guest])
    ):
        raise Invalid("A present guardian and a right to a vacant place are required.")
    return Move(
        kind="ward", guest=guest, host=guardian, home=p.home, town=h.town, site=h.site, continuing=True
    )


def change_home(w: World, n: str, home: str, *, cause: int = 0) -> None:
    p = w.people[n]
    old = p.home
    address = w.economy.homes.get(home)
    if (
        not present(w, n, p.town, p.site)
        or address
        and ((address.town, address.site) != (p.town, p.site) or not vacant(w, home, [n]))
    ):
        raise Invalid("Reach the available residence first.")
    p.former_home, p.former_town = old, w.economy.homes[old].town if old in w.economy.homes else p.town
    prior = w.economy.homes.get(old)
    p.former_host = prior.delegate if prior else ""
    p.household_since = w.day
    p.home = home
    p.seeking_home = ""
    register(w, n, p.town, home)
    w.society.journeys += 1
    p.formation = milestone(
        w, n, "settled", f"{n} moved from {old} to {home} in {p.town}.", causes=[cause, p.formation]
    )
