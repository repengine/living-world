"""Take custody of a specific job's materials and return its actual output.

The market remains the owner while the worker carries supplies. Nothing
in the load is offered for sale, available for another job or in a
worker's private pocket.
"""

from __future__ import annotations

from typing import Literal

from ..domain.accounts import (
    close_store,
    inventory,
    record_issue,
    record_output,
    room,
    transfer,
)
from ..domain.presence import at_service
from ..domain.resources import Batch
from ..domain.shipments import FreightReport
from ..domain.state import Invalid, Stop, Task, World
from ..domain.ways import Directions
from . import (
    attendance,
    directions,
    freight,
    geography,
    payroll,
    production,
    shifts,
    shipping,
    timing,
    transport,
)
from .cargo import cart, spare_water, volume

ISSUE = "collect supplies"
RETURN = "deliver load"
BORROW = "take cart"
HANDLING = {ISSUE, RETURN, BORROW, shipping.CONSIGN}


def issue(w: World, t: Task, *, starting: bool) -> None:
    """Only a freshly derived shift can claim supplies. No raw material is extracted here."""

    n = t.actor
    if (
        n in w.economy.loads
        or not at_service(w, n, "market")
        or not t.docket
        or t.work_for not in {"paid", "voluntary"}
    ):
        raise Invalid("Obtain the work order and supplies at the market.")
    proposed = Task(
        actor=n, verb="work", item=t.item, target=t.target, work_for=t.work_for, batch=t.docket
    )
    b = shifts.quote_shift(w, proposed, planning=True)
    if not b or b.container or b.account != t.town + " market" or b.providers:
        raise Invalid(proposed.obstacle or "The requested work has no open order.")
    holds = {owner: items for owner, items in b.supplies().items() if items}
    if starting:
        t.cart = cart(w, b)
        if t.cart:
            t.locks.append(t.cart)
        t.agreement = b.authority or proposed.agreement
        t.proof = b.employer or proposed.proof
        t.holds = holds
    elif (
        holds != t.holds
        or t.proof != (b.employer or proposed.proof)
        or t.agreement != (b.authority or proposed.agreement)
    ):
        raise Invalid("The work authorization or materials changed.")
    transport.check(w, t, volume(w, b))


def pickup_cart(w: World, n: str, source: int = 0) -> tuple[int, str]:
    town = w.people[n].town
    if w.economy.markets[town].delegate != n or not at_service(w, n, "market") or n in w.economy.loads:
        return 0, ""
    for key, report in w.people[n].pickups.items():
        d = report.deposit
        if (
            (not source or key == source)
            and d.owner == town
            and d.town == town
            and d.site != w.people[n].site
        ):
            if cart_key := transport.cart(w, town, report.amount, partial=True):
                return key, cart_key
    return 0, ""


def consignment(w: World, t: Task, *, starting: bool) -> None:
    """Goods can leave the shop under the same signed sales authority as departure."""
    shipping.authority(w, t)
    shop = t.town + " market"
    goods = shipping.outgoing(t)
    if (
        t.agreement
        or not goods
        or not at_service(w, t.actor, "market")
        or any(amount > freight.surplus(w, t.town, item) for item, amount in goods.items())
    ):
        raise Invalid("The goods are no longer available for sale.")
    size = sum(goods.values())
    if starting:
        t.cart = transport.cart(w, t.town, size)
        t.locks = [t.cart] if t.cart else []
        t.holds = {shop: goods}
    elif t.holds != {shop: goods}:
        raise Invalid("The consignment has changed.")
    transport.check(w, t, size)


