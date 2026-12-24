"""Daily evidence at the person and town scale. Research records are not public facts."""

from ..domain import development
from ..domain.accounts import increase
from ..domain.presence import can_work, tool_here
from ..domain.resources import Access, Exposure, KitchenStep, Stores, Totals
from ..domain.state import DAY, H, World
from . import mandates, needs, production, shifts, sources, timing, water


def marker(w: World, *, close: bool = False) -> None:
    """Freeze the actual workday endpoints separately from overnight settlement."""
    e = w.economy
    if close:
        e.previous_morning = e.morning
    record = {}
    for town in w.towns:
        residents = [k for k in w.living() if k not in w.travel and w.people[k].town == town]
        record[town] = stocktake(w, town, residents, until=w.at if close else (w.day + 1) * DAY)
    if close:
        e.closing = record
    else:
        e.morning = record


def before_meals(w: World) -> None:
    """Count the stores the first ordinary sitting actually faces, before orders are placed."""
    w.economy.before_meals = {
        town: stocktake(
            w, town, [n for n in w.living() if n not in w.travel and w.people[n].town == town]
        )
        for town in w.towns
    }


def stocktake(w: World, town: str, names: list[str], *, until: int | None = None) -> Stores:
    """One conservative market kitchen schedule, with no borrowing or future freight."""

    e = w.economy
    shop = town + " market"
    deadline = (w.day + 1) * DAY if until is None else until
    held: dict[str, int] = {}
    promised = 0
    for task in w.tasks.values():
        if task.town != town:
            continue
        promised += max(0, task.due - w.at + H - 1) // H
        if task.batch:
            for goods in task.batch.supplies().values():
                for item, qty in goods.items():
                    increase(held, item, qty)
    inv = e.stock[shop]
    quote = e.markets[town].prices["food"]
    people = [w.people[k] for k in names]
    workers = [
        p
        for p in people
        if can_work(w, p.name) and p.name not in w.suspended and (p.name != w.player or w.routines)
    ]
    homes = {p.home for p in people if p.home in e.homes and e.homes[p.home].town == town}
    pantries = sum(e.stock[h + " pantry"].get("food", 0) for h in homes)
    spring = e.land[town].resources["water"]
    pending: dict[str, int] = {}
    earliest = -1
    for lot in e.freight:
        if lot.buyer == shop:
            increase(pending, lot.item, lot.units)
            if earliest < 0 or lot.due < earliest:
                earliest = lot.due
    meal, fish = inv["flour"], inv["fish"]
    wet = water.available(w, town)
    if sources.priority(w, town):
        wet = max(0, wet - sources.claims(w, town))
    process_water = wet
    # This is one possible use of the available labor. No intent is inferred.
    # Wait for milled flour to arrive before quoting a dependent batch.
    stock = inv.copy()
    planned: list[KitchenStep] = []
    millers = cooks = 0
    payroll = mandates.authority(w, town)
    remaining = payroll.limit - payroll.committed if payroll else 0
    occupied = set(e.occupied)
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
        tool = e.assets.get(e.tools.get(person.name, ""))
        usable = bool(
            tool
            and tool.owner == person.name
            and tool_here(w, person.name, tool)
            and tool.condition
            and e.tools[person.name] not in occupied
        )
        millers += int(hours >= production.labor_cost("grind", 0, not (usable and role == "grind")))
        cooks += int(hours >= production.labor_cost("hearth", 0, False))
        if not remaining or not (stock["fuel"] or stock.get("straw", 0) >= 2) or not hours:
            continue
        methods: tuple[str, ...] = ("bake", "hearth", "roast")
        if (
            index + 1 < len(ordered)
            and role == "grind"
            and not stock["flour"] + stock["fish"]
            and deadline - w.at >= 6 * H
        ):
            methods = ("grind", *methods)
        for method in methods:
            b = production.plan(w, person.name, method, shop, projected=stock)
            if not b or b.station in occupied or b.hours > hours or b.raw.get("water", 0) > wet:
                continue
            if not shifts.offer(w, b) or b.wage > remaining:
                continue
            start = flour_ready if "flour" in b.inputs else w.at
            finish = start + b.hours * H
            if finish > deadline:
                continue
            if b.station:
                occupied.add(b.station)
            supplies = b.supplies()[shop]
            wet -= b.raw.get("water", 0)
            remaining -= b.wage
            for k, v in supplies.items():
                stock[k] -= v
            for k, v in b.outputs.items():
                stock[k] += v
            if "flour" in b.outputs:
                flour_ready = finish
            planned.append(
                KitchenStep(
                    worker=person.name,
                    skill=method,
                    begin=start,
                    finish=finish,
                    station=b.station,
                    inputs=supplies,
                    outputs=b.outputs,
                    water=b.raw.get("water", 0),
                    wage=b.wage,
                )
            )
            break
    processed = stock["food"] - inv["food"]
    limits = []
    if not payroll:
        limits.append("no hiring authority")
    if deadline - w.at < 2 * H:
        limits.append("no preparation window")
    if not inv["food"]:
        limits.append("empty ready stores")
    if not inv["grain"] + meal + fish:
        limits.append("no ingredients")
    if not workers:
        limits.append("no workers")
    if not cooks:
        limits.append("no cook")
    if not millers and inv["grain"]:
        limits.append("no miller")
    if inv["fuel"] + inv.get("straw", 0) // 2 == 0:
        limits.append("no fuel")
    if not process_water:
        limits.append("no process water")
    if any(w.blocked.get(k, 0) > w.day for k in ("outside", "road", "grain", "flour")):
        limits.append("route restricted")
    if earliest > w.at:
        limits.append("cargo pending")
    return Stores(
        at=w.at,
        until=deadline,
        held=held,
        promised_hours=promised,
        kitchen=planned,
        timely=(inv["food"] if w.at + H + 60 * timing.MINUTES["eat"] <= deadline else 0)
        + sum(
            step.outputs.get("food", 0)
            for step in planned
            if step.finish + H + 60 * timing.MINUTES["eat"] <= deadline
        ),
        intended=sum(e.rations.get(n, needs.requirement(w, n)) for n in names),
        carried=sum(p.inventory.get("food", 0) for p in people),
        day=w.day,
        population=len(people),
        dependents=sum(p.age < 12 for p in people),
        workers=len(workers),
        hours=sum(p.labor for p in workers),
        ill=sum(p.sick_until > w.day or p.danger_since >= 0 for p in people),
        food=inv["food"],
        pantries=pantries,
        grain=inv["grain"],
        flour=meal,
        fish=fish,
        seed=e.stock[town + " seed"].get("grain", 0),
        fuel=inv["fuel"],
        reserve=sum(e.jar.get(k, 0) for k in names) + sum(e.cisterns.get(h, 0) for h in homes),
        water=spring.stock,
        withdrawals=spring.drawn,
        spoiled=e.markets[town].food_loss,
        pending=pending,
        first_delivery=earliest,
        price=quote,
        cash=e.cash[shop],
        claims=sum(p.arrears for p in people),
        purchasing_power=sum(p.coins // quote for p in people),
        millers=millers,
        cooks=cooks,
        processable=processed,
        ready=inv["food"] + processed,
        limits=limits,
    )


def tally(w: World, n: str, row: Exposure) -> None:
    e = w.economy
    e.required_meals += row.required
    e.missed_meals += row.missed
    e.drink_days += row.drink_required
    e.missed_drinks += row.missed_drinks
    e.ration_days += 1
    cohort = (
        "child" if row.age < 12 else "youth" if row.age < 18 else "elder" if row.age >= 65 else "adult"
    )
    for key in (
        "town:" + row.town,
        "home:" + row.home,
        "age:" + cohort,
        "wealth:" + row.wealth,
        "person:" + n,
    ):
        group = e.rollups.get(key)
        if group is None:
            e.rollups[key] = group = Totals()
        group.days += 1
        group.required += row.required
        group.eaten += row.eaten
        group.missed += row.missed
        group.drink_required += row.drink_required
        group.drank += row.drank
        group.missed_drinks += row.missed_drinks


def limits(
    w: World, n: str, required: int, intended: int, missed: int, dry: int, access: Access | None = None
) -> list[str]:
    p = w.people[n]
    e = w.economy
    t = p.town
    out = []
    if missed:
        if n in w.travel:
            out.append("travel stores")
        elif not w.manages_needs(n):
            out.append("no meal order")
        elif intended < required:
            out.append("ration")
        else:
            if access:
                seen = access.market
                if seen is None:
                    out.append("market not visited")
                elif (short := required - seen.private - seen.consumed) > 0:
                    if seen.stock < 1:
                        out.append("empty ready stores")
                    elif seen.stock < short:
                        out.append("short ready stores")
                    if seen.funds < seen.price:
                        out.append("unaffordable")
                    elif seen.funds < seen.price * short:
                        out.append("partly affordable")
                if not access.able:
                    out.append("unable to work")
                out.extend(x for x in access.limits if x not in out)
            if p.home in e.homes and not e.homes[p.home].pooled:
                out.append("unshared stores")
            if t in e.before_meals:
                out.extend(
                    x for x in e.before_meals[t].limits if x not in out and x != "empty ready stores"
                )
            if not out:
                out.append("unresolved")
    if dry:
        out.extend(e.water_obstacles.get(n, []))
        out.append(e.water_limits.get(n, "travel stores" if n in w.travel else "no drink"))
    return out


def settle(
    w: World,
    n: str,
    required: int,
    intended: int,
    eaten: int,
    drank: int,
    coins: int,
    access: Access | None = None,
) -> None:
    p = w.people[n]
    e = w.economy
    missed = max(0, required - eaten)
    dry = 1 - drank
    p.hunger = p.hunger + missed if missed else max(0, p.hunger - 2)
    p.thirst = p.thirst + 1 if dry else max(0, p.thirst - 1)
    sick = p.sick_until > w.day or p.danger_since >= 0
    food_risk = n in e.danger
    water_risk = n in e.dehydrated
    prior = e.exposures.get(n)
    obstacles = limits(w, n, required, intended, missed, dry, access) if missed or dry else []
    price = e.markets[p.town].prices["food"]
    row = Exposure(
        day=w.day,
        town=p.town,
        home=p.home,
        age=p.age,
        wealth="short"
        if coins < price * required
        else "day"
        if coins < price * required * 7
        else "week",
        required=required,
        intended=intended,
        sheltered=p.clothing.sheltered,
        clothing=p.clothing.condition,
        cold_hours=p.clothing.fatigue,
        rest=p.recovery.model_copy(),
        cared_hours=p.care_hours if p.care_day == w.day - 1 else 0,
        eaten=eaten,
        drink_required=1,
        drank=drank,
        delivered_by=e.delivered_by.get(n, "") if drank else "",
        missed=missed,
        missed_drinks=dry,
        hunger=p.hunger,
        thirst=p.thirst,
        ill=sick,
        health=p.health,
        traveler=n in w.travel or n in e.travelers,
        access=access,
        prior_health=p.health,
        limits=obstacles,
    )
    e.exposures[n] = row
    tally(w, n, row)
    source = e.aid_source.pop(n, 0) or (
        access.requests[-1] if access and access.requests else e.travelers.get(n, 0)
    )
    for kind, counter, balance, active in (
        ("food", e.danger, p.hunger, food_risk),
        ("water", e.dehydrated, p.thirst, water_risk),
    ):
        if balance > 0 and not active:
            audience = [n]
            if (
                p.guardian
                and p.guardian not in w.travel
                and n not in w.travel
                and w.people[p.guardian].town == p.town
            ):
                audience.append(p.guardian)
            row.source = counter[n] = w.emit(
                n,
                "starvation risk" if kind == "food" else "thirst risk",
                f"{n} is short of {kind}. Continued deprivation threatens serious harm and death.",
                audience=audience,
                urgent=True,
                until=w.at + DAY,
                causes=[source],
                changes={"missed": missed, "dry": dry, "hunger": p.hunger, "thirst": p.thirst},
            )
            if n != w.player:
                development.interpret(
                    p,
                    row.source,
                    w.at,
                    "access to " + kind,
                    -1,
                    "worried",
                    f"I ran short of {kind}.",
                    lasting=True,
                )
            if p.danger_since < 0:
                p.danger_event = row.source

        elif balance == 0 and active:
            if p.danger_event == counter[n]:
                p.danger_event = p.illness_source if p.danger_since >= 0 else 0
            row.source = w.emit(
                n,
                "recovered",
                f"{n} has recovered from the {kind} shortage.",
                causes=[counter.pop(n), source, e.injury.get(n, 0)],
            )
            if n != w.player:
                development.interpret(
                    p,
                    row.source,
                    w.at,
                    "access to " + kind,
                    1,
                    "relieved",
                    f"I have enough {kind} again.",
                )
    if not p.hunger and not p.thirst:
        if e.impairment.get(n, 0) and not sick:
            gain = min(1 + int(p.care_day >= w.day - 1), e.impairment[n], 100 - p.health)
            p.health += gain
            e.impairment[n] -= gain
            row.health = p.health
            if not e.impairment[n] or p.health == 100:
                e.injury.pop(n, None)
                e.impairment.pop(n, None)
        return
    if (missed or dry) and (
        prior is None or prior.limits != obstacles or not prior.missed + prior.missed_drinks
    ):
        row.source = w.emit(
            n,
            "shortage causes",
            f"{n} missed {missed} portions and {dry} drinks.",
            audience=[],
            causes=[e.danger.get(n, 0), e.dehydrated.get(n, 0), source],
            changes={"missed": missed, "dry": dry, **{x: 1 for x in obstacles}},
        )
    vulnerability = int(sick) + int(p.age < 5 or p.age >= 70) + int(p.health < 30)
    if food_risk and missed and p.hunger >= 6:
        row.food_injury = missed * 2 + 4 * int(p.hunger >= 12) + vulnerability
    if water_risk and dry and p.thirst >= 2:
        row.water_injury = 10 + 4 * int(p.thirst >= 4) + vulnerability
    injury = min(p.health, row.food_injury + row.water_injury)
    if not injury:
        return
    row.harm = injury
    row.mechanism = (
        "mixed" if row.food_injury and row.water_injury else "water" if row.water_injury else "food"
    )
    p.health -= injury
    row.health = p.health
    increase(e.impairment, n, injury)
    row.source = e.injury[n] = w.emit(
        n,
        "malnutrition",
        f"{n} lost strength from "
        + (
            "lack of food and water."
            if row.food_injury and row.water_injury
            else "thirst."
            if row.water_injury
            else "hunger."
        ),
        causes=[
            e.danger.get(n, 0),
            e.dehydrated.get(n, 0),
            row.source,
            e.injury.get(n, 0),
            p.illness_source if sick else 0,
            source,
        ],
        urgent=True,
        changes={
            "health": -injury,
            "hunger": p.hunger,
            "thirst": p.thirst,
            "food injury": row.food_injury,
            "water injury": row.water_injury,
            "ill": int(sick),
        },
    )

    if not p.health:
        from .kin import death

        kind = row.mechanism
        increase(e.deaths_by_cause, kind, 1)
        e.hunger_deaths += 1
        e.markets[p.town].casualties += 1
        p.danger_event = row.source
        death(w, n, "deprivation", cause=row.source)
