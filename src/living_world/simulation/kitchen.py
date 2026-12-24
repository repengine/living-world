"""Physical coverage from people at the counter. It neither hires them nor predicts consent."""

from ..domain import lots
from ..domain.presence import tool_here
from ..domain.resources import Batch, KitchenStep
from ..domain.state import DAY, H, Invalid, Person, World
from . import carriage, directions, equipment, geography, itineraries, production, shifts


def schedule(
    w: World,
    b: Batch,
    start: int,
    deadline: int,
    committed: frozenset[str],
) -> KitchenStep:
    """Time the same supply, work and delivery stops as an actual offer."""
    n = b.worker
    water = b.raw.get("water", 0)
    if geography.at_workplace(w, b):
        finish = processed = start + b.hours * H
        walking, effort, cart, drawn = 0, b.hours, "", water
        if finish > deadline:
            raise Invalid("Too little time to finish the shift.")
    else:
        chart = directions.preview(w, n)
        steps = carriage.route(w, b, routine=True, chart=chart, committed=committed)
        route = itineraries.estimate(w, n, steps, earliest=start, due=deadline, verify=chart)
        issue = steps[0].task
        assert issue and issue.verb == carriage.ISSUE
        cart = issue.cart
        processed, finish = route.completions[-2:]
        walking, effort = route.walking, route.effort
        site = directions.known(w, n, steps[-2].destination, chart)
        if carriage.water_trip(w, b, site, chart):
            drawn = sum(t.units for s in steps if (t := s.task) and t.verb == "carry")
        else:
            drawn = water
    return KitchenStep(
        worker=n,
        skill=b.skill,
        begin=start,
        processed=processed,
        finish=finish,
        walking=walking,
        effort=effort,
        cart=cart,
        station=b.station,
        inputs=b.supplies(consumed_only=True)[b.account],
        implements=b.implements,
        water=water,
        drawn=drawn,
        outputs=b.outputs,
        wage=b.wage,
    )


def still_good(w: World, shop: str, stock: dict[str, int], step: KitchenStep) -> bool:
    """Inputs already allocated to other shifts used the oldest stock first."""
    dates = w.economy.dates.get(shop, {})
    for item in step.inputs:
        if row := dates.get(item):
            used = w.economy.stock[shop][item] - stock[item]
            if lots.expired(row, step.processed // DAY) > used:
                return False
    return True


def coverage(
    w: World,
    town: str,
    workers: list[Person],
    deadline: int,
    wet: int,
    remaining: int,
) -> tuple[list[KitchenStep], int, int]:
    """One possible schedule, with no overlapping claims on carts or stations."""
    e = w.economy
    shop = town + " market"
    stock = e.stock[shop].copy()
    planned: list[KitchenStep] = []
    millers = cooks = 0
    occupied = set(e.occupied)
    returns: dict[str, int] = {}
    flour_ready = w.at
    ordered = sorted(
        workers,
        key=lambda p: (
            production.trade(p.work) != "grind",
            production.trade(p.work) != "bake",
            p.claim_order,
        ),
    )
    for index, person in enumerate(ordered):
        hours = min(person.labor, max(0, deadline - w.at) // H)
        role = production.trade(person.work)
        station = equipment.personal(w, person.name, "grind")
        tool = e.assets.get(station)
        usable = bool(
            tool
            and tool.owner == person.name
            and tool_here(w, person.name, tool)
            and tool.condition
            and station not in occupied
        )
        millers += int(hours >= production.labor_cost("grind", 0, not usable))
        cooks += int(hours >= production.labor_cost("hearth", 0, False))
        if not remaining or not (stock["fuel"] or stock.get("straw", 0) >= 2) or not hours:
            continue
        methods: tuple[str, ...] = ("bake", "hearth", "roast")
        if index + 1 < len(ordered) and role == "grind" and not stock["flour"] + stock["fish"]:
            methods = ("grind", *methods)
        for method in methods:
            b = production.plan(w, person.name, method, shop, projected=stock)
            if not b or b.station in occupied or b.hours > hours or b.worker in e.loads:
                continue
            if not shifts.offer(w, b) or b.wage > remaining:
                continue
            start = flour_ready if "flour" in b.inputs else w.at
            try:
                busy = frozenset(cart for cart, back in returns.items() if back > start)
                step = schedule(w, b, start, deadline, busy)
            except Invalid:
                continue
            if any(
                stock[item]
                < qty
                + sum(
                    previous.implements.get(item, 0) for previous in planned if previous.finish > start
                )
                for item, qty in step.implements.items()
            ):
                continue
            if step.drawn > wet or not still_good(w, shop, stock, step):
                continue
            if step.cart:
                returns[step.cart] = step.finish
            if b.station:
                occupied.add(b.station)
            wet -= step.drawn
            remaining -= b.wage
            for k, v in step.inputs.items():
                stock[k] -= v
            for k, v in step.outputs.items():
                stock[k] += v
            if "flour" in step.outputs:
                flour_ready = step.finish
            planned.append(step)
            break
    return planned, millers, cooks
