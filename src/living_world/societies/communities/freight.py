"""Committed paid lots travel on the same routes as shortages, storms and tolls."""

from __future__ import annotations

from .accounts import cash, increase, inventory, transfer
from .resources import Cargo
from .state import DAY, Invalid, World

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


def post(w: World, town: str, population: int) -> None:
    e = w.economy
    m = e.markets[town]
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
    }
    for k, base in BASE.items():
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
    m.unfilled = {}


def closed(w: World, route: str, item: str) -> bool:
    return max(w.blocked.get(item, 0), w.blocked.get(route, 0)) > w.day


def load(w: World, route: str) -> int:
    return w.economy.route_load.get(route, 0) if w.day == w.economy.route_day else 0


def dispatch(
    w: World,
    agent: str,
    seller: str,
    buyer: str,
    town: str,
    item: str,
    units: int,
    price: int,
    *,
    order: int = 0,
) -> bool:
    e = w.economy
    route = "outside" if "outside" in {seller, buyer} else "road"
    lane = town + " " + route
    chart = e.land[town]
    capacity = (chart.capacity if route == "outside" else 36) - load(w, lane)
    tariff = w.civic.toll.get(town, 0)
    sending = inventory(w, seller)
    if (
        seller == buyer
        or item not in BASE
        or closed(w, route, item)
        or not 0 < units <= min(capacity, sending.get(item, 0))
        or price <= 0
        or cash(w, buyer) < price + tariff
        or buyer == "outside"
        and e.demand.get(item, 0) < units
    ):
        return False
    if e.route_day != w.day:
        e.route_day = w.day
        e.route_load.clear()
    duration = chart.travel_days if route == "outside" else 1
    if w.weather[town] == "storm":
        duration += 2
    transfer(w, buyer, seller, "coins", price)
    if tariff:
        transfer(w, buyer, town, "coins", tariff)
    sending[item] -= units
    if buyer == "outside":
        e.demand[item] -= units
    if seller == "outside":
        increase(e.outside_sold, item, units)
    increase(e.route_load, lane, units)
    increase(e.routes, route + " " + item, units)
    if route == "outside":
        increase(e.outside_routes, town, units)
    source = w.emit(
        agent,
        "dispatch",
        f"{seller} sent {units} {item} to {buyer} by {route}. Expected in {duration} days.",
        changes={"units": units, "price": price, "toll": tariff, "days": duration},
        causes=[order],
        public=bool(order),
        town=town,
    )
    e.freight.append(
        Cargo(
            sender=seller,
            buyer=buyer,
            route=route,
            agent=agent,
            item=item,
            units=units,
            paid=price,
            due=w.day + duration,
            sent=w.day,
            source=source,
        )
    )
    return True


def receive(w: World) -> None:
    e = w.economy
    pending = []
    for lot in e.freight:
        if lot.due > w.day:
            pending.append(lot)
            continue
        if lot.item in {"food", "fish"} and w.day - lot.sent > 4:
            increase(e.spoiled, lot.item, lot.units)
            w.emit(
                lot.agent,
                "cargo spoiled",
                f"The {lot.item} consignment for {lot.buyer} spoiled en route.",
                causes=[lot.source],
                changes={lot.item: -lot.units},
            )
        elif closed(w, lot.route, lot.item):
            pending.append(lot)
            if lot.due == w.day:
                w.emit(
                    lot.agent,
                    "cargo held",
                    f"The {lot.item} shipment cannot pass.",
                    causes=[lot.source],
                )
        else:
            increase(inventory(w, lot.buyer), lot.item, lot.units)
            increase(e.deliveries, lot.item, lot.units)
            audience = [lot.agent]
            if lot.buyer in w.people:
                audience.append(lot.buyer)
            if lot.buyer.endswith(" market"):
                delegate = e.markets[lot.buyer.removesuffix(" market")].delegate
                if delegate:
                    audience.append(delegate)
            w.emit(
                lot.agent,
                "delivery",
                f"{lot.buyer} received {lot.units} {lot.item}.",
                audience=audience,
                causes=[lot.source],
                changes={lot.item: lot.units},
            )
    e.freight = pending


def authorized(w: World, town: str) -> str:
    n = w.economy.markets[town].delegate
    p = w.people.get(n)
    if p and p.alive and not p.away and p.age >= 18 and p.town == town:
        return n
    eligible = [
        q
        for q in w.people.values()
        if q.alive and not q.away and q.age >= 18 and q.town == town and q.name != w.player
    ]
    if not eligible:
        return ""
    agent = min(
        eligible, key=lambda q: (-q.skills.get("trade", 0), -q.traits.get("honesty", 50), q.name)
    )
    w.economy.markets[town].delegate = agent.name
    w.emit(
        agent.name,
        "market succession",
        f"{agent.name} takes over the signed supply orders.",
        town=town,
        public=True,
    )
    return agent.name


def grain_target(w: World, town: str) -> int:
    # Four measures of cereal for each portion in the local daily market target.
    return w.economy.markets[town].needs.get("food", 0) * 4


