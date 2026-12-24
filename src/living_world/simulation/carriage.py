"""Take custody of a specific job's materials and return its actual output.

The market remains the owner while the worker carries supplies. Nothing
in the load is offered for sale, available for another job or in a
worker's private pocket.
"""

from __future__ import annotations

from typing import Literal

from ..domain.accounts import close_store, free_jar, increase, inventory, open_store, room, transfer
from ..domain.presence import at_service
from ..domain.resources import Batch, Load
from ..domain.state import H, Invalid, Stop, Task, World
from . import attendance, directions, geography, payroll, production, shifts
from .cargo import cart, volume
from .passage import PACK

ISSUE = "collect supplies"
RETURN = "deliver load"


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
        raise Invalid("The requested work has no open order.")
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
    if t.cart and (
        w.economy.markets[t.town].carts.get(t.cart, 0) < volume(w, b)
        or any(load.cart == t.cart for load in w.economy.loads.values())
    ):
        raise Invalid("The agreed transport is unavailable.")


def validate(w: World, t: Task, *, starting: bool = False) -> int:
    if t.verb == ISSUE:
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
        capacity = e.markets[t.town].carts[t.cart] if t.cart else PACK
        load = Load(
            source=event,
            order=b,
            town=t.town,
            capacity=capacity,
            cart=t.cart,
            author=t.proof,
            authority=t.agreement,
        )
        e.loads[n] = load
        open_store(w, load.account)
        for owner, goods in t.holds.items():
            for item, qty in goods.items():
                transfer(w, owner, load.account, item, qty)
        load.manifest = inventory(w, load.account).copy()
        return
    load = e.loads[n]
    b = load.order
    key = load.account
    contents = t.holds[key]
    if b is None:
        for item, qty in contents.items():
            transfer(w, key, t.town + " market", item, qty)
        w.emit(
            n,
            "load delivered",
            f"{n} returned property to the market.",
            changes=contents,
            causes=[load.source],
        )
        close_store(w, key)
        del e.loads[n]
        return
    if load.performance:
        for item, qty in contents.items():
            transfer(w, key, b.account, item, qty)
            increase(e.markets[t.town].output, item, qty)
        if load.seed:
            production.reserve_seed(w, t.town, b.account, load.seed)
    else:
        for owner, goods in b.supplies().items():
            for item, qty in goods.items():
                transfer(w, key, owner, item, qty)
    w.emit(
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
    if load.performance and b.payer:
        payroll.wage(w, b, load.performance)


def route(w: World, b: Batch, *, routine: bool, decision: int = 0) -> list[Stop]:
    """Compose collection, carriage, production and return from the chosen method."""
    n = b.worker
    p = w.people[n]
    public = b.account == b.town + " market"
    if n in w.economy.loads:
        raise Invalid("Deliver or return the pending load first.")
    directions.learn(w, n)
    refs = [key for key in geography.facilities(w, b) if key != "source:water"]
    ref = refs[0] if refs else "market" if public else "site:" + p.site
    site = directions.known(w, n, ref)
    if any(directions.known(w, n, key) != site for key in refs[1:]):
        raise Invalid("The fixed facilities are in different places.")
    steps = []
    basis: Literal["paid", "voluntary", "private"] = (
        "paid" if b.payer else "voluntary" if public else "private"
    )
    water = b.raw.get("water", 0)
    remote_water = water and directions.known(w, n, "water") != site
    if public:
        cart(w, b)
        steps.append(
            Stop(
                destination="market",
                task=Task(
                    actor=n,
                    verb=ISSUE,
                    item=b.skill,
                    target=b.plot,
                    work_for=basis,
                    docket=b,
                    routine=routine,
                ),
                seconds=attendance.HANDOFF,
            )
        )
    if remote_water and (qty := water - free_jar(w, n)) > 0:
        if room(w, n) < qty:
            raise Invalid("Not enough space in the water jar.")
        steps.append(
            Stop(
                destination="water",
                task=Task(actor=n, verb="carry", item="water", units=qty),
                seconds=H,
                effort=1,
            )
        )
    steps.append(
        Stop(
            destination=ref,
            task=Task(
                actor=n,
                verb="work",
                work_for=basis,
                item=b.skill,
                target=b.plot,
                routine=routine,
                decision=decision,
            ),
            seconds=b.hours * H,
            effort=b.hours,
        )
    )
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
        raise Invalid("The shift is unavailable.")
    if geography.at_workplace(w, b):
        return [
            Stop(destination="site:" + w.people[n].site, task=job, seconds=b.hours * H, effort=b.hours)
        ]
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