def validate(w: World, t: Task, *, starting: bool = False) -> int:
    if t.verb == shipping.CONSIGN:
        consignment(w, t, starting=starting)
    elif t.verb == BORROW:
        if starting:
            t.agreement, t.cart = pickup_cart(w, t.actor, t.agreement)
            t.locks = [t.cart]
        report = w.people[t.actor].pickups.get(t.agreement)
        if (
            not report
            or not t.cart
            or t.locks != [t.cart]
            or t.holds
            or t.target
            or t.item
            or report.deposit.owner != t.town
            or report.deposit.town != t.town
            or w.economy.markets[t.town].delegate != t.actor
        ):
            raise Invalid(
                "The serving merchant needs a collection notice and a free cart at the market."
            )
        transport.check(w, t, 1)
    elif t.verb == ISSUE:
        issue(w, t, starting=starting)
    else:
        load = w.economy.loads.get(t.actor)
        if not load or not at_service(w, t.actor, "market") or t.town != load.town:
            raise Invalid("Bring the entrusted goods back to the market.")
        key = load.account
        goods = {k: qty for k, qty in inventory(w, key).items() if qty}
        if starting:
            t.agreement = load.source
            t.holds = {key: goods}
            t.locks = [key]
        if t.agreement != load.source or t.holds != {key: goods}:
            raise Invalid("The load to deliver has changed.")
    return attendance.HANDOFF


def deliver(w: World, t: Task) -> None:
    t.require_completion(w)

    e = w.economy
    n = t.actor
    if t.verb == shipping.CONSIGN:
        event = w.emit(
            n,
            "goods entrusted",
            f"{n} took market goods to offer at the landing.",
            changes=shipping.outgoing(t),
            causes=[int(t.proof), t.cause],
        )
        entrusted = transport.entrust(w, t, t.holds, event, author=n, authority=int(t.proof))
        entrusted.outbound = True
        return
    if t.verb == BORROW:
        event = w.emit(
            n,
            "cart issued",
            f"{n} collected a cart at the market.",
            causes=[w.people[n].pickups[t.agreement].evidence],
        )
        transport.entrust(w, t, {}, event, author=n, authority=t.agreement)
        return
    if t.verb == ISSUE:
        b = t.docket
        assert b
        amount = sum(sum(row.values()) for row in t.holds.values())
        event = w.emit(
            n,
            "work order",
            f"{n} took an order for {b.skill}"
            + (f" and collected {amount} units of supplies." if amount else "."),
            changes={"supplies": amount},
            causes=[t.agreement],
            audience=[n],
        )
        transport.entrust(w, t, t.holds, event, author=t.proof, authority=t.agreement, order=b)
        return
    load = e.loads[n]
    b = load.order
    key = load.account
    contents = t.holds[key]
    if b is None:
        for item, qty in contents.items():
            transfer(w, key, t.town + " market", item, qty)
        receipt = w.emit(
            n,
            "load delivered",
            f"{n} returned property to the market.",
            changes=contents,
            causes=[load.source],
        )
        if not load.outbound and len(contents) == 1:
            # A closing statement can arrive after the first trip back from the port.
            [(item, qty)] = contents.items()
            e.markets[t.town].inbound[load.authority] = FreightReport(
                buyer=t.town + " market",
                item=item,
                units=qty,
                observed=w.at,
                evidence=receipt,
                status="received",
            )
        close_store(w, key)
        del e.loads[n]
        return
    opening = e.stock[b.account].copy()
    if load.performance:
        # The shop learns which supplies were spent when this job actually returns.
        for item, qty in b.supplies(consumed_only=True).get(b.account, {}).items():
            record_issue(w, b.account, item, qty)
        for item, qty in contents.items():
            transfer(w, key, b.account, item, qty)
        if load.seed:
            production.reserve_seed(w, t.town, b.account, load.seed)
    else:
        for owner, goods in b.supplies().items():
            for item, qty in goods.items():
                # Damaged supplies cannot be returned or charged to an innocent carrier.
                if remaining := min(qty, inventory(w, key).get(item, 0)):
                    transfer(w, key, owner, item, remaining)
    event = w.emit(
        n,
        "load delivered" if load.performance else "supplies returned",
        f"{n} brought the result of {b.skill} back to the market."
        if load.performance
        else f"{n} returned the unused supplies.",
        changes=contents,
        causes=[load.source, load.performance],
        audience=[n],
    )
    close_store(w, key)
    del e.loads[n]
    if load.performance:
        record_output(w, t.town, opening, event, returned=b.implements)
    if load.performance and b.payer:
        payroll.wage(w, b, load.performance, expectation=load.expectation)
    elif load.performance:
        shifts.deposited(w, b, load.performance, load.authority, delivery=event, contents=contents)