def commission(w: World, n: str, enabled: bool, source: int = 0) -> None:
    p = w.people[n]
    town = p.town
    if (
        w.economy.markets[town].delegate != n
        or not p.alive
        or p.away
        or n in w.travel
        or n in w.civic.imprisoned
    ):
        raise Invalid("Only the local merchant can sign a market order. Try ‘petition grain’.")
    key = "grain " + town
    previous = w.civic.service.get(key, 0)
    if bool(previous) == enabled:
        raise Invalid("This order is already in that state.")
    expiry = w.day + 30
    text = (
        "authorizes up to 30 daily grain purchases from the market purse"
        if enabled
        else "cancels future grain purchases"
    )
    event = w.emit(
        n,
        "grain order",
        f"{n} {text} in {town}.",
        public=True,
        causes=[previous, source],
        until=expiry * DAY if enabled else 0,
    )
    if enabled:
        w.civic.service[key] = event
        w.civic.service["expiry " + key] = expiry
        w.signatures[key] = n
    else:
        _clear(w, key)


def _clear(w: World, key: str) -> None:
    del w.civic.service[key], w.civic.service["expiry " + key], w.signatures[key]


def draw_grain(w: World, town: str) -> None:
    """A signed instruction buys only the shortfall. Existing lots stay in transit."""
    key = "grain " + town
    source = w.civic.service.get(key)
    if not source:
        return
    n = w.signatures[key]
    e = w.economy
    p = w.people[n]
    if (
        w.day > w.civic.service["expiry " + key]
        or not p.alive
        or p.town != town
        or p.away
        or e.markets[town].delegate != n
    ):
        w.emit(
            n,
            "grain order",
            f"The grain order in {town} has lapsed.",
            public=True,
            audience=[],
            town=town,
            causes=[source],
        )
        _clear(w, key)
        return
    if n in w.civic.imprisoned or n in w.travel:
        return
    buyer = town + " market"
    pending = sum(lot.units for lot in e.freight if lot.buyer == buyer and lot.item == "grain")
    need = grain_target(w, town) - e.stock[buyer]["grain"] - pending
    if need <= 0:
        return
    capacity = e.land[town].capacity - load(w, town + " outside")
    available = max(0, cash(w, buyer) - w.civic.toll.get(town, 0))
    qty = min(need, capacity, e.stock["outside"]["grain"], available * 3 // BASE["grain"])
    if not dispatch(
        w, n, "outside", buyer, town, "grain", qty, import_price("grain", qty), order=source
    ):
        w.emit(
            n,
            "unfilled order",
            "No affordable grain shipment could be arranged today.",
            town=town,
            public=True,
            causes=[source],
        )


def import_price(item: str, qty: int) -> int:
    return max(1, (qty * BASE[item] + 2) // 3)


def orders(w: World, town: str) -> None:
    """Sell a surplus or replenish reserves on the merchant's four-day dispatch cycle."""
    e = w.economy
    n = authorized(w, town)
    if not n or n in w.travel or n == w.player or not e.pledge.get(n, False):
        return
    key = town + " market"
    stocks = e.stock[key]
    # Road carriers move only a local surplus when someone across the road needs it.
    for destination in w.towns:
        if destination == town:
            continue
        remote = destination + " market"
        # A town with a larger cereal reserve can cover a seasonal shortfall.
        local_need = e.markets[town].needs["food"]
        distant_need = e.markets[destination].needs["food"]
        surplus = stocks["grain"] - local_need * 48
        gap = distant_need * 35 - e.stock[remote]["grain"]
        if min(surplus, gap) > 0 and (
            cash(w, remote) > 250 or e.stock[remote]["grain"] < distant_need * 10
        ):
            units = min(36, surplus, gap, cash(w, remote))
            dispatch(w, n, key, remote, town, "grain", units, units)
        for item, reserve in STAPLES.items():
            pending = sum(x.units for x in e.freight if x.buyer == remote and x.item == item)
            qty = min(
                36 - load(w, town + " road"),
                stocks[item] - reserve,
                reserve - e.stock[remote][item] - pending,
            )
            if qty > 0 and (cash(w, remote) > 180 or not e.stock[remote][item]):
                dispatch(w, n, key, remote, town, item, qty, max(1, qty * BASE[item] // 2))
    # The outside source can be exhausted. Its purchasing orders also have lifetime caps.
    goods = e.stock["outside"]
    capacity = e.land[town].capacity
    for item, reserve in STAPLES.items():
        pending = sum(x.units for x in e.freight if x.buyer == key and x.item == item)
        qty = min(capacity - load(w, town + " outside"), reserve - stocks[item] - pending, goods[item])
        if (
            qty > 0
            and stocks[item] + pending < reserve * 2 // 3
            and (cash(w, key) > 180 or not stocks[item])
        ):
            dispatch(w, n, "outside", key, town, item, qty, import_price(item, qty))
    for item, bid in BIDS.items():
        keep = e.markets[town].needs["food"] * 74 if item == "grain" else e.markets[town].needs[item]
        qty = min(capacity - load(w, town + " outside"), stocks.get(item, 0) - keep, e.demand[item])
        if qty > 0:
            dispatch(w, n, key, "outside", town, item, qty, qty * bid)


def ship(w: World, n: str, target: str, item: str, units: int) -> None:
    p = w.people[n]
    if target == "outside":
        buyer = target
        bid = BIDS.get(item, 0)
    elif target in w.towns and target != p.town:
        buyer = target + " market"
        bid = w.economy.markets[target].bids.get(item, 0)
    else:
        raise Invalid("Select another market or outside")
    if not dispatch(w, n, n, buyer, p.town, item, units, bid * units):
        raise Invalid("No affordable route or cargo capacity")
    p.labor -= 1
