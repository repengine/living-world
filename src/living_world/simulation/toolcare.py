"""Equipment can be restored from personal stock or a priced, authorized market supply."""

from ..domain import Invalid
from ..domain.accounts import consume, increase, inventory, make
from ..domain.presence import at_service, tool_here
from ..domain.resources import Batch
from ..domain.state import Task, World
from . import exchange, freight, production, timing


def _material(w: World, t: Task, stock: str, skill: int) -> tuple[str, int, int]:
    held = inventory(w, stock)
    for material, qty, quality in (
        ("parts", 1, 3 + skill),
        ("scrap", 2, 2 + skill),
        ("wood", 2, 1 + skill // 2),
    ):
        if (not t.batch or t.batch.detail == material) and held.get(material, 0) >= qty:
            return material, qty, quality
    raise Invalid("Missing parts, salvage or timber for improvisation")


def _supply(w: World, t: Task, material: str, qty: int, starting: bool) -> None:
    n = t.actor
    town = w.people[n].town
    if not at_service(w, n, "market") or not freight.active(w, town):
        raise Invalid("The market cannot supply this repair.")
    if starting:
        t.quote = exchange.quote(w, n, material, qty, True)
        t.holds = {n: {"coins": t.quote.price * qty}}
    q = t.quote
    if (
        not q
        or q.seller != town + " market"
        or q.buyer != n
        or q.payer != n
        or q.item != material
        or q.requested != qty
        or q.amount != qty
        or t.holds != {n: {"coins": q.price * qty}}
    ):
        raise Invalid("The entire supply and its payment are required.")
    exchange.check_quote(w, q, n)


def plan(w: World, t: Task, *, starting: bool = False) -> Batch:
    n, name = t.actor, t.item
    p = w.people[n]
    tool = w.economy.assets.get(name)
    if (
        not tool
        or name in w.economy.occupied
        or not tool_here(w, n, tool)
        or tool.condition >= tool.original
        or tool.owner != n
    ):
        raise Invalid("Select damaged equipment in your custody")
    retail = t.materials == "market"
    stock = p.town + " market" if retail else n
    skill = p.skills.get("repair", 0) + int("repair" in w.economy.methods.get(n, []))
    material, qty, quality = _material(w, t, stock, skill)
    if retail:
        _supply(w, t, material, qty, starting)
    elif t.quote or t.holds:
        raise Invalid("Personal supplies cannot debit another store.")
    hours = 1 + int(material != "parts") + int(not skill) + int(retail) * timing.TRADE_HOURS
    if p.labor + t.charged < hours:
        raise Invalid("Insufficient time to work on this tool")
    return Batch(
        worker=n,
        skill="repair",
        account=n,
        town=p.town,
        hours=hours,
        rank=quality,
        station=name,
        equipment_source=tool.source,
        improvised=material != "parts",
        inputs={material: qty},
        detail=material,
        providers={material: stock} if retail else {},
    )


def consider(w: World, n: str, key: str) -> Task | None:
    """Compare useful life per hour, conserving cash for equal methods and imminent meals."""
    p = w.people[n]
    choices: list[tuple[Task, Batch, int]] = []
    for task in (
        Task(actor=n, verb="repair", item=key, routine=True),
        Task(actor=n, verb="repair", item=key, routine=True, materials="market"),
    ):
        try:
            batch = plan(w, task, starting=True)
        except Invalid:
            continue
        price = task.holds.get(n, {}).get("coins", 0)
        if price and p.hunger and p.coins - price < 3:
            continue
        choices.append((task, batch, price))
    if not choices:
        return None
    job, batch, cost = max(choices, key=lambda row: ((1 + row[1].rank) / row[1].hours, -row[2]))
    job.decision = w.emit(
        n,
        "repair decision",
        f"{n} chose {batch.detail} from {job.materials} supplies to restore {key}.",
        choice=job.materials,
        audience=[n],
        causes=[batch.equipment_source],
        changes={"cost": cost, "hours": batch.hours, "quality": batch.rank, "methods": len(choices)},
    )
    return job


def complete(w: World, t: Task) -> None:
    t.require_completion(w)
    b = t.batch
    if not b or b != plan(w, t):
        raise Invalid("The equipment or repair requirements changed.")
    n, name = t.actor, t.item
    material = b.detail
    qty = b.inputs[material]
    prior_sale = 0
    if t.quote:
        exchange.spot(w, n, material, qty, True, order=t.quote)
        prior_sale = w.serial
    tool = w.economy.assets[name]
    consume(w, n, material, qty)
    prior = tool.condition
    tool.maker = n
    tool.quality = b.rank
    tool.original = tool.condition = 4 + 4 * b.rank
    w.people[n].labor -= b.hours - t.charged
    if material == "parts":
        make(w, n, "scrap", 1)
    tool.source = w.emit(
        n,
        "repair",
        f"{n} restored {name} with {material} for {b.hours} hours.",
        skill="repair",
        causes=[tool.source, prior_sale],
        changes={"hours": -b.hours, material: -qty, "condition": tool.condition - prior},
    )
    if b.improvised:
        increase(w.economy.markets[b.town].fallback, "repair with " + material, 1)
    production.learn(
        w, n, "repair", tool.tool + " with " + material, 1 + int(b.improvised), cause=tool.source
    )
