"""Community economy. Public state transitions and observer reports."""

from __future__ import annotations

from . import accounts, exchange, freight, production, provision, shelter
from .accounts import consume as consume
from .accounts import endow as endow
from .accounts import totals
from .accounts import transfer as transfer
from .production import can_work as can_work
from .production import chart, equip
from .production import trade as trade
from .resources import Field, Home, Market
from .state import DATA, TOWNS, Invalid, World


def settle(w: World, n: str, town: str, home: str) -> None:
    p = w.people[n]
    e = w.economy
    if home and home not in e.homes:
        e.homes[home] = Home(town=town, delegate=n, owner=n)
        e.cash[home + " pantry"] = 0
        e.stock[home + " pantry"] = {}
        shelter.build(w, home, n)
    e.pledge.setdefault(n, p.traits.get("independence", 50) < 90)
    e.enrollment[n] = w.day


def inherit(w: World, n: str, heir: str) -> None:
    p = w.people[n]
    e = w.economy
    # An unclaimed worker's right to pay lapses. An employer's estate passes
    # open obligations to its successor. Rights against oneself cancel.
    for payer, claims in e.arrears.items():
        amount = claims.pop(n, 0)
        if amount:
            p.arrears -= amount
            if heir and payer != heir:
                accounts.increase(claims, heir, amount)
                w.people[heir].arrears += amount
            else:
                accounts.increase(e.lapsed, n, amount)
    for worker, amount in e.arrears.pop(n, {}).items():
        if heir and heir != worker:
            accounts.increase(e.arrears.setdefault(heir, {}), worker, amount)
        else:
            w.people[worker].arrears -= amount
            accounts.increase(e.lapsed, worker, amount)
    for pad in e.fields.values():
        if pad.owner == n:
            pad.owner = heir or pad.town
    for asset in e.assets.values():
        if asset.owner == n:
            asset.owner = heir or asset.town
    for home in e.homes.values():
        if home.owner == n:
            home.owner = heir or home.town
        if home.delegate == n:
            home.delegate = heir
    for market in e.markets.values():
        if market.delegate == n:
            market.delegate = heir
    e.danger.pop(n, None)


