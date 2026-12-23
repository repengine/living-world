"""Committed paid lots travel on the same routes as shortages, storms and tolls."""

from __future__ import annotations

from ..domain.accounts import cash, increase, inventory, transfer
from ..domain.resources import Cargo
from ..domain.state import DAY, Invalid, Movement, World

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
    m.unmet = m.unfilled
    m.unfilled = {}
    if w.day % 4 == 0:
        publish(w, town)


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
    payer: str = "",
) -> bool:
    e = w.economy
    route = "outside" if "outside" in {seller, buyer} else "road"
    lane = town + " " + route
    chart = e.land[town]
    capacity = (chart.capacity if route == "outside" else 36) - load(w, lane)
    tariff = 0 if payer == town else w.civic.toll.get(town, 0)
    sending = inventory(w, seller)
    payer = payer or buyer
    if (
        seller == buyer
        or item not in BASE
        or closed(w, route, item)
        or not 0 < units <= min(capacity, sending.get(item, 0))
        or price <= 0
        or cash(w, payer) < price + tariff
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
    transfer(w, payer, seller, "coins", price)
    if tariff:
        transfer(w, payer, town, "coins", tariff)
    sending[item] -= units
    if buyer == "outside":
        e.demand[item] -= units
    if seller == "outside":
        increase(e.outside_sold, item, units)
    increase(e.route_load, lane, units)
    increase(e.routes, route + " " + item, units)
    if route == "outside":
        increase(e.outside_routes, town, units)
    destination = buyer.removesuffix(" market") if buyer.endswith(" market") else town
    source = w.emit(
        agent,
        "dispatch",
        f"{seller} sent {units} {item} to {buyer} by {route}. Expected in {duration} days.",
        changes={"units": units, "price": price, "toll": tariff, "days": duration},
        movement=Movement(
            sender=seller,
            recipient=buyer,
            payer=payer,
            item=item,
            amount=units,
            destination=destination,
        ),
        causes=[order],
        public=bool(order) or payer == town,
        town=town,
    )
    from ..domain.state import timestamp

    for viewer in w.events[-1].audience:
        if (
            viewer in {agent, buyer, seller}
            or viewer == e.markets[town].delegate
            and buyer == town + " market"
        ):
            w.people[viewer].expecting[source] = (
                f"{units} {item} expected {timestamp((w.day + duration) * DAY)} via {route}."
            )
    e.freight.append(
        Cargo(
            destination=destination,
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
                audience=[lot.agent] if present(w, lot.destination, lot.agent) else [],
                town=lot.destination,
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
                    audience=[lot.agent] if present(w, lot.destination, lot.agent) else [],
                    town=lot.destination,
                    causes=[lot.source],
                )
        else:
            from .kin import deposit

            owner = (
                deposit(w, lot.destination, lot.buyer, lot.source)
                if lot.buyer in w.people
                else lot.buyer
            )
            increase(inventory(w, owner), lot.item, lot.units)
            increase(e.deliveries, lot.item, lot.units)
            audience = [lot.agent] if present(w, lot.destination, lot.agent) else []
            if owner in w.people:
                audience.append(owner)
            if owner.endswith(" market"):
                delegate = e.markets[lot.destination].delegate
                if present(w, lot.destination, delegate):
                    audience.append(delegate)
            recipient = owner if owner in w.people or owner.endswith(" market") else "The local store"
            w.emit(
                lot.agent,
                "delivery",
                f"{recipient} received {lot.units} {lot.item}.",
                town=lot.destination,
                audience=audience,
                causes=[lot.source],
                changes={lot.item: lot.units},
            )
        if (
            w.events
            and w.events[-1].kind in {"cargo spoiled", "delivery"}
            and lot.source in w.events[-1].causes
        ):
            from ..domain.ties import Notice

            event = w.events[-1]
            for viewer in event.audience:
                w.people[viewer].expecting.pop(lot.source, None)
            for viewer in dict.fromkeys((lot.agent, lot.buyer, lot.sender)):
                if viewer in w.people and lot.source in w.people[viewer].expecting:
                    w.society.notices.append(
                        Notice(
                            town=lot.destination,
                            posted=w.at,
                            recipient=viewer,
                            subject=viewer,
                            source=event.number,
                            shipment=lot.source,
                            kind="consignment",
                            text=event.text,
                            due=w.at + DAY,
                        )
                    )
    e.freight = pending


def authorized(w: World, town: str) -> str:
    n = w.economy.markets[town].delegate
    return n if present(w, town, n) else ""


def grain_target(w: World, town: str) -> int:
    # Four measures of cereal for each portion in the local daily market target.
    return w.economy.markets[town].needs.get("food", 0) * 4


def commission(w: World, n: str, enabled: bool, source: int = 0) -> None:
    p = w.people[n]
    town = p.town
    if w.economy.markets[town].delegate != n or not present(w, town, n):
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
        changes={"signed" if enabled else "cancelled": 1},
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
            changes={"lapsed": 1},
            public=True,
            audience=[],
            town=town,
            causes=[source],
        )
        _clear(w, key)
        return
    if not present(w, town, n):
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
    pending = incoming(w, town, "grain")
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
    if not n or not active(w, town):
        return
    key = town + " market"
    stocks = e.stock[key]
    # Carriers bring signed quantities, never the other town's books.
    seller = e.markets[town]
    for destination in w.towns:
        if destination == town:
            continue
        buyer = e.markets[destination]
        if not active(w, destination) or not all(
            0 <= m.quote_day < w.day <= m.quote_expiry for m in (seller, buyer)
        ):
            continue
        remote = destination + " market"
        for item in ("grain", "flour", "parts", "fuel"):
            keep = (
                max(grain_target(w, town), reserve_floor(w, town)) if item == "grain" else STAPLES[item]
            )
            target = grain_target(w, destination) if item == "grain" else STAPLES[item]
            # Recheck both parties' limits when the offer is executed.
            qty = min(
                seller.quoted_surplus.get(item, 0),
                buyer.quoted_demand.get(item, 0),
                36 - load(w, town + " road"),
                stocks[item] - keep,
                target - e.stock[remote][item] - incoming(w, destination, item),
            )
            if qty > 0 and dispatch(w, n, key, remote, town, item, qty, max(1, qty * BASE[item] // 2)):
                seller.quoted_surplus[item] -= qty
                buyer.quoted_demand[item] -= qty
    # The outside source can be exhausted. Its purchasing orders also have lifetime caps.
    goods = e.stock["outside"]
    capacity = e.land[town].capacity
    for item, reserve in STAPLES.items():
        pending = incoming(w, town, item)
        qty = min(capacity - load(w, town + " outside"), reserve - stocks[item] - pending, goods[item])
        if (
            qty > 0
            and stocks[item] + pending < reserve * 2 // 3
            and (cash(w, key) > 180 or not stocks[item])
        ):
            dispatch(w, n, "outside", key, town, item, qty, import_price(item, qty))
    for item, bid in BIDS.items():
        keep = (
            max(reserve_floor(w, town), grain_target(w, town))
            if item == "grain"
            else e.markets[town].needs[item]
        )
        qty = min(capacity - load(w, town + " outside"), stocks.get(item, 0) - keep, e.demand[item])
        if qty > 0:
            dispatch(w, n, key, "outside", town, item, qty, qty * bid)


def ship(w: World, n: str, target: str, item: str, units: int) -> None:
    p = w.people[n]
    if p.labor < 1 or not present(w, p.town, n):
        raise Invalid("The sender must be available to load the cargo.")
    if target == "outside":
        buyer = target
        bid = BIDS.get(item, 0)
    elif target in w.towns and target != p.town:
        if not active(w, target) or w.day > w.economy.markets[target].quote_expiry:
            raise Invalid("The other market has no authorized buyer.")
        buyer = target + " market"
        m = w.economy.markets[target]
        bid = m.bids.get(item, 0)
        # A posted spot bid is for one load beyond local working stocks.
        ceiling = m.needs.get(item, 0) + 36
        if item in STAPLES:
            ceiling = grain_target(w, target) if item == "grain" else STAPLES[item]
        if units + incoming(w, target, item) + w.economy.stock[buyer].get(item, 0) > ceiling:
            raise Invalid("The market will not buy that much.")
    else:
        raise Invalid("Select another market or outside")
    if not dispatch(w, n, n, buyer, p.town, item, units, bid * units):
        raise Invalid("No affordable route or cargo capacity")
    p.labor -= 1


def present(w: World, town: str, n: str) -> bool:
    p = w.people.get(n)
    return bool(
        p
        and p.alive
        and not p.away
        and p.age >= 18
        and p.town == town
        and n not in w.travel
        and n not in w.civic.imprisoned
        and p.health > 15
    )


def active(w: World, town: str) -> bool:
    market = w.economy.markets[town]
    n = market.delegate
    return (
        present(w, town, n)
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
    if delegate and not present(w, town, delegate):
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
    if m.delegate != n or not present(w, town, n):
        raise Invalid("Only the serving merchant may set the purchasing mandate.")
    text = (
        "authorizes four-day purchases and sales within current offers"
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


def reserve_floor(w: World, town: str) -> int:
    """Use the expected harvest and a conservative one grain per resident-day."""
    m = w.economy.markets[town]
    people = max(1, m.needs["food"] // 4)
    until = (182 - w.day % 365) % 365
    uncertainty = 7 + w.people[m.delegate].traits.get("independence", 50) // 10 if m.delegate else 17
    return people * (until + uncertainty)


def publish(w: World, town: str) -> None:
    m = w.economy.markets[town]
    m.quoted_demand.clear()
    m.quoted_surplus.clear()
    m.quote_day = w.day
    m.quote_expiry = w.day + 4
    if not active(w, town):
        return
    if not m.mandate_author:
        m.mandate_author = m.delegate
    stock = w.economy.stock[town + " market"]
    for item, floor in STAPLES.items():
        target = grain_target(w, town) if item == "grain" else floor
        need = max(0, target - stock[item] - incoming(w, town, item))
        m.quoted_demand[item] = min(36, need)
        keep = max(target, reserve_floor(w, town)) if item == "grain" else floor
        m.quoted_surplus[item] = min(36, max(0, stock[item] - keep))


def willing(w: World, town: str) -> bool:
    e = w.economy
    n = e.markets[town].delegate
    shop = town + " market"
    return (
        n != w.player
        and present(w, town, n)
        and not closed(w, "outside", "grain")
        and e.cash[shop] > w.civic.toll.get(town, 0)
        and e.stock[shop]["grain"] + incoming(w, town, "grain") < grain_target(w, town)
    )


def private_order(w: World, n: str, units: int) -> None:
    p = w.people[n]
    if not present(w, p.town, n) or p.labor < 1 or not 1 <= units <= 36:
        raise Invalid("A grain order requires an available hour and a load of 1 to 36 measures.")
    if not dispatch(w, n, "outside", n, p.town, "grain", units, import_price("grain", units)):
        raise Invalid("No affordable grain or carrier available.")
    p.labor -= 1


def purchase(w: World, chair: str, source: int) -> None:
    town = w.people[chair].town
    shop = town + " market"
    e = w.economy
    if (
        not present(w, town, chair)
        or w.civic.leaders[town] != chair
        or (not source and chair != w.player)
    ):
        raise Invalid("This purchase needs a public decision and a serving chair.")
    qty = min(
        grain_target(w, town) - e.stock[shop]["grain"] - incoming(w, town, "grain"),
        e.land[town].capacity - load(w, town + " outside"),
        e.stock["outside"]["grain"],
        3 * w.treasury[town],
    )
    if qty <= 0 or not dispatch(
        w,
        chair,
        "outside",
        shop,
        town,
        "grain",
        qty,
        import_price("grain", qty),
        payer=town,
        order=source,
    ):
        raise Invalid("No unmet grain order can be filled with available public funds and freight.")
