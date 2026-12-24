"""Committed paid lots travel on the same routes as shortages, storms and tolls."""

from __future__ import annotations

from ..domain.accounts import cash, increase, inventory, transfer
from ..domain.knowledge import witness
from ..domain.presence import at_service, capable_adult
from ..domain.resources import Cargo, Consignment
from ..domain.state import DAY, H, Invalid, Movement, Task, World
from ..domain.ties import Notice, Pickup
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


ROAD_CAPACITY = 36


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


def quote(
    w: World, town: str, seller: str, buyer: str, item: str, units: int, price: int, payer: str = ""
) -> Consignment:
    m = (
        w.economy.markets[buyer.removesuffix(" market")]
        if buyer.endswith(" market") and seller != "outside"
        else None
    )
    return Consignment(
        seller=seller,
        buyer=buyer,
        payer=payer or buyer,
        item=item,
        units=units,
        price=price,
        tariff=0 if payer == town else w.civic.toll.get(town, 0),
        recipient=m.delegate if m else "",
        mandate=m.mandate_source if m else 0,
        quote=m.quote_day if m else -1,
    )


def _holds(loads: list[Consignment]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for lot in loads:
        increase(result.setdefault(lot.payer, {}), "coins", lot.price + lot.tariff)
        increase(result.setdefault(lot.seller, {}), lot.item, lot.units)
    return result


def _check(w: World, t: Task, loads: list[Consignment], hours: int, *, remaining: int) -> None:
    e = w.economy
    town, n = t.town, t.actor
    shop = town + " market"
    if not capable_adult(w, town, n) or n in w.tasks or not at_service(w, n, "landing"):
        raise Invalid("Visit the landing with time available for the consignment.")
    if t.verb == "purchase":
        if w.civic.leaders.get(town) != n or (n != w.player and not t.agreement):
            raise Invalid("This purchase needs public authority and a serving chair.")
    elif t.verb == "dispatch":
        if e.markets[town].delegate != n:
            raise Invalid("Only the serving merchant can act for the market.")
        if t.agreement:
            key = "grain " + town
            if (
                w.civic.service.get(key) != t.agreement
                or w.signatures.get(key) != n
                or w.day > w.civic.service.get("expiry " + key, -1)
                or e.markets[town].last_loading == w.day
                or e.markets[town].standing_loads >= 30
            ):
                raise Invalid("This grain mandate has ended.")
        elif not active(w, town) or str(e.markets[town].mandate_source) != t.proof:
            raise Invalid("The trading mandate has changed.")
    if not loads or hours > w.people[n].labor + t.charged:
        raise Invalid("Leave enough working time for the entire consignment.")
    departure = (w.at + remaining) // DAY
    lanes: dict[str, int] = {}
    offered: dict[str, int] = {}
    ordered: dict[tuple[str, str], int] = {}
    for q in loads:
        if q.units <= 0 or q.item not in BASE or q.price <= 0 or q.buyer == q.seller:
            raise Invalid("An authorized buyer must offer a price for an actual load.")
        if q.tariff != (0 if q.payer == town else w.civic.toll.get(town, 0)):
            raise Invalid("The crossing toll changed.")
        if closed(w, q.route, q.item):
            raise Invalid("The route is closed.")
        lane = town + " " + q.route
        increase(lanes, lane, q.units)
        room = space(w, town, q.route, departure)
        if lanes[lane] > room:
            raise Invalid(
                f"No room on the route for this load. Space for {room} units remains. Check the next departure day."
            )
        order = q.buyer, q.item
        ordered[order] = ordered.get(order, 0) + q.units
        if q.buyer == "outside":
            if ordered[order] + promised(w, q.buyer, q.item) > e.demand.get(q.item, 0):
                raise Invalid("The outside buyer will not take that much.")
        elif q.route == "road":
            remote = q.buyer.removesuffix(" market")
            m = e.markets[remote]
            if (
                not active(w, remote)
                or q.recipient != m.delegate
                or q.mandate != m.mandate_source
                or q.quote != m.quote_day
                or not 0 <= q.quote
                or departure > m.quote_expiry
            ):
                raise Invalid("The other market has no current authorized buyer.")
            ceiling = (
                grain_target(w, remote)
                if q.item == "grain"
                else STAPLES.get(q.item, m.needs.get(q.item, 0) + ROAD_CAPACITY)
            )
            if ordered[order] + expected(w, remote, q.item) + e.stock[q.buyer].get(q.item, 0) > ceiling:
                raise Invalid("The market will not buy that much.")
            if q.seller == shop:
                increase(offered, q.item, q.units)
                if ordered[order] > m.quoted_demand.get(q.item, 0) or offered[q.item] > e.markets[
                    town
                ].quoted_surplus.get(q.item, 0):
                    raise Invalid("There is no matching signed bid.")
        elif q.buyer == shop and q.item == "grain" and (t.agreement or t.verb == "purchase"):
            if ordered[order] + expected(w, town, "grain") + e.stock[shop]["grain"] > grain_target(
                w, town
            ):
                raise Invalid("Part of the shortage has already been covered.")
    for owner, goods in _holds(loads).items():
        if owner == shop and any(
            amount > surplus(w, town, item) for item, amount in goods.items() if item != "coins"
        ):
            raise Invalid("The combined sales would draw on the local reserve.")
        if any(
            (cash(w, owner) if item == "coins" else inventory(w, owner).get(item, 0)) < amount
            for item, amount in goods.items()
        ):
            raise Invalid("The consignment needs the available goods and the full payment.")


def validate(w: World, t: Task, *, remaining: int = 0) -> None:
    if not t.loads or t.holds != _holds(t.loads) or t.effort != handling(t.loads):
        raise Invalid("The agreed cargo has changed.")
    _check(w, t, t.loads, t.effort, remaining=remaining)


def handling(loads: list[Consignment]) -> int:
    return (sum(q.units for q in loads) + ROAD_CAPACITY - 1) // ROAD_CAPACITY


def bind(w: World, t: Task) -> int:
    town, n = t.town, t.actor
    e = w.economy
    shop = town + " market"
    if t.verb == "ship":
        if t.target == "outside":
            buyer = t.target
            bid = BIDS.get(t.item, 0)
        elif t.target in w.towns and t.target != town:
            buyer = t.target + " market"
            bid = e.markets[t.target].bids.get(t.item, 0)
        else:
            raise Invalid("Select another market or outside")
        t.loads = [quote(w, town, n, buyer, t.item, t.units, bid * t.units)]
    elif t.verb == "order":
        if t.item != "grain" or not 1 <= t.units <= ROAD_CAPACITY:
            raise Invalid("Choose one private load of grain.")
        t.loads = [quote(w, town, "outside", n, t.item, t.units, import_price(t.item, t.units))]
    elif t.verb == "purchase" or t.verb == "dispatch" and t.agreement:
        if t.item != "grain" or t.units != 1:
            raise Invalid("Select one order for the missing grain.")
        payer = town if t.verb == "purchase" else shop
        amount = min(
            grain_target(w, town) - e.stock[shop]["grain"] - expected(w, town, "grain"),
            e.land[town].capacity - load(w, town + " outside"),
            e.stock["outside"]["grain"],
            3 * (cash(w, payer) - (0 if payer == town else w.civic.toll.get(town, 0))),
            w.people[n].labor * ROAD_CAPACITY,
        )
        if amount <= 0:
            raise Invalid("No unmet grain order can be filled with available funds and freight.")
        t.loads = [
            quote(w, town, "outside", shop, "grain", amount, import_price("grain", amount), payer)
        ]
    elif t.verb == "dispatch":
        t.proof = str(e.markets[town].mandate_source)
        t.loads = offers(w, t)
    t.effort = handling(t.loads)
    t.holds = _holds(t.loads)
    validate(w, t, remaining=t.effort * H)
    return t.effort * H


def finish(w: World, t: Task) -> None:
    if t.due != w.at or t.elapsed + w.at - t.started != t.effort * H:
        raise Invalid("The cargo must be prepared before dispatch.")
    validate(w, t)
    if t.verb == "dispatch" and t.agreement:
        market = w.economy.markets[t.town]
        market.standing_loads += 1
        market.last_loading = w.day
    for q in t.loads:
        if q.route == "road" and t.verb == "dispatch":
            w.economy.markets[t.town].quoted_surplus[q.item] -= q.units
            w.economy.markets[q.buyer.removesuffix(" market")].quoted_demand[q.item] -= q.units
        _depart(w, t, q)
    w.people[t.actor].labor -= t.effort - t.charged


def _depart(w: World, t: Task, q: Consignment) -> None:
    agent, town, order = t.actor, t.town, t.agreement
    seller, buyer, payer, item, units, price, tariff = (
        q.seller,
        q.buyer,
        q.payer,
        q.item,
        q.units,
        q.price,
        q.tariff,
    )
    e = w.economy
    route = q.route
    lane = town + " " + route
    chart = e.land[town]
    sending = inventory(w, seller)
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
                f"{units} {item} expected {timestamp(w.at + duration * DAY)} via {route}."
            )
    e.freight.append(
        Cargo(
            destination=destination,
            site=w.services[destination]["landing"],
            sender=seller,
            buyer=buyer,
            route=route,
            agent=agent,
            item=item,
            units=units,
            paid=price,
            due=w.at + duration * DAY,
            sent=w.at,
            source=source,
        )
    )


