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
            raise Invalid("The work needs local access to its site, people and materials.")
