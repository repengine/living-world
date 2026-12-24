"""Age follows goods. Booking, carrying or moving stock cannot make it fresh again."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid
from .calendar import DAY
from .resources import Dates, StockDates

if TYPE_CHECKING:
    from .state import World


def inventory(w: World, owner: str) -> dict[str, int]:
    if owner in w.people:
        return w.people[owner].inventory
    if owner in w.economy.stock:
        return w.economy.stock[owner]
    raise Invalid(f"No store for {owner}")


def marked(w: World, item: str) -> bool:
    rule = w.economy.storage.get(item)
    return bool(rule and rule.lifetime)


def date(w: World, owner: str, item: str, units: int, dates: Dates | None = None) -> None:
    if not marked(w, item) or not units:
        return
    if dates is None:
        days = w.economy.storage[item].lifetime
        assert days
        dates = {w.day + days + 1: units}
    if sum(dates.values()) != units or min(dates.values()) <= 0:
        raise Invalid("The dates do not match the stock.")
    row = w.economy.dates.setdefault(owner, {}).setdefault(item, {})
    for due, qty in dates.items():
        row[due] = row.get(due, 0) + qty


def founding(w: World) -> None:
    """Initial stocks have no older batches in the founding register."""
    for owner in (*w.people, *w.economy.stock):
        for item, units in inventory(w, owner).items():
            date(w, owner, item, units)


def put(w: World, owner: str, item: str, units: int, dates: Dates | None = None) -> None:
    store = inventory(w, owner)
    date(w, owner, item, units, dates)
    store[item] = store.get(item, 0) + units


def take(w: World, owner: str, item: str, units: int) -> Dates:
    """Work uses its own held portions first. Other withdrawals use the oldest stock."""
    store = inventory(w, owner)
    if units <= 0 or units > store.get(item, 0):
        raise Invalid(f"Insufficient {item}")
    if not marked(w, item):
        store[item] -= units
        return {}
    stock = w.economy.dates.get(owner, {})
    row = stock.get(item, {})
    if sum(row.values()) != store[item]:
        raise Invalid("Lost the dates of the goods.")
    # A completed activity first receives its reservations back for revalidation.
    # A different batch could have arrived while the original stock was held.
    priority = w.issuing.get(owner, {}).get(item, {})
    moved: Dates = {}
    left = units
    for group in (priority, row):
        for due in sorted(group):
            qty = min(left, group[due])
            if not qty:
                continue
            moved[due] = moved.get(due, 0) + qty
            left -= qty
            row[due] -= qty
            if not row[due]:
                del row[due]
            if group is priority:
                priority[due] -= qty
            if not left:
                break
        if not left:
            break
    store[item] -= units
    if not row:
        del stock[item]
    if not stock:
        del w.economy.dates[owner]
    return moved


def expired(dates: Dates, day: int) -> int:
    return sum(units for due, units in dates.items() if due <= day)


def check(
    w: World, goods: dict[str, dict[str, int]], dates: StockDates, *, issued: int | None = None
) -> None:
    latest = w.day if issued is None else issued // DAY
    for owner, rows in dates.items():
        if owner not in goods or not rows:
            raise Invalid("No store for the dated goods.")
        for item, row in rows.items():
            if (
                not marked(w, item)
                or not row
                or min(row) <= 0
                or min(row.values()) <= 0
                or sum(row.values()) != goods[owner].get(item, 0)
                or max(row) > latest + 1 + (w.economy.storage[item].lifetime or 0)
            ):
                raise Invalid("Invalid dated stock.")
    for owner, items in goods.items():
        if any(
            units and marked(w, item) and item not in dates.get(owner, {})
            for item, units in items.items()
        ):
            raise Invalid("Missing dates for perishable stock.")


def verify(w: World) -> None:
    if w.issuing:
        raise Invalid("Publish after the transaction has settled.")
    goods = {n: p.inventory for n, p in w.people.items()} | w.economy.stock
    check(w, goods, w.economy.dates)
    for lot in w.economy.freight:
        if lot.dates or marked(w, lot.item):
            check(
                w,
                {lot.sender: {lot.item: lot.units}},
                {lot.sender: {lot.item: lot.dates}},
                issued=lot.sent,
            )
