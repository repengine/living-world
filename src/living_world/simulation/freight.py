"""Committed paid lots travel on the same routes as shortages, storms and tolls."""

from __future__ import annotations

from ..domain.presence import at_service, capable_adult
from ..domain.state import DAY, H, Invalid, Task, World
from . import custody
from .proposals import Submit

BASE = {
    "food": 1,
    "grain": 1,
    "flour": 2,
    "fish": 2,
    "fuel": 1,
    "wood": 1,
    "ore": 2,
    "parts": 3,
    "scrap": 1,
    "boards": 3,
    "cloth": 4,
    "wool": 2,
}
STAPLES = {"flour": 150, "parts": 14, "fuel": 36, "grain": 360}
BIDS = {"grain": 1, "fish": 2, "wool": 2, "boards": 3, "cloth": 4, "parts": 3}


TRADE_PERIOD = 4


def customary(w: World) -> dict[str, int]:
    return BASE | {item: spec.price for item, spec in w.economy.implements.items()}


def post(w: World, town: str, population: int) -> None:
    e = w.economy
    m = e.markets[town]
    m.production = [x for x in m.production if x.at // DAY >= w.day - TRADE_PERIOD]
    m.issues = {day: goods for day, goods in m.issues.items() if day >= w.day - TRADE_PERIOD}
    stock = e.stock[town + " market"]
    m.needs = {
        "food": max(6, population * 4),
        "fish": 24,
        "wood": 16,
        "wool": 8,
        "ore": 8,
        "boards": 6,
        "cloth": 6,
        "scrap": 4,
        **STAPLES,
        **{item: max(1, spec.market) for item, spec in e.implements.items()},
    }
    for k, base in customary(w).items():
        reserve = m.needs[k]
        opening = stock.get(k, 0)
        misses = m.unfilled.get(k, 0)
        pressure = int(opening < reserve // 4 or misses > population // 3) + int(
            opening == 0 and misses > population
        )
        glut = int(opening > reserve * 3 and base > 1)
        m.prices[k] = max(1, base + pressure - glut + min(2, w.civic.issued // 600))
        m.bids[k] = max(1, m.prices[k] - 1)
    m.last = m.traded
    m.traded = {}
    m.unmet = m.unfilled
    m.unfilled = {}


def closed(w: World, route: str, item: str = "") -> bool:
    return max(w.blocked.get(item, 0), w.blocked.get(route, 0)) > w.day


ROAD_CAPACITY = 36


def trading_routes(w: World, town: str) -> bool:
    """Published closures and local transport links are known before reading the books."""
    coastal = w.economy.land[town].capacity > 0 and not closed(w, "outside")
    inland = len(w.towns) > 1 and not closed(w, "road")
    return coastal or inland


def load(w: World, route: str, day: int | None = None) -> int:
    """Pending loads claim space on the day the carrier will actually leave."""
    when = w.day if day is None else day
    in_transit = w.economy.route_load.get(route, 0) if when == w.economy.route_day else 0
    return in_transit + sum(
        lot.units
        for task in w.tasks.values()
        if task.due // DAY == when
        for lot in task.loads
        if task.town + " " + lot.route == route
    )


def space(w: World, town: str, route: str, departure: int) -> int:
    """Public unclaimed carrying capacity for that route on the day it will be used."""
    capacity = w.economy.land[town].capacity if route == "outside" else ROAD_CAPACITY
    return max(0, capacity - load(w, town + " " + route, departure))


def private_space(w: World, town: str) -> int:
    """One person can load one private consignment in an hour."""
    return min(ROAD_CAPACITY, space(w, town, "outside", (w.at + H) // DAY))


def promised(w: World, buyer: str, item: str) -> int:
    return sum(
        lot.units
        for t in w.tasks.values()
        for lot in t.loads
        if lot.buyer == buyer and lot.item == item
    )


def authorized(w: World, town: str) -> str:
    n = w.economy.markets[town].delegate
    return n if capable_adult(w, town, n) and at_service(w, n, "market") else ""


def grain_target(w: World, town: str) -> int:
    # Four measures of cereal for each portion in the local daily market target.
    return w.economy.markets[town].needs.get("food", 0) * 4


def commission(w: World, n: str, enabled: bool, source: int = 0) -> None:
    p = w.people[n]
    town = p.town
    if (
        w.economy.markets[town].delegate != n
        or not capable_adult(w, town, n)
        or not at_service(w, n, "market")
    ):
        raise Invalid("Only the local merchant can sign a market order. Try ‘petition grain’.")
    key = "grain " + town
    previous = w.civic.service.get(key, 0)
    if bool(previous) == enabled:
        raise Invalid("This order is already in that state.")
    expiry = w.day + 30
    text = (
        "authorizes up to 30 daily grain purchases from the market purse, including travel and one hour at the landing per 36 units"
        if enabled
        else "cancels future grain purchases"
    )
    event = w.emit(
        n,
        "grain order",
        f"{n} {text} in {town}.",
        changes={"signed" if enabled else "cancelled": 1},
        public=True,
        causes=[previous, source],
        until=expiry * DAY if enabled else 0,
    )
    if enabled:
        w.economy.markets[town].standing_loads = 0
        w.civic.service[key] = event
        w.civic.service["expiry " + key] = expiry
        w.signatures[key] = n
    else:
        _clear(w, key)


def _clear(w: World, key: str) -> None:
    del w.civic.service[key], w.civic.service["expiry " + key], w.signatures[key]


def standing(w: World, town: str) -> int:
    """Close lapsed authority even if its signatory is nowhere near the shop."""
    key = "grain " + town
    source = w.civic.service.get(key)
    if not source:
        return 0
    n = w.signatures[key]
    e = w.economy
    p = w.people[n]
    if (
        w.day > w.civic.service["expiry " + key]
        or e.markets[town].standing_loads >= 30
        or not p.alive
        or p.town != town
        or p.away
        or e.markets[town].delegate != n
    ):
        w.emit(
            n,
            "grain order",
            f"The grain order in {town} has lapsed.",
            changes={"lapsed": 1},
            public=True,
            audience=[],
            town=town,
            causes=[source],
        )
        _clear(w, key)
        return 0
    return source


def draw_grain(w: World, town: str, *, submit: Submit) -> None:
    """A signed instruction buys only the shortfall. Existing lots stay in transit."""
    source = standing(w, town)
    if not source:
        return
    n = w.signatures["grain " + town]
    e = w.economy
    if not capable_adult(w, town, n):
        w.emit(
            n,
            "unfilled order",
            "The signatory is unavailable.",
            town=town,
            public=True,
            causes=[source],
        )
        return
    buyer = town + " market"
    if e.markets[town].last_loading == w.day or grain_target(w, town) <= e.stock[buyer][
        "grain"
    ] + expected(w, town, "grain"):
        return

    try:
        submit(
            w,
            Task(actor=n, verb="dispatch", item="grain", agreement=source, cause=source, routine=True),
        )
    except Invalid as exc:
        w.emit(n, "unfilled order", str(exc), town=town, public=True, causes=[source])


def import_price(item: str, qty: int) -> int:
    return max(1, (qty * BASE[item] + 2) // 3)


def orders(w: World, town: str, *, submit: Submit) -> None:

    n = authorized(w, town)
    if not n or not active(w, town) or n in w.tasks or n in w.suspended:
        return
    try:
        submit(
            w,
            Task(actor=n, verb="dispatch", routine=True, cause=w.economy.markets[town].mandate_source),
        )
    except Invalid as exc:
        w.emit(n, "unfilled order", str(exc), audience=[n])


def active(w: World, town: str) -> bool:
    return mandated(w, town) and capable_adult(w, town, w.economy.markets[town].delegate)


def mandated(w: World, town: str) -> bool:
    """The charter can survive temporary absence. It does not put anyone on site."""
    market = w.economy.markets[town]
    n = market.delegate
    return (
        bool(n)
        and not market.suspended
        and (
            n != w.player
            or (
                market.mandate_author == n
                and market.mandate_source > 0
                and w.signatures.get("trade " + town) == n
            )
        )
    )


def handover(w: World, town: str, delegate: str, source: int) -> None:
    m = w.economy.markets[town]
    if delegate and not capable_adult(w, town, delegate):
        raise Invalid("The delegate must be present and able to serve.")
    if w.civic.service.get("grain " + town):
        w.emit(
            m.delegate,
            "grain order",
            f"The outgoing mandate in {town} ended. Paid cargo remains in transit.",
            changes={"cancelled": 1},
            public=True,
            town=town,
            causes=[source, w.civic.service["grain " + town]],
        )
        _clear(w, "grain " + town)
    w.signatures.pop("meal offer " + town, None)
    m.meal_offer = 0
    w.signatures.pop("trade " + town, None)
    m.delegate = delegate
    m.mandate_author = delegate
    m.mandate_source = source
    m.suspended = not delegate
    m.quote_day = -1
    m.quoted_demand.clear()
    m.quoted_surplus.clear()


def mandate(w: World, n: str, enabled: bool) -> None:
    town = w.people[n].town
    m = w.economy.markets[town]
    if m.delegate != n or not capable_adult(w, town, n) or not at_service(w, n, "market"):
        raise Invalid("Only the serving merchant may set the purchasing mandate.")
    text = (
        "authorizes four-day purchases and sales within current offers, including travel and one hour at the landing per 36 units"
        if enabled
        else "suspends routine trade"
    )
    m.mandate_source = w.emit(
        n, "market mandate", f"{n} {text} in {town}.", public=True, causes=[m.mandate_source]
    )
    m.suspended = not enabled
    m.mandate_author = n
    w.signatures["trade " + town] = n if enabled else ""
    publish(w, town)


def incoming(w: World, town: str, item: str) -> int:
    return sum(
        lot.units for lot in w.economy.freight if lot.buyer == town + " market" and lot.item == item
    )


def expected(w: World, town: str, item: str) -> int:
    """Includes pending reservations. Incoming alone is the quantity actually in transit."""
    return (
        incoming(w, town, item) + promised(w, town + " market", item) + custody.awaiting(w, town, item)
    )


def reserve_floor(w: World, town: str) -> int:
    """Use the expected harvest and a conservative one grain per resident-day."""
    m = w.economy.markets[town]
    people = max(1, m.needs["food"] // 4)
    until = (182 - w.day % 365) % 365
    uncertainty = 7 + w.people[m.delegate].traits.get("independence", 50) // 10 if m.delegate else 17
    return people * (until + uncertainty)


def forecast_use(w: World, town: str, item: str) -> int:
    """Allow for local use at the last trading period's rate until a replacement could arrive.

    Quotes precede loading by a day. A decision at the landing has to last until
    the following round plus transit. No unreceived cargo is counted as stock.
    """
    elapsed = min(TRADE_PERIOD, w.day)
    if not elapsed:
        return 0
    issues = w.economy.markets[town].issues
    spent = sum(issues.get(day, {}).get(item, 0) for day in range(w.day - elapsed, w.day))
    horizon = TRADE_PERIOD + w.economy.land[town].travel_days
    return (spent * horizon + elapsed - 1) // elapsed


def surplus(w: World, town: str, item: str, *, carried: int = 0) -> int:
    """One stock and one local reserve across every destination and transport route."""
    keep = w.economy.markets[town].needs[item] + forecast_use(w, town, item)
    if item == "grain":
        keep = max(keep, grain_target(w, town), reserve_floor(w, town))
    return max(0, w.economy.stock[town + " market"].get(item, 0) + carried - keep)


def publish(w: World, town: str) -> None:
    m = w.economy.markets[town]
    m.quoted_demand.clear()
    m.quoted_surplus.clear()
    m.quote_day = w.day
    m.quote_expiry = w.day + TRADE_PERIOD
    if not active(w, town) or not authorized(w, town):
        return
    if not m.mandate_author:
        m.mandate_author = m.delegate
    stock = w.economy.stock[town + " market"]
    for item, floor in STAPLES.items():
        target = grain_target(w, town) if item == "grain" else floor
        need = max(0, target - stock[item] - expected(w, town, item))
        m.quoted_demand[item] = min(ROAD_CAPACITY, need)
        m.quoted_surplus[item] = min(ROAD_CAPACITY, surplus(w, town, item))


def willing(w: World, town: str) -> bool:
    e = w.economy
    n = e.markets[town].delegate
    shop = town + " market"
    return (
        n != w.player
        and capable_adult(w, town, n)
        and not closed(w, "outside", "grain")
        and e.cash[shop] > w.civic.toll.get(town, 0)
        and e.stock[shop]["grain"] + expected(w, town, "grain") < grain_target(w, town)
    )


def purchase(w: World, chair: str, source: int, *, submit: Submit) -> None:

    submit(w, Task(actor=chair, verb="purchase", item="grain", agreement=source, cause=source))
