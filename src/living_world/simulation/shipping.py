"""Estimate a trading visit, then bind one actual load against its goods and buyers."""

from __future__ import annotations

from ..domain import lots
from ..domain.accounts import cash, increase, inventory, transfer
from ..domain.presence import at_service, capable_adult
from ..domain.resources import PACK, Cargo, Consignment, Posting
from ..domain.shipments import FreightReport
from ..domain.state import DAY, H, Invalid, Movement, Task, World
from . import bargains, tenders, transport
from .freight import (
    BASE,
    BIDS,
    ROAD_CAPACITY,
    STAPLES,
    active,
    assess,
    capacity,
    closed,
    customary,
    expected,
    grain_target,
    import_price,
    promised,
    routine_import,
    space,
    surplus,
)

CONSIGN = "collect consignment"


def quote(
    w: World,
    town: str,
    seller: str,
    buyer: str,
    item: str,
    units: int,
    price: int,
    payer: str = "",
    *,
    order: Posting | None = None,
    offer: Posting | None = None,
    agreed: bargains.Limit | None = None,
) -> Consignment:
    return Consignment(
        seller=seller,
        buyer=buyer,
        payer=payer or buyer,
        item=item,
        units=units,
        price=price,
        tariff=0 if payer == town else w.civic.toll.get(town, 0),
        recipient=order.author if order else "",
        mandate=order.mandate if order else 0,
        receipt=agreed.receipt if agreed else 0,
        amendment=agreed.amendment if agreed else 0,
        rate=agreed.rate if agreed else 0,
        acceptance=order.source if order else -1,
        offer=offer.source if offer else -1,
    )


