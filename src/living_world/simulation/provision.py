"""Licensed work, alternative techniques, household relief and settlement of daily nutrition."""

from __future__ import annotations

from ..domain.accounts import cash, consume, increase, transfer
from ..domain.resources import Access, Batch, Home
from ..domain.state import DAY, Invalid, World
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
    if (
        not routine
        or n == w.player
        or paid < due
        or "savings" in p.development.aims
        or "pay from " + payer in p.development.outlook
    ):
        from .exchange import pay_experience

        receipt = w.emit(
            n,
            "wage",
            f"{payer} paid {n} {paid} for {skill}.",
            changes={"earned": due, "coins": paid},
            causes=[batch.authority, p.routine.outcome],
        )
        pay_experience(w, n, payer, receipt, paid, due)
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
            e.loan_due.setdefault(home.delegate, {}).setdefault(owner, w.at + 7 * DAY)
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
    if w.treasury[town] <= 360 or leader == w.player or not eligible(w, leader, town):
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


def ledger(w: World, n: str) -> Access:
    p = w.people[n]
    e = w.economy
    return Access(
        price=e.markets[p.town].prices["food"],
        funds=p.coins,
        stock=e.stock[p.town + " market"]["food"] if n not in w.travel else 0,
        private=p.inventory.get("food", 0),
        willing=w.manages_needs(n),
        able=production.can_work(w, n),
    )


