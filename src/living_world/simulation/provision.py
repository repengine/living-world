"""Licensed work, alternative techniques, household relief and settlement of daily nutrition."""

from __future__ import annotations

from ..domain.accounts import cash, consume, increase, transfer
from ..domain.resources import Batch, Home
from ..domain.state import Invalid, World
from . import freight, production, survival, water
from .exchange import claim, spot
from .social import react
from .water import depart as depart


def relief_limit(w: World, town: str) -> int:
    """At most one perishable portion in eight. This competes with paid sales."""
    e = w.economy
    donor = e.markets[town].delegate
    if not freight.present(w, town, donor):
        return 0
    explicit = w.signatures.get("meal offer " + town)
    if explicit is not None and explicit.lstrip("-") == donor:
        willing = explicit == donor
    else:
        willing = (
            donor != w.player
            and e.donate.get(donor, False)
            and w.people[donor].traits.get("empathy", 50) >= 40
        )
    return e.stock[town + " market"]["food"] // 8 if willing else 0


def decay(stores: dict[str, int], capacity: int, losses: dict[str, int], day: int) -> int:
    """Deterioration accelerates outside covered storage."""
    lost = 0
    for k, limit, rate in (
        ("food", capacity, 8),
        ("fish", capacity // 8, 4),
        ("flour", capacity, 25),
        ("grain", capacity * 110, 65),
    ):
        qty = stores.get(k, 0)
        if not qty:
            continue
        loss = min(qty, max(0, qty - limit) // 3 + min(qty, limit) // rate)
        if k in {"flour", "grain"} and day % 30:
            continue
        if loss:
            stores[k] -= loss
            increase(losses, k, loss)
            if k == "food":
                lost += loss
    return lost


def wage(w: World, n: str, skill: str) -> tuple[str, int]:
    p = w.people[n]
    town = p.town
    key = town + " market"
    payer = town if skill == "guard" else key
    due = (
        4
        if skill == "guard"
        else 3 + int(p.skills.get(skill, 0) > 0) + int(p.skills.get(skill, 0) >= 3)
    )
    # As the local purse runs low the merchant offers a smaller wage. A day of work
    # already promised is still paid or carried in arrears.
    if skill in {"service", "haul", "trade"}:
        if w.treasury[town] > 600 and w.civic.leaders.get(town):
            payer = town
        elif cash(w, key) < 100:
            due = min(due, 3)
    if payer == key and cash(w, key) < 100:
        due = max(2, due - 1)
    if p.age < 18:
        due -= 1
    return payer, due


def output(
    w: World,
    n: str,
    skill: str,
    *,
    routine: bool = True,
    requested: str = "",
    batch: Batch | None = None,
    charged: int = 0,
) -> int:
    """One employer-paid shift. Additional private work uses the worker's own ingredients."""
    e = w.economy
    p = w.people[n]
    town = p.town
    key = town + " market"
    if batch is None:
        from . import livelihoods

        batch = production.plan(w, n, skill, key, requested)
        if not batch or not livelihoods.offer(w, batch):
            return 0
        livelihoods.accept(w, batch)
    if not batch.payer or not batch.employer:
        return 0
    hours = production.produce(
        w, n, skill, key, routine=routine, requested=requested, batch=batch, charged=charged
    )
    if not hours:
        return 0
    payer, due = batch.payer, batch.wage
    paid = claim(w, payer, n, due)
    increase(e.wages, n, paid)
    e.days_worked[n] = w.day
    increase(e.task_log.setdefault(n, {}), skill, 1)
    if not routine or n == w.player or paid < due:
        w.emit(
            n,
            "wage",
            f"{payer} paid {n} {paid} for {skill}.",
            changes={"earned": due, "coins": paid},
            causes=[batch.authority, p.routine.outcome],
        )
    return hours


def eligible(w: World, n: str, town: str) -> bool:
    return freight.present(w, town, n) and n not in w.tasks


def house(w: World, label: str, home: Home, members: list[str]) -> None:
    e = w.economy
    pool = label + " pantry"
    if not eligible(w, home.delegate, home.town) or home.delegate not in members:
        home.delegate = next((k for k in members if eligible(w, k, home.town)), "")
    if not home.delegate:
        return
    if home.pooled:
        for n in members:
            p = w.people[n]
            if (
                n == w.player
                or p.town != home.town
                or n in w.travel
                or p.age < 18
                or not e.pledge.get(n, False)
            ):
                continue
            if p.coins >= 14 and e.cash[pool] < 6 * len(members):
                transfer(w, n, pool, "coins", min(4, p.coins - 12))
            if p.inventory.get("food", 0) > 6 and e.stock[pool].get("food", 0) < home.capacity:
                transfer(w, n, pool, "food", 1)
    if home.rent and home.owner != home.delegate and w.day % 7 == 0:
        owner = home.owner
        payer = pool if home.pooled else home.delegate
        paid = min(cash(w, payer), home.rent)
        receiver = production.rent_account(w, home.town, home.delegate, owner) if paid else owner
        if paid:
            transfer(w, payer, receiver, "coins", paid)
        if paid < home.rent and owner in w.people:
            increase(w.people[home.delegate].debts, owner, home.rent - paid)
            e.loan_due.setdefault(home.delegate, {}).setdefault(owner, w.day + 7)
        if paid < home.rent or w.player in {owner, home.delegate}:
            w.emit(
                home.delegate,
                "rent",
                f"{label} paid {paid} of {home.rent} rent.",
                audience=[
                    k
                    for k in (home.delegate, receiver)
                    if k in w.people and w.people[k].town == home.town and k not in w.travel
                ],
                changes={"paid": paid, "unpaid": home.rent - paid},
            )


def public_stores(w: World, town: str) -> None:
    """Only the existing treasury surplus can finance public maintenance."""
    leader = w.civic.leaders.get(town, "")
    if w.treasury[town] <= 360 or not eligible(w, leader, town):
        return
    e = w.economy
    shop = town + " market"
    goods = e.stock[shop]
    expenditure = 0
    for item in ("boards", "cloth", "parts"):
        price = e.markets[town].prices[item]
        amount = min(max(0, goods[item] - 8), 8, (w.treasury[town] - 360) // price)
        if amount:
            transfer(w, town, shop, "coins", amount * price)
            consume(w, shop, item, amount)
            expenditure += amount * price
    if expenditure:
        increase(w.civic.construction, town, 1)
        w.emit(
            leader,
            "public work",
            f"Materials for public upkeep cost {expenditure} coins.",
            changes={"coins": -expenditure},
            town=town,
        )


def household_recourse(w: World, n: str, needed: int, members: list[str]) -> None:
    p = w.people[n]
    e = w.economy
    town = p.town
    price = e.markets[town].prices["food"]
    pool = p.home + " pantry"
    home = e.homes.get(p.home)
    if home and home.pooled and home.town == town:
        ready = min(e.stock[pool].get("food", 0), needed)
        if ready:
            transfer(w, pool, n, "food", ready)
        needed -= ready
        if needed and e.cash[pool] >= price:
            needed -= spot(w, n, "food", needed, True, payer=pool, routine=True)
    if needed and p.guardian and p.guardian != w.player and eligible(w, p.guardian, town):
        needed -= spot(w, n, "food", needed, True, payer=p.guardian, routine=True)
    # A merchant can extinguish a worker's own overdue claim in food at the
    # posted quote. Coin is never created and the claim cannot also be paid later.
    shop = town + " market"
    debt = e.arrears.get(shop, {})
    for creditor in (n, p.guardian):
        if not needed or debt.get(creditor, 0) < price:
            continue
        if creditor != n and (creditor == w.player or not eligible(w, creditor, town)):
            continue
        qty = min(needed, debt[creditor] // price, e.stock[shop]["food"])
        if qty:
            transfer(w, shop, n, "food", qty)
            debt[creditor] -= qty * price
            w.people[creditor].arrears -= qty * price
            if not debt[creditor]:
                del debt[creditor]
            if creditor not in e.in_kind or n == w.player:
                w.emit(
                    creditor,
                    "payment in kind",
                    f"{creditor} used part of the overdue pay for {n}'s meals.",
                    audience=[creditor, n],
                    changes={"food": qty, "debt": -qty * price},
                )
            increase(e.in_kind, creditor, qty)
            needed -= qty
    if needed and n != w.player and production.can_work(w, n):
        prior = p.inventory.get("food", 0)
        if any(p.inventory.get(k, 0) for k in ("grain", "fish", "flour")):
            production.produce(w, n, "hearth", n, routine=True)
        if p.inventory.get("food", 0) < prior + needed:
            production.produce(w, n, "gather", n, routine=True)
        needed = max(0, prior + needed - p.inventory.get("food", 0))
    if not needed:
        return
    for donor in members:
        q = w.people[donor]
        if (
            donor in {n, w.player}
            or not q.alive
            or q.town != town
            or q.away
            or donor in w.travel
            or q.age < 18
            or q.traits.get("empathy", 50) + q.traits.get("loyalty", 50) < 80
        ):
            continue
        qty = min(needed, max(0, q.inventory.get("food", 0) - 4))
        if qty:
            transfer(w, donor, n, "food", qty)
        elif q.coins >= price * needed + 6:
            qty = spot(w, n, "food", needed, True, payer=donor, routine=True)
        if qty:
            source = w.emit(
                donor,
                "food aid",
                f"{donor} provided {n} with {qty} portions.",
                movement=w.assistance(donor, n, "food", qty),
                audience=[donor, n],
                changes={"food": qty},
            )
            react(w, n, donor, "aid", source)
            needed -= qty
            if not needed:
                return
    # Available labor can be exchanged for a meal while sorting deliveries.
    if needed and n != w.player and e.stock[shop]["food"]:
        for worker in (n, p.guardian, *members):
            if (
                worker
                and worker != w.player
                and worker in w.people
                and w.people[worker].town == town
                and production.can_work(w, worker)
                and w.people[worker].labor >= 2
                and (worker in {n, p.guardian} or e.extra_shift.get(worker, False))
            ):
                qty = min(needed, e.stock[shop]["food"])
                transfer(w, shop, n, "food", qty)
                w.people[worker].labor -= 2
                increase(e.work, "packing", 2)
                increase(e.markets[town].fallback, "labor for food", qty)
                needed -= qty
                break
    # The local buying club can take a grain lot in exchange for cooked meals.
    if needed and p.inventory.get("grain", 0) >= needed and e.stock[shop]["food"] >= needed:
        transfer(w, n, shop, "grain", needed)
        transfer(w, shop, n, "food", needed)
        increase(e.markets[town].fallback, "grain barter", needed)
        return
    if (
        needed
        and w.treasury[town] >= price * needed
        and eligible(w, w.civic.leaders.get(town, ""), town)
    ):
        qty = spot(w, n, "food", needed, True, payer=town, routine=True)
        if qty:
            increase(e.relief, town, qty)
            needed -= qty
    # Under a merchant's relief pledge, food unlikely to survive the night
    # can go to applicants. This stock is finite and comes out of tomorrow's sale.
    merchant = e.markets[town]
    donor = merchant.delegate
    if needed and merchant.throughput and relief_limit(w, town):
        qty = min(needed, merchant.throughput, e.stock[shop]["food"])
        if qty:
            transfer(w, shop, n, "food", qty)
            merchant.throughput -= qty
            increase(merchant.fallback, "surplus relief", qty)
            if p.hunger >= 3 and n != donor:
                src = w.emit(
                    donor,
                    "food aid",
                    f"{donor} released spare portions to {n}.",
                    movement=w.assistance(donor, n, "food", qty),
                    audience=[donor, n],
                    changes={"food": qty},
                )
                react(w, n, donor, "aid", src)


def eat(w: World, n: str, units: int) -> None:
    if w.economy.eaten.get(n, 0) + units > 4:
        raise Invalid("Already fed for this day")
    consume(w, n, "food", units)
    increase(w.economy.eaten, n, units)
    w.emit(n, "meal", f"{n} ate {units} portions.", changes={"food": -units})


def nourish(w: World, n: str, members: list[str]) -> None:
    e = w.economy
    p = w.people[n]
    town = p.town
    funds = p.coins
    baseline = 2 if p.age < 8 else 3
    aim = e.rations.get(n, baseline)
    voluntary = n != w.player or w.routines
    present = n not in w.travel
    consumed = e.eaten.pop(n, 0)
    want = max(0, aim - consumed)
    if present and voluntary:
        stock = p.inventory.get("food", 0)
        if stock < want + 1 and p.coins:
            spot(w, n, "food", want + 1 - stock, True, routine=True)
        lack = want - p.inventory.get("food", 0)
        if lack > 0:
            household_recourse(w, n, lack, members)
    if voluntary:
        eat_now = min(want, p.inventory.get("food", 0))
        if eat_now:
            consume(w, n, "food", eat_now)
            consumed += eat_now
    if present and town not in e.competing:
        water.distribute(w, town, [n], {p.home: members})
    drank = e.drink_credit.pop(n, 0)
    if not drank and not present and water.from_store(w, n):
        drank = 1
    survival.settle(w, n, baseline, aim, consumed, drank, funds)


def fatigue(w: World, n: str) -> None:
    p = w.people[n]
    penalty = min(p.labor, p.hunger // 4 + p.thirst + w.economy.impairment.get(n, 0) // 20)
    if penalty:
        p.labor -= penalty
        increase(w.economy.work_lost, n, penalty)
