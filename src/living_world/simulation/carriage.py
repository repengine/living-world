"""Take custody of a specific job's materials and return its actual output.

The market remains the owner while the worker carries supplies. Nothing
in the load is offered for sale, available for another job or in a
worker's private pocket.
"""

from __future__ import annotations

from typing import Literal

from ..domain.accounts import close_store, free_jar, increase, inventory, open_store, room, transfer
from ..domain.presence import at_service
from ..domain.resources import Batch, Load, Settlement
from ..domain.state import H, Invalid, Stop, Task, World
from . import attendance, directions, geography, payroll, production
from .decisions import Ask
from .passage import PACK
from .proposals import Submit

ISSUE = "collect supplies"
RETURN = "deliver load"


def volume(w: World, b: Batch) -> int:
    """Reserve transport for the larger of the two legs."""
    outbound = sum(sum(row.values()) for row in b.supplies().values())
    result = sum(b.outputs.values())
    if b.stage == "harvest":
        field = w.economy.fields[b.plot]
        grain = production.crop(field, b.rank // 2 if b.improvised else b.rank)
        result = grain + grain // 5
    return max(outbound, result)


def cart(w: World, b: Batch) -> str:

    size = volume(w, b)
    if size <= PACK:
        return ""
    used = {x.cart for x in w.economy.loads.values()}
    options = [
        (capacity, key)
        for key, capacity in w.economy.markets[b.town].carts.items()
        if capacity >= size and key not in used and key not in w.economy.occupied
    ]
    if not options:
        raise Invalid("No transport with enough space is available.")
    return min(options)[1]


def issue(w: World, t: Task, *, starting: bool) -> None:
    """Only a freshly derived shift can claim supplies. No raw material is extracted here."""
    from . import livelihoods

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
    b = livelihoods.quote_shift(w, proposed, planning=True)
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


def attached(w: World, b: Batch) -> bool:
    load = w.economy.loads.get(b.worker)
    return bool(
        load
        and not load.performance
        and load.account == b.container
        and load.order == b.model_copy(update={"container": "", "carried_water": 0})
    )


def unpack(w: World, t: Task) -> Batch:
    """An agreement made at the stalls follows the holder of the actual load."""
    load = w.economy.loads[t.actor]
    if not load.order:
        raise Invalid("Deliver the existing load first.")
    b = load.order.model_copy(deep=True)
    if (
        load.performance
        or b.skill != t.item
        or b.town != t.town
        or t.target
        and t.target != b.plot
        or t.work_for != ("paid" if b.payer else "voluntary")
        or (t.batch and t.batch != b)
    ):
        raise Invalid("The assignment does not match the load.")
    t.agreement = load.authority
    t.proof = load.author
    if b.raw.keys() - {"water"}:
        if any(
            geography.address(w, b.town, key) != w.people[t.actor].site
            for key in geography.facilities(w, b)
            if key != "source:water"
        ):
            raise Invalid("Visit the source to check the harvest.")
        actual = production.plan(w, b.worker, b.skill, b.account, b.plot)
        if not actual or actual.raw != b.raw or actual.outputs != b.outputs:
            raise Invalid("The local source cannot support the proposed batch.")
    b.container = load.account
    prepare_water(w, b)
    if not production.workplace(w, b) or volume(w, b) > load.capacity:
        raise Invalid("This work cannot be performed with the assigned equipment here.")
    if b.privilege:
        t.locks.append(f"share {b.privilege} {b.period}")
    return b


def prepare_water(w: World, b: Batch) -> None:
    if (water := b.raw.get("water", 0)) and not at_service(w, b.worker, "water"):
        if free_jar(w, b.worker) < water:
            raise Invalid("Bring enough water to this workplace.")
        b.carried_water = water


def finish(w: World, b: Batch, performance: int) -> None:
    load = w.economy.loads[b.worker]
    load.performance = performance
    load.manifest = {k: v for k, v in inventory(w, load.account).items() if v}
    w.emit(
        b.worker,
        "load ready",
        f"{b.worker} is due back with the result of {b.skill}.",
        causes=[performance, load.source],
        settlements=[
            Settlement(
                performance=performance,
                payer=b.payer,
                recipient=b.worker,
                stage="awaiting delivery",
                balance=b.wage,
            )
        ]
        if b.payer
        else [],
        changes={"earned": b.wage, "load": sum(w.economy.stock[b.container].values())},
        audience=[b.worker],
    )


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
    from .livelihoods import quote_shift

    n = t.actor
    job = t.model_copy(update={"travel_for_work": False, "due": 0, "cause": 0})
    b = quote_shift(w, job, planning=True)
    if not b:
        raise Invalid("The shift is unavailable.")
    if geography.at_workplace(w, b):
        return [
            Stop(destination="site:" + w.people[n].site, task=job, seconds=b.hours * H, effort=b.hours)
        ]
    return route(w, b, routine=t.routine, decision=t.decision)


def start(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """An advertised shift requires observing terms at the market before accepting."""
    from . import journeys
    from .economy import work_account

    n = t.actor
    if t.units != 1:
        raise Invalid("Choose one journey for your own work.")
    t.item = t.item or production.intention(w.people[n])
    if not t.work_for:
        t.work_for = "private" if work_account(w, n, t.item) == n else "paid"
    if t.work_for != "private" and not at_service(w, n, "market"):
        proposal = t.model_copy(update={"due": 0, "cause": 0})
        steps = [Stop(destination="market", task=proposal)]
    else:
        steps = work_stops(w, t)
        if len(steps) == 1 and steps[0].destination == "site:" + w.people[n].site:
            t.travel_for_work = False
            submit(w, t, ask=ask)
            return
    trip = journeys.embark(
        w,
        n,
        f"work on {t.item}",
        steps,
        decision=t.decision or t.cause,
        directed=n == w.player,
        ask=ask,
        submit=submit,
    )
    t.cause = trip.source


def return_load(w: World, n: str, *, submit: Submit) -> None:
    from . import journeys

    if n == w.player or n in w.tasks or n in w.journeys or n in w.suspended:
        return
    load = w.economy.loads[n]
    steps = [
        Stop(destination="market", task=Task(actor=n, verb=RETURN), seconds=attendance.HANDOFF),
        journeys.home(w, n),
    ]
    p = w.people[n]
    journeys.consider(
        w,
        n,
        "bring back the load",
        steps,
        value=12 + p.traits.get("honesty", 50) // 5 + (load.order.wage * 2 if load.order else 0),
        decision=load.performance or load.source,
        reason="I took responsibility for these supplies.",
        submit=submit,
    )


def recover(w: World, n: str, source: int, storage: str, goods: dict[str, int]) -> None:

    town = w.people[n].town
    load = Load(
        town=town, source=source, author=n, authority=source, manifest=goods.copy(), capacity=PACK
    )
    w.economy.loads[n] = load
    open_store(w, load.account)
    for item, qty in goods.items():
        transfer(w, storage, load.account, item, qty)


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