def _witness(w: World, lot: Cargo, n: str) -> bool:
    return witness(w, n, lot.destination, lot.site) and n not in w.civic.imprisoned


def _receipt(w: World, lot: Cargo) -> None:
    town, site = lot.destination, lot.site
    m = w.economy.markets[town]
    owner = lot.buyer
    if owner in w.people:
        owner = custody.deposit(w, town, owner, lot.source, site)
    if owner == town + " market" and site != w.services[town]["market"]:
        owner = custody.deposit(w, town, town, lot.source, site, held=True)
    increase(inventory(w, owner), lot.item, lot.units)
    increase(w.economy.deliveries, lot.item, lot.units)
    d = w.society.deposits.get(owner)
    audience = [lot.agent] if _witness(w, lot, lot.agent) else []
    if owner in w.people:
        audience.append(owner)
    if lot.buyer == town + " market" and m.delegate and _witness(w, lot, m.delegate):
        audience.append(m.delegate)
    text = (
        f"{lot.units} {lot.item} left at {site} in {town} for {d.owner}."
        if d
        else f"{owner} received {lot.units} {lot.item}."
    )
    w.emit(
        lot.agent,
        "delivery",
        text,
        town=town,
        site=site,
        audience=audience,
        causes=[lot.source],
        changes={lot.item: lot.units},
    )
    _notify(w, lot, owner)