def private_recourse(w: World, n: str, needed: int, members: list[str], book: Access) -> int:
    """Settle available transfers only. Work must have taken place earlier."""
    p = w.people[n]
    e = w.economy
    town = p.town
    price = book.price
    pool = p.home + " pantry"
    home = e.homes.get(p.home)
    if home and home.pooled and home.town == town:
        book.pantry = min(e.stock[pool].get("food", 0), needed)
        if book.pantry:
            transfer(w, pool, n, "food", book.pantry)
            needed -= book.pantry
        if needed and e.cash[pool] >= price:
            book.household = spot(w, n, "food", needed, True, payer=pool, routine=True)
            needed -= book.household
    shop = town + " market"
    debt = e.arrears.get(shop, {})
    for creditor in (n, p.guardian):
        if not needed or debt.get(creditor, 0) < price:
            continue
        care = w.care_plans.get(n) if creditor != n else None
        if creditor != n and (
            creditor == w.player
            or not eligible(w, creditor, town)
            or n == w.player
            or not care
            or care.carer != creditor
            or care.settled
            or care.choice != "redeem earnings"
        ):
            continue
        qty = min(needed, debt[creditor] // price, e.stock[shop]["food"])
        if qty:
            transfer(w, shop, n, "food", qty)
            debt[creditor] -= qty * price
            w.people[creditor].arrears -= qty * price
            if not debt[creditor]:
                del debt[creditor]
            event = w.emit(
                creditor,
                "payment in kind",
                f"{creditor} used part of the overdue pay for {n}'s meals.",
                audience=[creditor, n],
                changes={"food": qty, "debt": -qty * price},
                causes=[care.decision] if care else [],
            )
            if care:
                care.delivery = event
                care.delivered += qty
                e.aid_source[n] = event
            book.requests.append(event)
            increase(e.in_kind, creditor, qty)
            book.earned += qty
            needed -= qty
    if needed:
        for donor in members:
            q = w.people[donor]
            if (
                donor in {n, w.player, p.guardian}
                or not eligible(w, donor, town)
                or q.traits.get("empathy", 50) + q.traits.get("loyalty", 50) < 80
            ):
                continue
            portions = min(needed, max(0, q.inventory.get("food", 0) - 4))
            if portions:
                transfer(w, donor, n, "food", portions)
            affordable = min(needed - portions, max(0, q.coins - 6) // price)
            if affordable:
                portions += spot(w, n, "food", affordable, True, payer=donor, routine=True)
            if portions:
                src = w.emit(
                    donor,
                    "food aid",
                    f"{donor} provided {n} with {portions} portions.",
                    movement=w.assistance(donor, n, "food", portions),
                    audience=[donor, n],
                    changes={"food": portions},
                )
                react(w, n, donor, "aid", src)
                book.given += portions
                book.requests.append(src)
                needed -= portions
                if not needed:
                    break
    if needed:
        qty = min(needed, p.inventory.get("grain", 0), e.stock[shop]["food"])
        if qty:
            transfer(w, n, shop, "grain", qty)
            transfer(w, shop, n, "food", qty)
            increase(e.markets[town].fallback, "grain barter", qty)
            book.bartered = qty
            needed -= qty
    return needed


def common_table(w: World, town: str, claims: dict[str, int], books: dict[str, Access]) -> None:
    """One portion per claimant per pass. Resume after the last actual share."""
    if not claims:
        return
    e = w.economy
    shop = town + " market"
    chair = w.civic.leaders.get(town, "")
    authorized = chair != w.player and eligible(w, chair, town)
    merchant = e.markets[town]
    donated = min(merchant.throughput, relief_limit(w, town))
    price = merchant.prices["food"]
    balance = w.treasury[town]
    stock = e.stock[shop]["food"]
    applicants = sorted(claims, key=lambda k: w.people[k].claim_order)
    for k in applicants:
        book = books[k]
        book.public_stock = stock
        book.public_funds = balance
        if not authorized:
            book.limits.append("relief unavailable")
        elif balance < price:
            book.limits.append("unfunded relief")
    mark = e.relief_line.get(town, 0)
    at = next((i for i, k in enumerate(applicants) if w.people[k].claim_order > mark), 0)
    applicants = applicants[at:] + applicants[:at]
    while applicants and stock and (donated or authorized and balance >= price):
        for n in applicants:
            if not stock:
                break
            if authorized and balance >= price:
                books[n].public += 1
                balance -= price
            elif donated:
                books[n].donated += 1
                donated -= 1
            else:
                break
            stock -= 1
            claims[n] -= 1
            e.relief_line[town] = w.people[n].claim_order
        applicants = [n for n in applicants if claims[n]]
    for n, unmet in claims.items():
        b = books[n]
        if b.public:
            qty = spot(w, n, "food", b.public, True, payer=town, routine=True)
            if qty != b.public:
                raise Invalid("Public meal allocation could not be settled.")
            increase(e.relief, town, qty)
            src = w.emit(
                chair,
                "public meals",
                f"{chair} released {qty * price} public coins for {n}'s {qty} portions.",
                audience=[chair, n],
                changes={"food": qty, "coins": -qty * price},
            )
            b.requests.append(src)
        if b.donated:
            donor = merchant.delegate
            transfer(w, shop, n, "food", b.donated)
            merchant.throughput -= b.donated
            increase(merchant.fallback, "surplus relief", b.donated)
            if n != donor:
                src = w.emit(
                    donor,
                    "food aid",
                    f"{donor} released spare portions to {n}.",
                    movement=w.assistance(donor, n, "food", b.donated),
                    audience=[donor, n],
                    changes={"food": b.donated},
                )
                react(w, n, donor, "aid", src)
                b.requests.append(src)
        if unmet:
            if not stock:
                b.limits.append("public stock exhausted")
            if authorized and balance < price:
                b.limits.append("public funds exhausted")


def household_recourse(w: World, n: str, needed: int, members: list[str]) -> None:
    book = ledger(w, n)
    lack = private_recourse(w, n, needed, members, book)
    if lack:
        common_table(w, w.people[n].town, {n: lack}, {n: book})


def eat(w: World, n: str, units: int) -> None:
    if units <= 0 or w.economy.eaten.get(n, 0) + units > 4:
        raise Invalid("Choose one to four portions in a day.")
    consume(w, n, "food", units)
    increase(w.economy.eaten, n, units)
    w.emit(n, "meal", f"{n} ate {units} portions.", changes={"food": -units})


def requirement(w: World, n: str) -> int:
    return 2 if w.people[n].age < 8 else 3


def need(w: World, n: str) -> int:
    goal = w.economy.rations.get(n, requirement(w, n))
    return max(0, goal - w.economy.eaten.get(n, 0) - w.people[n].inventory.get("food", 0))


def settle_meals(
    w: World, town: str, names: list[str], groups: dict[str, list[str]], *, rationing: bool = False
) -> None:
    e = w.economy
    # The day just ended before this boundary's births.
    names = [n for n in names if not w.people[n].born_today(w.day)]
    records: dict[str, Access] = {}
    awaiting = {}
    for n in names:
        p = w.people[n]
        book = records[n] = ledger(w, n)
        if n in w.travel or not book.willing:
            continue
        short = need(w, n)
        if short and p.coins:
            book.purchased = spot(w, n, "food", short, True, routine=True)
            short -= book.purchased
        if short:
            lack = private_recourse(w, n, short, groups.get(p.home, []), book)
            if lack:
                awaiting[n] = lack
        if rationing and book.stock > e.stock[town + " market"]["food"]:
            e.food_line[town] = p.claim_order
    common_table(w, town, awaiting, records)
    # Only after everyone has had a chance to eat can a buyer replenish a spare.
    for n in names:
        p = w.people[n]
        book = records[n]
        base = requirement(w, n)
        aim = e.rations.get(n, base)
        consumed = e.eaten.pop(n, 0)
        if book.willing:
            eat_now = min(max(0, aim - consumed), p.inventory.get("food", 0))
            if eat_now:
                consume(w, n, "food", eat_now)
                consumed += eat_now
            if (
                not rationing
                and n not in w.travel
                and not p.inventory.get("food")
                and consumed >= aim
                and p.coins >= book.price
            ):
                book.purchased += spot(w, n, "food", 1, True, routine=True)
        drank = e.drink_credit.pop(n, 0)
        if not drank and water.from_store(w, n):
            drank = 1
        if not drank and n not in w.travel and not water.available(w, town):
            e.water_limits[n] = "empty source"
        from .dependents import settle

        settle(w, n, consumed, max(0, base - consumed), book)
        survival.settle(w, n, base, aim, consumed, drank, book.funds, book)


def nourish(w: World, n: str, members: list[str]) -> None:
    p = w.people[n]
    settle_meals(w, p.town, [n], {p.home: members})


def fatigue(w: World, n: str) -> None:
    p = w.people[n]
    penalty = min(p.labor, p.hunger // 4 + p.thirst + w.economy.impairment.get(n, 0) // 20)
    if penalty:
        p.labor -= penalty
        increase(w.economy.work_lost, n, penalty)
