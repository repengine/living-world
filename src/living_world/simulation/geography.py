"""Physical destinations of services, people, stock, tools and raw material.

An address describes a requirement. It does not imply that someone knows
about it, can get there or has authority to use what is there.
"""

from __future__ import annotations

from collections.abc import Iterator

from ..domain.accounts import claims
from ..domain.presence import present
from ..domain.resources import Batch
from ..domain.state import Invalid, Task, World
from . import hiring_desk

FILINGS = {
    "nominate",
    "petition",
    "challenge",
    "denounce",
    "support",
    "oppose",
    "audit",
    "mint",
    "retire",
    "divert",
    "resign",
}


ADDRESSED = {
    "visit",
    "gather",
    "partner",
    "family",
    "project",
    "pledge",
    "adopt",
    "gossip",
    "separate",
    "deny",
    "accuse",
    "correct",
    "will",
    "forgive",
    "ask about harm",
}

CONSIGNMENTS = {"order", "purchase", "ship", "dispatch"}
EXCHANGES = {"give", "aid", "barter", "hire", "teach", "lend", "repay"}

BOOKS = {"market books", "sales", "sales slips"}


def venue(w: World, t: Task) -> str:
    """The place a method requires. Resolving its address is a separate question.

    The same requirement constrains the walk, reservation and effect.
    A conditional visit to another person requires a last sighting before
    travel and the usual participation checks at the encounter.
    """
    verb = t.verb
    if verb in hiring_desk.BUSINESS:
        return hiring_desk.venue(w, t)
    if verb == "inspect" and t.item in w.civic.archives:
        return "council"
    if verb == "travel":
        return "crossing"
    if verb == "leave" or verb in CONSIGNMENTS:
        return "landing"
    if t.move and t.move.kind == "request":
        return "post" if t.move.posted else "person:" + t.move.host
    if verb in {"write", "intercept"}:
        return "post"
    if verb == "reserve":
        return (
            "council"
            if t.item in {"water", "abolish", "staff", "freeze staff", "relief", "freeze relief"}
            else "market"
        )
    if verb == "petition" and t.item == "supply":
        return "market"
    if verb in FILINGS or verb in {"tax", "toll"}:
        return "council"
    if (
        verb in {"buy", "sell", "redeem", "swap", "donate", "pack", "claim", "quote"}
        or verb == "inspect"
        and t.item in BOOKS
    ):
        return "market"
    if verb in {"store", "retrieve"}:
        return "home:" + w.people[t.actor].home
    if verb in {"lodge", "list rooms"}:
        return "home:" + t.item
    if verb in {"prospect", "build", "repair"} and t.item in {"well", "cistern"}:
        return "water"
    if verb == "repair":
        if t.materials == "market":
            return "market"
        if t.item == "roof":
            return "home:" + w.people[t.actor].home
        if t.item.endswith(" roof"):
            return "home:" + t.item.removesuffix(" roof")
        if t.item == "clothes":
            if t.target and t.actor != t.target:
                return "person:" + t.target
            return "site:" + w.people[t.actor].site
    if verb == "migrate":
        return "home:" + t.item if t.item else "rooms"
    if verb in {"carry", "fetch"} and not t.target and t.proof != "jar":
        return "water"
    if (
        verb in ADDRESSED
        or verb in EXCHANGES
        or verb in {"care", "supervise", "fulfill", "speak", "study"}
    ):
        return "person:" + t.target if t.target else ""
    return ""


def address(w: World, town: str, key: str) -> str:
    """Resolve a public service or physical object in the current setting."""
    e = w.economy
    kind, _, subject = key.partition(":")
    if kind == "source":
        pool = e.land[town].resources.get(subject)
        return (pool.location or w.services[town].get(pool.service, "")) if pool else ""
    if kind == "field":
        field = e.fields.get(subject)
        return field.site if field and field.town == town else ""
    if kind == "equipment":
        asset = e.assets.get(subject)
        return asset.site if asset and asset.town == town else ""
    if kind == "home":
        house = e.homes.get(subject)
        return house.site if house and house.town == town else ""
    if kind == "site":
        return subject if subject in w.ways[town] else ""
    if kind == "person":
        return w.people[subject].site if present(w, subject, town) else ""
    return w.services[town].get(key, "")


def store(w: World, town: str, owner: str) -> str:
    """A ledger balance does not put physical goods in someone's hands."""
    if owner in w.people:
        return "person:" + owner
    if owner.startswith("load "):
        return next(
            ("person:" + k for k, load in w.economy.loads.items() if load.account == owner), "elsewhere"
        )
    if owner in {town + " market", town + " seed"}:
        return "market"
    if owner.endswith(" pantry"):
        return "home:" + owner.removesuffix(" pantry")
    if held := w.society.deposits.get(owner):
        return "site:" + held.site if town == held.town else "elsewhere"
    return ""


def facilities(w: World, b: Batch) -> Iterator[str]:
    """Identify fixed dependencies from the actual method, regardless of employer."""
    if b.plot:
        yield "field:" + b.plot
    if b.station and (tool := w.economy.assets.get(b.station)) and tool.site:
        yield "equipment:" + b.station
    workplace = "work:" + b.skill
    if workplace in w.services[b.town]:
        yield workplace
    for key in (*b.requires, *b.raw):
        if key != "water" or not b.carried_water:
            yield "source:" + key


def requirements(w: World, t: Task) -> Iterator[str]:
    if required := venue(w, t):
        yield required
    if t.batch:
        yield from facilities(w, t.batch)
    for key in t.locks:
        if (asset := w.economy.assets.get(key)) and asset.site:
            yield "equipment:" + key
    if t.batch and t.batch.container:
        yield store(w, t.town, t.batch.container)
    if t.water and t.water.draw:
        yield "water"
    for owner, goods in claims(t).items():
        if owner == t.actor or not goods or goods.keys() <= {"coins"}:
            continue
        if ref := store(w, t.town, owner):
            yield ref


def at_workplace(w: World, b: Batch) -> bool:
    if not present(w, b.worker, b.town):
        return False
    site = w.people[b.worker].site
    return all(address(w, b.town, key) == site for key in facilities(w, b))


def check(w: World, t: Task) -> None:
    """Called before reservation, on resumption and before any effect."""
    for key in requirements(w, t):
        site = address(w, t.town, key)
        if not site or not present(w, t.actor, t.town, site):
            if key in w.services[t.town] and ":" not in key:
                place = "sorting desk" if key == "post" else key
                raise Invalid(f"The {place} is out of reach.")
            raise Invalid("The work needs local access to its site, people and materials.")