def _notify(w: World, lot: Cargo, owner: str = "") -> None:
    event = w.events[-1]
    d = w.society.deposits.get(owner)
    report = (
        Pickup(deposit=d.model_copy(), item=lot.item, amount=lot.units, evidence=event.number)
        if d
        else None
    )
    claimant = custody.claimant(w, d) if d else ""
    for viewer in event.audience:
        w.people[viewer].expecting.pop(lot.source, None)
        if viewer == claimant and report:
            w.people[viewer].pickups[lot.source] = report
    for viewer in dict.fromkeys((lot.agent, lot.buyer, lot.sender, claimant)):
        if viewer not in w.people or viewer in event.audience:
            continue
        if viewer != claimant and lot.source not in w.people[viewer].expecting:
            continue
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
                pickup=report if viewer == claimant else None,
            )
        )


def receive(w: World) -> None:
    pending = []
    for lot in w.economy.freight:
        if lot.due > w.at:
            pending.append(lot)
            continue
        if lot.item in {"food", "fish"} and w.at - lot.sent > 4 * DAY:
            increase(w.economy.spoiled, lot.item, lot.units)
            w.emit(
                lot.agent,
                "cargo spoiled",
                f"The {lot.item} consignment for {lot.buyer} spoiled en route.",
                audience=[lot.agent] if _witness(w, lot, lot.agent) else [],
                town=lot.destination,
                site=lot.site,
                causes=[lot.source],
                changes={lot.item: -lot.units},
            )
            _notify(w, lot)
        elif closed(w, lot.route, lot.item):
            pending.append(lot)
            if not lot.held:
                lot.held = True
                w.emit(
                    lot.agent,
                    "cargo held",
                    f"The {lot.item} shipment cannot pass.",
                    audience=[lot.agent] if _witness(w, lot, lot.agent) else [],
                    town=lot.destination,
                    site=lot.site,
                    causes=[lot.source],
                )
        else:
            _receipt(w, lot)
    w.economy.freight = pending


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
        "authorizes up to 30 daily grain purchases from the market purse, with one hour at the landing per load"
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


