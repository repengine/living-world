"""Age follows goods. Booking, carrying or moving stock cannot make it fresh again."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import DAY, Invalid, Record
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


def quantities(dates: Dates) -> dict[int, int]:
    return {due: sum(batch.values()) for due, batch in dates.items()}


def _valid(w: World, dates: Dates, units: int) -> bool:
    return (
        bool(dates)
        and min(dates) > 0
        and all(
            batch and min(batch.values()) > 0 and min(batch) >= 0 and max(batch) <= w.serial
            for batch in dates.values()
        )
        and sum(quantities(dates).values()) == units
    )


def _add(day: dict[int, int], source: int, units: int) -> None:
    day[source] = day.get(source, 0) + units


def _remove(day: dict[int, int], source: int, units: int) -> None:
    if day.get(source, 0) < units:
        raise Invalid("Missing the specified batch.")
    day[source] -= units
    if not day[source]:
        del day[source]


def date(w: World, owner: str, item: str, units: int, dates: Dates | None = None) -> Dates:
    if not marked(w, item) or not units:
        return {}
    if dates is None:
        days = w.economy.storage[item].lifetime
        assert days
        dates = {w.day + days + 1: {0: units}}
    if not _valid(w, dates, units):
        raise Invalid("The dates do not match the stock.")
    row = w.economy.dates.setdefault(owner, {}).setdefault(item, {})
    for due, batch in dates.items():
        target = row.setdefault(due, {})
        for source, qty in batch.items():
            _add(target, source, qty)
    return dates


def founding(w: World) -> None:
    """Initial stocks have no older batches in the founding register."""
    for owner in (*w.people, *w.economy.stock):
        for item, units in inventory(w, owner).items():
            date(w, owner, item, units)


@dataclass(frozen=True)
class Flow:
    """Exactly the units transferred or spent, before a receipt has been issued."""

    store: str
    item: str
    dates: Dates


class Use(Record):
    """A link to an earlier receipt. An empty destination records consumption."""

    store: str
    item: str
    expires: int
    source: int
    units: int


def record(w: World, flows: Iterable[Flow | None], receipt: int) -> list[Use]:
    """Relabel only the goods that arrived. Preserve their original expiry."""
    result = []
    for flow in flows:
        if not flow:
            continue
        for due, batch in sorted(flow.dates.items()):
            for source, amount in sorted(batch.items()):
                if source >= receipt or amount <= 0:
                    raise Invalid("A supply must precede its use.")
                if flow.store:
                    day = w.economy.dates[flow.store][flow.item][due]
                    _remove(day, source, amount)
                    _add(day, receipt, amount)
                result.append(
                    Use(store=flow.store, item=flow.item, expires=due, source=source, units=amount)
                )
    return result


def put(w: World, owner: str, item: str, units: int, dates: Dates | None = None) -> Flow | None:
    store = inventory(w, owner)
    received = date(w, owner, item, units, dates)
    store[item] = store.get(item, 0) + units
    return Flow(owner, item, received) if received else None


def identified(w: World, owner: str, item: str, receipt: int) -> Dates:
    return {
        due: {receipt: batch[receipt]}
        for due, batch in w.economy.dates.get(owner, {}).get(item, {}).items()
        if receipt in batch
    }


def take(w: World, owner: str, item: str, units: int, *, receipt: int = 0) -> Dates:
    """A booked batch precedes other stock, then use the oldest and earliest received."""
    store = inventory(w, owner)
    if units <= 0 or units > store.get(item, 0):
        raise Invalid(f"Insufficient {item}")
    if not marked(w, item):
        store[item] -= units
        return {}
    stock = w.economy.dates.get(owner, {})
    row = stock.get(item, {})
    if not _valid(w, row, store[item]):
        raise Invalid("Lost the dates of the goods.")
    # A different batch can arrive while the original is reserved, even on the same day.
    if receipt:
        priority = identified(w, owner, item, receipt)
        if sum(quantities(priority).values()) < units:
            raise Invalid("The specified supply is no longer here.")
    else:
        priority = w.issuing.get(owner, {}).get(item, {})
    moved: Dates = {}
    left = units
    for group in (priority, row):
        for due in sorted(group):
            for source in sorted(group[due]):
                qty = min(left, group[due][source])
                _add(moved.setdefault(due, {}), source, qty)
                _remove(row[due], source, qty)
                if group is priority:
                    _remove(priority[due], source, qty)
                left -= qty
                if not left:
                    break
            if not row[due]:
                del row[due]
            if group is priority and not priority[due]:
                del priority[due]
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
    return sum(sum(batch.values()) for due, batch in dates.items() if due <= day)


def check(
    w: World,
    goods: dict[str, dict[str, int]],
    dates: StockDates,
    booked: Counter[tuple[int, str, int]],
    *,
    issued: int | None = None,
) -> None:
    latest = w.day if issued is None else issued // DAY
    for owner, rows in dates.items():
        if owner not in goods or not rows:
            raise Invalid("No store for the dated goods.")
        for item, row in rows.items():
            if (
                not marked(w, item)
                or not _valid(w, row, goods[owner].get(item, 0))
                or max(row) > latest + 1 + (w.economy.storage[item].lifetime or 0)
            ):
                raise Invalid("Invalid dated stock.")
            for due, batch in row.items():
                for source, qty in batch.items():
                    if source and (event := w.current_event(source)):
                        issued_qty = sum(
                            line.units
                            for line in event.stock
                            if line.store and line.expires == due and line.item == item
                        )
                        booked[source, item, due] += qty
                        if booked[source, item, due] > issued_qty:
                            raise Invalid("The receipt cannot account for these dated goods.")
    for owner, items in goods.items():
        if any(
            units and marked(w, item) and item not in dates.get(owner, {})
            for item, units in items.items()
        ):
            raise Invalid("Missing dates for perishable stock.")


def verify(w: World, holds: Iterable[tuple[dict[str, dict[str, int]], StockDates]]) -> None:
    if w.issuing:
        raise Invalid("Publish after the transaction has settled.")
    goods = {n: p.inventory for n, p in w.people.items()} | w.economy.stock
    booked: Counter[tuple[int, str, int]] = Counter()
    check(w, goods, w.economy.dates, booked)
    for reserved, dates in holds:
        check(w, reserved, dates, booked)
    for lot in w.economy.freight:
        if lot.dates or marked(w, lot.item):
            check(
                w,
                {lot.sender: {lot.item: lot.units}},
                {lot.sender: {lot.item: lot.dates}},
                booked,
                issued=lot.sent,
            )