def water_trip(w: World, b: Batch, site: str, chart: Directions) -> bool:
    return bool(b.raw.get("water") and directions.known(w, b.worker, "water", chart) != site)


def route(
    w: World,
    b: Batch,
    *,
    routine: bool,
    decision: int = 0,
    chart: Directions | None = None,
    committed: frozenset[str] = frozenset(),
) -> list[Stop]:
    """Compose collection, carriage, production and return from the chosen method."""
    n = b.worker
    p = w.people[n]
    public = b.account == b.town + " market"
    if n in w.economy.loads:
        raise Invalid("Deliver or return the pending load first.")
    chart = chart or directions.learn(w, n)
    refs = [key for key in geography.facilities(w, b) if key != "source:water"]
    ref = refs[0] if refs else "market" if public else "site:" + p.site
    site = directions.known(w, n, ref, chart)
    if any(directions.known(w, n, key, chart) != site for key in refs[1:]):
        raise Invalid("The fixed facilities are in different places.")
    steps = []
    basis: Literal["paid", "voluntary", "private"] = (
        "paid" if b.payer else "voluntary" if public else "private"
    )
    water = b.raw.get("water", 0)
    remote_water = water_trip(w, b, site, chart)
    if public:
        transport_key = cart(w, b, committed=committed)
        steps.append(
            Stop(
                destination="market",
                task=Task(
                    actor=n,
                    verb=ISSUE,
                    cart=transport_key,
                    item=b.skill,
                    target=b.plot,
                    work_for=basis,
                    docket=b,
                    routine=routine,
                ),
                seconds=attendance.HANDOFF,
            )
        )
    spare = spare_water(w, n, routine=routine)
    if remote_water and (qty := water - spare) > 0:
        if room(w, n) < qty:
            raise Invalid("Not enough space in the water jar.")
        steps.append(timing.labor("water", 1, Task(actor=n, verb="carry", item="water", units=qty)))
    job = Task(
        actor=n,
        verb="work",
        work_for=basis,
        item=b.skill,
        target=b.plot,
        routine=routine,
        decision=decision,
    )
    steps.append(timing.labor(ref, b.hours, job))
    if public:
        steps.append(
            Stop(destination="market", task=Task(actor=n, verb=RETURN), seconds=attendance.HANDOFF)
        )
    return steps


def work_stops(w: World, t: Task) -> list[Stop]:
    """Expand a single work proposal into the steps it requires here."""
    from .shifts import quote_shift

    n = t.actor
    job = t.model_copy(update={"travel_to": False, "due": 0, "cause": 0})
    b = quote_shift(w, job, planning=True)
    if not b:
        raise Invalid(job.obstacle or "The shift is unavailable.")
    if geography.at_workplace(w, b):
        return [timing.labor("site:" + w.people[n].site, b.hours, job)]
    return route(w, b, routine=t.routine, decision=t.decision)


def leave(w: World, n: str, source: int) -> None:
    """On death preserve the owner's property and the worker's accrued claim separately."""
    from .custody import deposit

    e = w.economy
    load = e.loads.pop(n, None)
    if not load:
        return
    b = load.order
    if b and load.performance and b.payer:
        payroll.wage(w, b, load.performance, defer=True)
    if any(e.stock[load.account].values()):
        key = deposit(w, load.town, load.town, source, w.people[n].site)
        for item, qty in e.stock[load.account].items():
            if qty:
                transfer(w, load.account, key, item, qty)
    close_store(w, load.account)
