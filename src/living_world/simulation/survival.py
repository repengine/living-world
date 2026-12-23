"""Daily evidence at the person and town scale. Research records are not public facts."""

from ..domain.accounts import increase
from ..domain.resources import Access, Exposure, Stores, Totals
from ..domain.state import DAY, World
from . import production, water


def stocktake(w: World, town: str, names: list[str]) -> Stores:
    """One conservative market kitchen schedule, with no borrowing or future freight."""
    e = w.economy
    shop = town + " market"
    inv = e.stock[shop]
    quote = e.markets[town].prices["food"]
    people = [w.people[k] for k in names]
    workers = [
        p
        for p in people
        if production.can_work(w, p.name)
        and p.name not in w.tasks
        and (p.name != w.player or w.routines)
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
    if water.priority(w, town):
        wet = max(0, wet - water.claims(w, town))
    process_water = wet
    stock = inv.copy()
    millers = cooks = 0
    for index, person in enumerate(sorted(workers, key=lambda p: p.claim_order)):
        hours = person.labor
        role = production.trade(person.work)
        tool = e.assets.get(e.tools.get(person.name, ""))
        usable = bool(tool and tool.owner == person.name and tool.town == town and tool.condition)
        millers += int(hours >= production.labor_cost("grind", 0, not (usable and role == "grind")))
        cooks += int(hours >= production.labor_cost("hearth", 0, False))
        if not (stock["fuel"] or stock.get("straw", 0) >= 2):
            continue
        recipes = (
            ("grind", "hearth")
            if index + 1 < len(workers) and role == "grind" and not stock["flour"] + stock["fish"]
            else ("bake", "hearth", "roast")
        )
        for name in recipes:
            level = min(5, person.skills.get(name, 0) + int(name in e.methods.get(person.name, [])))
            equipped = usable and role == name
            if hours < production.labor_cost(name, level, name in production.TOOLS and not equipped):
                continue
            batch = production.recipe(name, level, equipped, stock)
            if not batch:
                continue
            inputs, outputs, raw, _detail = batch
            if wet < raw.get("water", 0) or any(v > stock.get(k, 0) for k, v in inputs.items()):
                continue
            wet -= raw.get("water", 0)
            for k, v in inputs.items():
                stock[k] -= v
            for k, v in outputs.items():
                stock[k] += v
            break
    processed = stock["food"] - inv["food"]
    limits = []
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
    if earliest > w.day:
        limits.append("cargo pending")
    return Stores(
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


def limits(w: World, n: str, missed: int, dry: int, access: Access | None = None) -> list[str]:
    p = w.people[n]
    e = w.economy
    t = p.town
    out = []
    if missed:
        if n in w.travel:
            out.append("travel stores")
        elif not w.manages_needs(n):
            out.append("no meal order")
        elif e.rations.get(n, 4) < (2 if p.age < 8 else 3):
            out.append("ration")
        else:
            if access:
                if access.stock < 1:
                    out.append("empty ready stores")
                elif access.stock < max(0, (2 if p.age < 8 else 3) - access.private):
                    out.append("short ready stores")
                if access.funds < access.price:
                    out.append("unaffordable")
                elif access.funds < access.price * max(0, (2 if p.age < 8 else 3) - access.private):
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
    obstacles = limits(w, n, missed, dry, access) if missed or dry else []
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
        eaten=eaten,
        drink_required=1,
        drank=drank,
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