def initialize(w: World) -> None:
    e = w.economy
    if e.opening:
        raise Invalid("The regional balance is already open")
    e.cash["outside"] = 160000
    e.stock["outside"] = {
        "parts": 2400,
        "grain": 18000,
        "flour": 24400,
        "fuel": 6000,
        "wood": 1000,
        "ore": 2000,
        "food": 400,
    }
    e.demand = {
        "boards": 14000,
        "cloth": 9000,
        "wool": 5000,
        "fish": 5000,
        "parts": 10000,
        "grain": 6000,
    }
    homes = {
        r[0]: r
        for r in (line.split("|") for line in (DATA / "living/homes.txt").read_text().splitlines()[1:])
    }
    for town in w.towns:
        coast = town == TOWNS[0]
        e.land[town] = chart(town)
        e.markets[town] = Market(delegate="Mira" if coast else "Odo")
        e.cash[town + " market"] = 1850
        e.stock[town + " seed"] = {}
        e.stock[town + " market"] = {
            "grain": 4300 if coast else 5500,
            "flour": 60,
            "food": 120,
            "fish": 0,
            "wool": 12,
            "wood": 30,
            "ore": 8,
            "parts": 3,
            "fuel": 28,
            "boards": 3,
            "scrap": 1,
            "cloth": 5,
        }
    for n, p in w.people.items():
        specialty = trade(p.work)
        if specialty != "home":
            p.skills.setdefault(specialty, min(4, 1 + p.age // 14))
        if specialty == "till":
            e.fields[n + " plot"] = Field(town=p.town, owner=n, strips=4 if p.town == TOWNS[0] else 5)
        p.inventory["food"] = 3 + len(n) % 5
        p.coins = 3 + int(p.age >= 18) * (8 + sum(map(ord, n)) % 13)
        settle(w, n, p.town, p.home)
        equip(w, n)
    for name, home in e.homes.items():
        _, members, style, rent, _venue = homes[name]
        home.delegate = members.split()[0]
        home.pooled = style == "pooled"
        home.rent = int(rent)
        home.owner = ("Ada" if home.town == TOWNS[0] else "Hugh") if home.rent else home.delegate
        if w.edition == "E2":
            e.assets[name + " roof"].owner = home.owner
        if home.pooled:
            e.stock[name + " pantry"] = {"food": len(members.split()) * 2}
            e.cash[name + " pantry"] = 8
    e.opening = totals(w)
    for town in w.towns:
        freight.post(w, town, sum(p.town == town for p in w.people.values()))


VERBS = exchange.PARTIES | {
    "work",
    "repair",
    "salvage",
    "experiment",
    "buy",
    "sell",
    "store",
    "retrieve",
    "ship",
    "ration",
    "eat",
}


def daily(w: World) -> None:
    """Settle once per elapsed day, regardless of the clock's checkpoint cadence."""
    e = w.economy
    if e.last_day >= w.day:
        return
    e.last_day = w.day
    if not w.day % 30:
        # Personal reserves and shared pantries have smaller, less frequently
        # opened stores. Both lose surplus or perishable stock.
        for label, home in e.homes.items():
            provision.decay(e.stock[label + " pantry"], home.capacity, e.spoiled, w.day)
        for resident in w.people.values():
            if resident.alive:
                provision.decay(resident.inventory, 18, e.spoiled, w.day)
    by_town: dict[str, list[str]] = {town: [] for town in w.towns}
    groups: dict[str, list[str]] = {}
    travelers = []
    for n in w.living():
        p = w.people[n]
        if n in w.travel:
            travelers.append(n)
            continue
        by_town[p.town].append(n)
        if p.home in e.homes:
            groups.setdefault(p.home, []).append(n)
    shelter.weather(w, groups)
    freight.receive(w)
    exchange.contracts(w)
    if not w.day % 7:
        exchange.pay_old_claims(w)
        for label, members in groups.items():
            provision.house(w, label, e.homes[label], members)
    exchange.defaults(w)
    for town, residents in by_town.items():
        m = e.markets[town]
        stock = e.stock[town + " market"]
        m.food_loss += provision.decay(stock, m.capacity, e.spoiled, w.day)
        production.renew(w, town)
        freight.post(w, town, len(residents))
        freight.draw_grain(w, town)
        if not residents:
            continue
        start = w.day % len(residents)
        names = residents[start:] + residents[:start]
        if w.day % 4 == 1:
            freight.orders(w, town)
        if not w.day % 7:
            provision.public_stores(w, town)
        for n in names:
            p = w.people[n]
            if p.age >= 65:
                exchange.claim(w, town, n, 2)
        # The reserve is in custody for this work shift only. It leaves the spring
        # permanently only when someone drinks. A short spring cannot be overdrawn.
        spring = e.land[town].resources["water"]
        policy = w.civic.service.get("water " + town, 0)
        held = min(len(names), spring.stock) if policy else 0
        spring.stock -= held
        try:
            provision.workday(w, town, names)
        finally:
            spring.stock += held
        if held and spring.stock < 2 * len(names):
            w.emit(
                "",
                "drinking reserve",
                f"{town} set aside {held} measures from the spring before work.",
                town=town,
                public=True,
                causes=[policy],
                changes={"set aside": held},
            )
        m.throughput = max(0, stock["food"] - len(residents) * 3) // 8
        for n in names:
            p = w.people[n]
            if p.alive and not p.away:
                provision.nourish(w, n, groups.get(p.home, []))
        if w.day % 7 == 0:
            for n in names:
                p = w.people[n]
                if not p.alive or n == w.player:
                    continue
                if (
                    p.coins > 22
                    and stock["cloth"]
                    and exchange.spot(w, n, "cloth", 1, True, routine=True)
                ):
                    consume(w, n, "cloth", 1)
                if p.inventory.get("grain", 0) > 40:
                    exchange.spot(
                        w, n, "grain", min(14, p.inventory["grain"] - 40), False, routine=True
                    )
        if w.day % 30 == 0 and m.delegate:
            w.emit(
                m.delegate,
                "market report",
                f"{town} has {stock['food']} portions and {stock['grain']} grain.",
                town=town,
                public=True,
                changes={"food": stock["food"], "grain": stock["grain"], "price": m.prices["food"]},
            )
    for n in travelers:
        provision.nourish(w, n, [])


def perform(w: World, n: str, verb: str, item: str, target: str, units: int) -> bool:
    if verb not in VERBS:
        return False
    if n not in w.people or type(units) is not int or units <= 0:
        raise Invalid("Choose a resident and a positive amount")
    p = w.people[n]
    e = w.economy
    if not p.alive or p.away or n in w.travel:
        raise Invalid("The person is not here")
    if verb == "eat":
        provision.eat(w, n, units)
        return True
    if not can_work(w, n):
        raise Invalid("No available working time")
    if verb in exchange.PARTIES:
        exchange.counterpart(w, n, verb, item, target, units)
    elif verb == "work":
        skill = item or trade(p.work)
        if skill not in production.TASKS or units != 1:
            raise Invalid("Choose a single familiar kind of work")
        if skill == trade(p.work) and e.days_worked.get(n) != w.day:
            hours = provision.output(w, n, skill, routine=False, requested=target)
        elif skill in {"guard", "service", "trade", "haul"}:
            raise Invalid("No further paid shift available")
        else:
            hours = production.produce(w, n, skill, n, requested=target)
        if not hours:
            raise Invalid("Not enough time, materials or access for this work")
    elif verb in {"buy", "sell"}:
        exchange.spot(w, n, item, units, verb == "buy")
        p.labor -= 1
    elif verb in {"store", "retrieve"}:
        home = e.homes.get(p.home)
        if not home or home.town != p.town or not home.pooled:
            raise Invalid("No shared household store here")
        pantry = p.home + " pantry"
        if verb == "retrieve":
            if n != home.delegate and (
                item != "food" or units > 4 or units + home.reserve > e.stock[pantry].get("food", 0)
            ):
                raise Invalid("No authority for that withdrawal")
            transfer(w, pantry, n, item, units)
        else:
            transfer(w, n, pantry, item, units)
        w.emit(
            n,
            "household store",
            f"{n} chose to {verb} {units} {item}.",
            changes={item: units if verb == "retrieve" else -units},
        )
        p.labor -= 1
    elif verb == "ration":
        if units > 4:
            raise Invalid("Daily ration must be one to four meals")
        e.rations[n] = units
        w.emit(n, "rations", f"{n} set aside {units} meals a day.", changes={"portions": units})
    elif verb == "repair":
        if w.edition == "E2" and item in {"roof", p.home + " roof"}:
            shelter.mend(w, n)
        else:
            production.mend(w, n, item, n)
    elif verb == "salvage":
        production.salvage(w, n, item, target)
    elif verb == "experiment":
        production.experiment(w, n, item)
    else:
        freight.ship(w, n, target, item, units)
    return True


def check(w: World) -> None:
    accounts.verify(w)
    e = w.economy
    if e.land.keys() != set(w.towns) or e.markets.keys() != set(w.towns):
        raise Invalid("Missing regional resources")
    for town, land in e.land.items():
        if sum(f.strips for f in e.fields.values() if f.town == town) > land.farmland:
            raise Invalid("Land assigned twice")
        for body in land.resources.values():
            if (
                not 0 <= body.stock <= body.limit
                or body.stock != body.limit + body.recovered - body.drawn
            ):
                raise Invalid("Unbalanced natural reserve")
    if any(
        x.strips <= 0
        or not 0 <= x.sown <= x.strips
        or x.town not in w.towns
        or not 0 <= x.soil <= 100
        or x.owner not in w.people
        and x.owner not in w.towns
        for x in e.fields.values()
    ):
        raise Invalid("Invalid holding")
    if any(
        not 0 <= x.condition <= x.original
        or x.maker not in w.people
        or x.source > w.serial
        or x.owner not in w.people
        and x.owner not in w.towns
        for x in e.assets.values()
    ):
        raise Invalid("Invalid tool")
    if w.edition == "E2" and any(
        label + " roof" not in e.assets or e.assets[label + " roof"].tool != "roof" for label in e.homes
    ):
        raise Invalid("Missing roof")
    if any(x.source > w.serial for x in e.freight) or any(q < 0 for q in e.demand.values()):
        raise Invalid("Invalid outside order")


def market(w: World, town: str) -> dict[str, object]:
    e = w.economy
    m = e.markets[town]
    key = town + " market"
    return {
        "stock": dict(e.stock[key]),
        "prices": dict(m.prices),
        "bids": dict(m.bids),
        "cash": e.cash[key],
        "shortages": dict(m.unfilled),
        "output": dict(m.output),
        "fallback": dict(m.fallback),
        "reserves": {k: x.stock for k, x in e.land[town].resources.items()},
        "seed_grain": e.stock[town + " seed"].get("grain", 0),
        "spoiled_meals": m.food_loss,
        "earnings": e.payroll.get(key, 0),
        "arrears": sum(e.arrears.get(key, {}).values()),
    }


def report(w: World) -> dict[str, object]:
    e = w.economy
    return {
        "towns": {town: market(w, town) for town in w.towns},
        "totals": totals(w),
        "opening": dict(e.opening),
        "created": dict(e.produced),
        "consumed": dict(e.consumed),
        "spoiled": dict(e.spoiled),
        "endowments": dict(e.endowed),
        "outside": dict(e.stock["outside"]),
        "outside_coins": e.cash["outside"],
        "freight": [x.model_dump() for x in e.freight],
        "routes": dict(e.routes),
        "deliveries": dict(e.deliveries),
        "lost_crops": e.lost_crops,
        "nutrition_days": e.ration_days,
        "missed_meals": e.missed_meals,
        "deprivation_deaths": e.hunger_deaths,
        "public_relief": dict(e.relief),
        "pending_wages": sum(p.arrears for p in w.people.values()),
        "lapsed_claims": sum(e.lapsed.values()),
        "labor": dict(e.work),
    }
