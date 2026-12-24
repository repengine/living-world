"""The physical load bound to a shift, from carrying capacity through output."""

from ..domain.accounts import free_jar, inventory
from ..domain.presence import at_service
from ..domain.resources import Batch, Settlement
from ..domain.state import Invalid, Task, World
from . import geography, production
from .passage import PACK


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
