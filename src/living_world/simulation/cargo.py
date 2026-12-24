"""The physical load bound to a shift, from carrying capacity through output."""

from ..domain.accounts import free_jar, inventory
from ..domain.expectations import Expectation
from ..domain.presence import at_service
from ..domain.resources import Batch, Settlement
from ..domain.state import Invalid, Task, World
from . import geography, production, transport


def volume(w: World, b: Batch) -> int:
    """Reserve transport for the larger of the two legs."""
    outbound = sum(sum(row.values()) for row in b.supplies().values())
    result = sum(b.outputs.values())
    if b.stage == "harvest":
        field = w.economy.fields[b.plot]
        grain = production.crop(field, b.rank // 2 if b.improvised else b.rank)
        result = grain + grain // 5
    return max(outbound, result + sum(b.implements.values()))


def cart(w: World, b: Batch, *, committed: frozenset[str] = frozenset()) -> str:
    return transport.cart(w, b.town, volume(w, b), committed=committed)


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
        # The source is here. The supplies listed in the order have already
        # left the shop, so inspect the physical load when quoting again.
        actual = production.plan(
            w, b.worker, b.skill, b.account, b.plot, projected=inventory(w, load.account)
        )
        if not actual or actual.raw != b.raw or actual.outputs != b.outputs:
            raise Invalid("The local source cannot support the proposed batch.")
    b.container = load.account
    prepare_water(w, b)
    if not production.workplace(w, b) or volume(w, b) > load.capacity:
        raise Invalid("This work cannot be performed with the assigned equipment here.")
    if b.privilege:
        t.locks.append(f"share {b.privilege} {b.period}")
    return b


def spare_water(w: World, n: str, *, routine: bool) -> int:
    """Keep a drink for the worker when planning on their behalf."""
    spare = free_jar(w, n)
    return spare - int(bool(routine and spare and not w.economy.drink_credit.get(n)))


def prepare_water(w: World, b: Batch, *, routine: bool = False) -> None:
    if (water := b.raw.get("water", 0)) and not at_service(w, b.worker, "water"):
        if spare_water(w, b.worker, routine=routine) < water:
            raise Invalid("Bring enough water to this workplace.")
        b.carried_water = water


def finish(w: World, b: Batch, performance: int, *, expectation: Expectation | None = None) -> None:
    load = w.economy.loads[b.worker]
    load.performance = performance
    load.expectation = expectation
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
