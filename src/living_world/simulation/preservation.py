"""Deterioration belongs to the stock, even in someone's care or reserved for work."""

from ..domain import lots
from ..domain.accounts import increase, inventory, possessed, reservations
from ..domain.presence import witness
from ..domain.state import World
from . import custody, occupation


def waste(w: World, owner: str, item: str, qty: int) -> None:
    """Remove damaged goods once, without reporting a sale or productive consumption."""
    lots.retire(w, item, lots.take(w, owner, item, qty))
    e = w.economy
    increase(e.spoiled, item, qty)
    if owner.endswith(" market") and item == "food":
        e.markets[owner.removesuffix(" market")].food_loss += qty
    if owner in w.society.deposits and owner not in e.occupied:
        custody.clear_empty(w, owner)
    if owner.startswith("load "):
        load = next(candidate for candidate in e.loads.values() if candidate.account == owner)
        load.manifest = possessed(w, owner)


def age(w: World) -> None:
    """Before settlement, release the whole failed reservation. Partial goods keep their dates."""
    day = w.day
    for t in list(reservations(w)):
        if any(
            lots.expired(held, day) for items in t.reserved_dates.values() for held in items.values()
        ):
            occupation.stop(w, t.actor, reason=f"The supplies reserved for {t.verb} spoiled.")
    for owner, items in list(w.economy.dates.items()):
        for item, dates in list(items.items()):
            if not (qty := lots.expired(dates, day)):
                continue
            actor = ""
            evidence = 0
            if owner in w.people:
                actor = owner
            elif owner.startswith("load "):
                actor = next(k for k, carried in w.economy.loads.items() if carried.account == owner)
                evidence = w.economy.loads[actor].source
            if actor:
                w.emit(
                    actor,
                    "spoilage",
                    f"{qty} {item} spoiled while carried.",
                    audience=[actor] if witness(w, actor, w.people[actor].town) else [],
                    causes=[evidence],
                    changes={item: -qty},
                )
            waste(w, owner, item, qty)


def decay(w: World, owner: str, capacity: int) -> None:
    """Ordinary storage losses accelerate beyond the covered space."""
    stores = inventory(w, owner)
    for item, rule in w.economy.storage.items():
        qty = stores.get(item, 0)
        if not qty or w.day % rule.period:
            continue
        limit = capacity * rule.capacity // rule.divisor
        loss = min(qty, max(0, qty - limit) // 3 + min(qty, limit) // rule.rate)
        if loss:
            waste(w, owner, item, loss)