def _holds(loads: list[Consignment]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for lot in loads:
        increase(result.setdefault(lot.payer, {}), "coins", lot.price + lot.tariff)
        increase(result.setdefault(lot.store or lot.seller, {}), lot.item, lot.units)
    return result


def authority(w: World, t: Task) -> None:
    e = w.economy
    town, n = t.town, t.actor
    if not capable_adult(w, town, n) or n in w.tasks:
        raise Invalid("Leave time available for the consignment.")
    if t.verb == "purchase":
        if w.civic.leaders.get(town) != n or (n != w.player and not t.agreement):
            raise Invalid("This purchase needs public authority and a serving chair.")
    elif t.verb in {"dispatch", CONSIGN}:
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


def matches(q: Consignment, note: Posting) -> bool:
    return (q.acceptance, q.mandate, q.recipient) == (note.source, note.mandate, note.author)


def _check(w: World, t: Task, loads: list[Consignment], hours: int, *, remaining: int) -> None:
    authority(w, t)
    e = w.economy
    town, n = t.town, t.actor
    shop = town + " market"
    if not at_service(w, n, "landing"):
        raise Invalid("Visit the landing with time available for the consignment.")
    if not loads or hours > w.people[n].labor + t.charged:
        raise Invalid("Leave enough working time for the entire consignment.")
    departure = (w.at + remaining) // DAY
    lanes: dict[str, int] = {}
    offered: dict[str, int] = {}
    ordered: dict[tuple[str, str], int] = {}
    goods = customary(w)
    for q in loads:
        if q.units <= 0 or q.item not in goods or q.price <= 0 or q.buyer == q.seller:
            raise Invalid("An authorized buyer must offer a price for an actual load.")
        if q.store and (q.seller != shop or q.store != _sales_account(w, t)):
            raise Invalid("This carrier has no authority over the goods.")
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
            request = tenders.current(w, remote)
            if not request or not matches(q, request) or w.at + remaining >= request.expires:
                raise Invalid("The other market has no current authorized buyer.")
            if q.payer != q.buyer:
                raise Invalid("This bid cannot charge a different payer.")
            ceiling = (
                grain_target(w, remote)
                if q.item == "grain"
                else STAPLES.get(q.item, m.needs.get(q.item, 0) + ROAD_CAPACITY)
            )
            if ordered[order] + expected(w, remote, q.item) + e.stock[q.buyer].get(q.item, 0) > ceiling:
                raise Invalid("The market will not buy that much.")
            if q.seller == shop:
                increase(offered, q.item, q.units)
                terms = tenders.current(w, town)
                agreement = bargains.limit(w, terms, request, q.item) if terms else None
                if (
                    not terms
                    or q.offer != terms.source
                    or w.at + remaining >= terms.expires
                    or not agreement
                    or ordered[order] > agreement.units
                    or (q.receipt, q.amendment, q.rate)
                    != (agreement.receipt, agreement.amendment, agreement.rate)
                    or offered[q.item] > terms.surplus.get(q.item, 0)
                    or q.price != _price(q.item, q.units, q.seller, q.buyer, q.rate)
                ):
                    raise Invalid("There is no matching signed bid.")
            elif q.seller != n or q.price != request.bids.get(q.item, 0) * q.units:
                raise Invalid("There is no matching private purchase.")
        elif q.buyer == shop:
            ceiling = (
                grain_target(w, town) if (t.agreement or t.verb == "purchase") else STAPLES[q.item]
            )
            if ordered[order] + expected(w, town, q.item) + e.stock[shop][q.item] > ceiling:
                raise Invalid("Part of the shortage has already been covered.")
    for owner, goods in _holds(loads).items():
        if owner == shop or owner.startswith("load "):
            for item, amount in goods.items():
                if item == "coins":
                    continue
                carried = inventory(w, owner).get(item, 0) if owner != shop else 0
                if amount > surplus(w, town, item, carried=carried):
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


def grain_request(w: World, t: Task, *, loading: bool) -> Consignment:
    """Quote a public or signed replenishment. Only the carrier confirms availability."""
    town = t.town
    shop = town + " market"
    if t.item != "grain" or t.units != 1:
        raise Invalid("Select one order for the missing grain.")
    authority(w, t)
    payer = town if t.verb == "purchase" else shop
    toll = 0 if payer == town else w.civic.toll.get(town, 0)
    # A motion can authorize an attempt without conveying the stock count.
    # At the landing the order can only shrink within the limit taken along.
    amount = min(capacity(w, town, "outside"), w.people[t.actor].labor * ROAD_CAPACITY)
    if loading or at_service(w, t.actor, "market"):
        pending = (
            expected(w, town, "grain")
            if loading
            else assess(w, shop, "grain", observer=t.actor).pending
        )
        amount = min(amount, grain_target(w, town) - w.economy.stock[shop]["grain"] - pending)
    if loading or at_service(w, t.actor, "council" if payer == town else "market"):
        amount = min(amount, 3 * (cash(w, payer) - toll))
    if loading:
        if t.tenders:
            earlier = t.tenders[0]
            if earlier.tariff != toll or earlier.payer != payer:
                raise Invalid("The payment for that visit has changed.")
            amount = min(amount, earlier.units)
        amount = room(w, t, "outside", [], min(amount, w.economy.stock["outside"]["grain"]))
    if amount <= 0:
        raise Invalid("No unmet grain order can be filled with available funds and freight.")
    return quote(w, town, "outside", shop, "grain", amount, import_price("grain", amount), payer)


def bind(w: World, t: Task) -> int:
    town, n = t.town, t.actor
    if t.verb == "ship":
        request = None
        if t.target == "outside":
            buyer = t.target
            bid = BIDS.get(t.item, 0)
        elif t.target in w.towns and t.target != town:
            buyer = t.target + " market"
            request = tenders.current(w, t.target)
            if not request:
                raise Invalid("The other market has no current authorized buyer.")
            bid = request.bids.get(t.item, 0)
        else:
            raise Invalid("Select another market or outside")
        t.loads = [quote(w, town, n, buyer, t.item, t.units, bid * t.units, order=request)]
    elif t.verb == "order":
        if t.item != "grain" or not 1 <= t.units <= ROAD_CAPACITY:
            raise Invalid("Choose one private load of grain.")
        t.loads = [quote(w, town, "outside", n, t.item, t.units, import_price(t.item, t.units))]
    elif t.verb == "purchase" or t.verb == "dispatch" and t.agreement:
        t.loads = [grain_request(w, t, loading=True)]
    elif t.verb == "dispatch":
        if not t.tenders:
            propose(w, t)
        authority(w, t)
        t.loads = offers(w, t)
        if not t.loads:
            raise Invalid(
                "No current offer can be filled with the goods, payment and freight available."
            )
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
            issuer = tenders.current(w, t.town)
            request = tenders.current(w, q.buyer.removesuffix(" market"))
            assert issuer and request
            issuer.surplus[q.item] -= q.units
            increase(request.committed, q.item, q.units)
        dispatched = _depart(w, t, q)
        if q.amendment:
            market = w.economy.markets[t.town]
            market.filled.setdefault(q.amendment, {})[dispatched] = q.units
    w.people[t.actor].labor -= t.effort - t.charged


def _depart(w: World, t: Task, q: Consignment) -> int:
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
    if e.route_day != w.day:
        e.route_day = w.day
        e.route_load.clear()
    duration = chart.travel_days if route == "outside" else 1
    if w.weather[town] == "storm":
        duration += 2
    transfer(w, payer, seller, "coins", price)
    if tariff:
        transfer(w, payer, town, "coins", tariff)
    dates = lots.take(w, q.store or seller, item, units)
    if q.store:
        manifest = e.loads[agent].manifest
        manifest[item] -= units
        if not manifest[item]:
            del manifest[item]
    if buyer == "outside":
        e.demand[item] -= units
    increase(e.shipments.between(seller, buyer).sent, item, units)
    increase(e.route_load, lane, units)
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
        causes=[order, *[ref for ref in (q.acceptance, q.offer, q.receipt, q.amendment) if ref > 0]],
        public=bool(order) or payer == town,
        town=town,
    )
    report = FreightReport(
        buyer=buyer,
        item=item,
        units=units,
        route=route,
        observed=w.at,
        evidence=source,
        due=w.at + duration * DAY,
    )
    if buyer == town + " market" and at_service(w, agent, "market"):
        e.markets[town].inbound[source] = report

    for viewer in w.events[-1].audience:
        if (
            viewer in {agent, buyer, seller}
            or viewer == e.markets[town].delegate
            and buyer == town + " market"
        ):
            w.people[viewer].freight_reports[source] = report.model_copy()
    e.freight.append(
        Cargo(
            dates=dates,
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
    return source


def room(w: World, t: Task, route: str, chosen: list[Consignment], limit: int) -> int:
    """Largest divisible lot whose actual handling time fits a departure."""
    same = sum(q.units for q in chosen if q.route == route)
    total = sum(q.units for q in chosen)
    maximum = min(limit, w.people[t.actor].labor * ROAD_CAPACITY - total)
    if maximum <= 0:
        return 0
    if not at_service(w, t.actor, "landing"):
        # At the shop only the published capacity and one's own proposed cargo are known.
        return min(maximum, max(0, capacity(w, t.town, route) - same))
    # Work backwards across midnights. A shorter load can change the departure day.
    while maximum > 0:
        hours = (total + maximum + ROAD_CAPACITY - 1) // ROAD_CAPACITY
        day = (w.at + hours * H) // DAY
        previous = ((day * DAY - w.at - 1) // H) * ROAD_CAPACITY - total
        free = space(w, t.town, route, day) - same
        other = "road" if route == "outside" else "outside"
        if free > max(0, previous) and total - same <= space(w, t.town, other, day):
            return min(maximum, free)
        maximum = previous
    return 0


def _price(item: str, units: int, seller: str, buyer: str, rate: int = 0) -> int:
    if seller == "outside":
        return import_price(item, units)
    if buyer == "outside":
        return units * BIDS[item]
    return units * rate if rate else max(1, units * BASE[item] // 2)


def propose(w: World, t: Task) -> None:
    """Read the local books and dated bids. Reserve nothing at a distant landing."""
    town, n = t.town, t.actor
    if not at_service(w, n, "market"):
        raise Invalid("Consult the market books before arranging a shipment.")
    seller = w.economy.markets[town]
    t.proof = str(seller.mandate_source)
    authority(w, t)
    shop = town + " market"
    cart = transport.cart(w, town, ROAD_CAPACITY * w.people[n].labor, partial=True)
    carrying = (
        seller.carts.get(cart, PACK)
        if not at_service(w, n, "landing")
        else ROAD_CAPACITY * w.people[n].labor
    )
    chosen: list[Consignment] = []

    def propose_lot(
        source: str,
        dest: str,
        item: str,
        qty: int,
        order: Posting | None = None,
        agreed: bargains.Limit | None = None,
    ) -> None:
        nonlocal carrying
        route = "outside" if "outside" in {source, dest} else "road"
        if qty <= 0 or closed(w, route, item):
            return
        if source == shop:
            remaining = surplus(w, town, item) - sum(
                q.units for q in chosen if q.seller == shop and q.item == item
            )
            qty = min(remaining, carrying, qty)
        qty = room(w, t, route, chosen, qty)
        if qty > 0:
            chosen.append(
                quote(
                    w,
                    town,
                    source,
                    dest,
                    item,
                    qty,
                    _price(item, qty, source, dest, agreed.rate if agreed else 0),
                    agreed=agreed,
                    order=order,
                    offer=seller.posting if order else None,
                )
            )
            if source == shop:
                carrying -= qty

    limited = bool(t.trade and not t.trade.regular)
    replaced: set[str] = set()
    if t.trade:
        for message in seller.correspondence:
            statement = message.revision
            quantity = t.trade.replacements.get(message.receipt)
            if (
                not quantity
                or not statement
                or statement.reply != "statement"
                or message.expires <= w.at
            ):
                continue
            if (
                statement.item in replaced
                or statement.item not in STAPLES
                or message.receipt not in seller.considered
            ):
                continue
            replaced.add(statement.item)
            propose_lot(
                "outside",
                shop,
                statement.item,
                quantity,
                agreed=bargains.Limit(quantity, message.receipt),
            )
    if terms := tenders.current(w, town):
        for note in tenders.known(w, town):
            for item in note.demand:
                if agreement := bargains.limit(w, terms, note, item):
                    if limited and t.trade and agreement.receipt not in t.trade.approvals:
                        continue
                    propose_lot(shop, note.town + " market", item, agreement.units, note, agreement)

    if limited:
        t.tenders = chosen
        return
    for item in STAPLES:
        if item not in replaced:
            propose_lot("outside", shop, item, routine_import(w, town, item))
    # A standing bid quotes a price. Only the carrier can check the remaining demand.
    for item in BIDS:
        propose_lot(shop, "outside", item, carrying)
    t.tenders = chosen


def outgoing(t: Task) -> dict[str, int]:
    goods: dict[str, int] = {}
    for q in t.tenders:
        if q.seller == t.town + " market":
            increase(goods, q.item, q.units)
    return goods


def _sales_account(w: World, t: Task) -> str:
    carried = w.economy.loads.get(t.actor)
    if carried and carried.outbound and carried.town == t.town and str(carried.authority) == t.proof:
        return carried.account
    return ""


def offers(w: World, t: Task) -> list[Consignment]:
    """At the landing, accept only terms covered by the mandate and the earlier visit."""
    town, shop = t.town, t.town + " market"
    e = w.economy
    chosen: list[Consignment] = []
    for offer in t.tenders:
        seller, buyer, item = offer.seller, offer.buyer, offer.item
        if closed(w, offer.route, item):
            continue
        store = ""
        if seller == shop:
            store = _sales_account(w, t)
            if not store and not at_service(w, t.actor, "market"):
                continue
            if buyer == "outside":
                demand = e.demand.get(item, 0) - promised(w, buyer, item)
            else:
                target = buyer.removesuffix(" market")
                request = tenders.current(w, target)
                terms = tenders.current(w, town)
                if (
                    not request
                    or not matches(offer, request)
                    or not terms
                    or offer.offer != terms.source
                ):
                    continue
                ceiling = grain_target(w, target) if item == "grain" else STAPLES[item]
                agreement = bargains.limit(w, terms, request, item)
                if not agreement:
                    continue
                demand = min(
                    agreement.units,
                    ceiling - e.stock[buyer][item] - expected(w, target, item),
                )
            carried = inventory(w, store).get(item, 0) if store else 0
            stock = min(
                surplus(w, town, item, carried=carried), inventory(w, store or shop).get(item, 0)
            )
        elif seller == "outside" and buyer == shop and item in STAPLES:
            stock = e.stock[seller].get(item, 0)
            demand = STAPLES[item] - e.stock[shop][item] - expected(w, town, item)
        else:
            continue
        funds = (
            cash(w, buyer)
            - sum(q.price + q.tariff for q in chosen if q.payer == buyer)
            - w.civic.toll.get(town, 0)
        )
        used = sum(q.units for q in chosen if q.seller == seller and q.item == item)
        qty = room(w, t, offer.route, chosen, min(stock - used, demand, offer.units))
        while qty > 0 and _price(item, qty, seller, buyer, offer.rate) > funds:
            qty -= 1
        if qty <= 0:
            continue
        q = offer.model_copy(
            update={"units": qty, "price": _price(item, qty, seller, buyer, offer.rate), "store": store}
        )
        proposed = chosen + [q]
        try:
            _check(w, t, proposed, handling(proposed), remaining=handling(proposed) * H)
        except Invalid:
            continue
        chosen.append(q)
    return chosen