def draw_grain(w: World, town: str, *, submit: Submit) -> None:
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
        return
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


def offers(w: World, t: Task) -> list[Consignment]:
    """Accepted postings constrain a single visit. No money moves until departure."""
    e = w.economy
    town = t.town
    chosen: list[Consignment] = []

    def room(route: str) -> int:
        maximum = e.land[town].capacity if route == "outside" else ROAD_CAPACITY
        return min(
            maximum - load(w, town + " " + route) - sum(q.units for q in chosen if q.route == route),
            w.people[t.actor].labor * ROAD_CAPACITY - sum(q.units for q in chosen),
        )

    def consider(source: str, dest: str, item: str, qty: int, price: int) -> None:
        proposed = chosen + [quote(w, town, source, dest, item, qty, price)]
        try:
            _check(w, t, proposed, handling(proposed), remaining=handling(proposed) * H)
        except Invalid:
            return
        chosen.append(proposed[-1])

    key = town + " market"
    stocks = e.stock[key]

    def remaining(item: str, *, posted: bool = False) -> int:
        offered = surplus(w, town, item)
        if posted:
            offered = min(offered, seller.quoted_surplus.get(item, 0))
        return offered - sum(q.units for q in chosen if q.seller == key and q.item == item)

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
            target = grain_target(w, destination) if item == "grain" else STAPLES[item]
            # Recheck both parties' limits when the offer is executed.
            qty = min(
                remaining(item, posted=True),
                buyer.quoted_demand.get(item, 0),
                room("road"),
                target - e.stock[remote][item] - expected(w, destination, item),
            )
            if qty > 0:
                consider(key, remote, item, qty, max(1, qty * BASE[item] // 2))
    # The outside source can be exhausted. Its purchasing orders also have lifetime caps.
    goods = e.stock["outside"]
    for item, reserve in STAPLES.items():
        pending = expected(w, town, item)
        qty = min(room("outside"), reserve - stocks[item] - pending, goods[item])
        if (
            qty > 0
            and stocks[item] + pending < reserve * 2 // 3
            and (cash(w, key) > 180 or not stocks[item])
        ):
            consider("outside", key, item, qty, import_price(item, qty))
    for item, bid in BIDS.items():
        qty = min(room("outside"), remaining(item), e.demand[item] - promised(w, "outside", item))
        if qty > 0:
            consider(key, "outside", item, qty, qty * bid)
    return chosen


def active(w: World, town: str) -> bool:
    market = w.economy.markets[town]
    n = market.delegate
    return (
        capable_adult(w, town, n)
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
        "authorizes four-day purchases and sales within current offers, with one hour at the landing per load"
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


def surplus(w: World, town: str, item: str) -> int:
    """One stock and one local reserve across every destination and transport route."""
    keep = w.economy.markets[town].needs[item]
    if item == "grain":
        keep = max(grain_target(w, town), reserve_floor(w, town))
    return max(0, w.economy.stock[town + " market"].get(item, 0) - keep)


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
