"""Licensed work, alternative techniques, household relief and settlement of daily nutrition."""

from __future__ import annotations

from ..domain.accounts import cash, consume, increase, transfer
from ..domain.presence import at_home, at_service
from ..domain.resources import Access, Batch, Home, MarketVisit
from ..domain.state import DAY, Invalid, World
from . import freight, production, survival, water
from .exchange import claim, spot
from .social import react
from .sources import depart as depart


def relief_limit(w: World, town: str) -> int:
    """At most one perishable portion in eight. This competes with paid sales."""
    e = w.economy
    donor = e.markets[town].delegate
    if not freight.present(w, town, donor) or not at_service(w, donor, "market"):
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
    from .staffing import position

    if role := position(w, town, skill):
        return (town if role.public else key), role.wage
    payer = key
    due = 3 + int(p.skills.get(skill, 0) > 0) + int(p.skills.get(skill, 0) >= 3)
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
    batch: Batch,
    charged: int = 0,
) -> int:
    """One employer-paid shift. Additional private work uses the worker's own ingredients."""
    e = w.economy
    p = w.people[n]
    town = p.town
    key = town + " market"
    if not batch.payer or not batch.employer:
        return 0
    grant = w.civic.concessions.get(batch.privilege)
    if batch.privilege and (
        not grant
        or grant.town != town
        or grant.skill != skill
        or batch.period <= grant.last_period
        or batch.premium != grant.share
    ):
        return 0
    hours = production.produce(w, n, skill, key, routine=routine, batch=batch, charged=charged)
    if not hours:
        return 0
    if grant:
        grant.last_period = batch.period
        grant.performance = w.emit(
            n,
            "share",
            f"{n} earned a share of {batch.premium} for {skill} under the {grant.name} concession.",
            changes={"earned": batch.premium},
            causes=[batch.entitlement, p.routine.outcome],
        )
    if not batch.container:
        pay(w, batch, p.routine.outcome, routine=routine, entitlement=grant.performance if grant else 0)
    e.days_worked[n] = w.day
    increase(e.task_log.setdefault(n, {}), skill, 1)
    from .staffing import establish

    establish(w, n, skill, p.routine.outcome)
    return hours


def pay(w: World, b: Batch, performance: int, *, routine: bool = False, entitlement: int = 0) -> None:
    n, skill = b.worker, b.skill
    p = w.people[n]
    payer, due = b.payer, b.wage
    paid = claim(w, payer, n, due)
    increase(w.economy.wages, n, paid)
    if (
        b.privilege
        or not routine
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
            causes=[b.authority, performance, entitlement],
        )
        pay_experience(w, n, payer, receipt, paid, due)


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


def observe_stall(w: World, n: str, record: Access) -> None:
    if record.market is None and at_service(w, n, "market"):
        p = w.people[n]
        e = w.economy
        record.market = MarketVisit(
            town=p.town,
            site=p.site,
            at=w.at,
            price=e.markets[p.town].prices["food"],
            stock=e.stock[p.town + " market"]["food"],
            funds=p.coins,
            private=p.inventory.get("food", 0),
            consumed=e.eaten.get(n, 0),
        )


def ledger(w: World, n: str) -> Access:
    record = Access(
        funds=w.people[n].coins,
        willing=w.manages_needs(n),
        able=production.can_work(w, n),
    )
    observe_stall(w, n, record)
    return record


def free_space(w: World, home: str) -> int:
    pantry = home + " pantry"
    # Withdrawals remain on the shelf until collected. Do not spend their space twice.
    reserved = sum(
        t.units
        for t in w.tasks.values()
        if t.proof == home and t.verb in {"store", "retrieve"} and t.item != "coins"
    )
    return w.economy.homes[home].capacity - sum(w.economy.stock[pantry].values()) - reserved


def pantry_food(w: World, n: str) -> int | None:
    """Portions a member here may withdraw, exclusive of holds and any protected share."""
    label = at_home(w, n)
    if not label or n in w.civic.imprisoned or not w.economy.homes[label].pooled:
        return None
    home = w.economy.homes[label]
    qty = w.economy.stock[label + " pantry"].get("food", 0)
    return qty if n == home.delegate else min(4, max(0, qty - home.reserve))


def pantry_account(w: World, n: str, verb: str, item: str, units: int) -> str:
    e = w.economy
    label = at_home(w, n)
    if not label or not e.homes[label].pooled or not production.can_work(w, n):
        raise Invalid("No shared household store here or no time to visit it.")
    home = e.homes[label]
    pool = label + " pantry"
    if verb == "store" and item != "coins" and units > free_space(w, label):
        raise Invalid("There is no room left in the pantry.")
    if (
        verb == "retrieve"
        and n != home.delegate
        and (item != "food" or units > (pantry_food(w, n) or 0))
    ):
        raise Invalid("No authority for that withdrawal")
    return pool


def private_recourse(w: World, n: str, needed: int, book: Access) -> int:
    """Only the share eaten at home can be drawn directly from the common table."""
    label = at_home(w, n)
    if label and n not in w.civic.imprisoned and w.economy.homes[label].pooled:
        pool = label + " pantry"
        qty = min(w.economy.stock[pool].get("food", 0), needed)
        if qty:
            transfer(w, pool, n, "food", qty)
            book.pantry += qty
            needed -= qty
    return needed


def common_table(w: World, town: str, claims: dict[str, int], books: dict[str, Access]) -> None:
    """One portion per claimant per pass. Resume after the last actual share."""
    claims = {
        n: v
        for n, v in claims.items()
        if at_service(w, n, "market") and n not in w.civic.imprisoned and n not in w.tasks
    }
    if not claims:
        return
    e = w.economy
    shop = town + " market"
    chair = w.civic.leaders.get(town, "")
    authorized = chair != w.player and eligible(w, chair, town) and at_service(w, chair, "market")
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


def household_recourse(w: World, n: str, needed: int) -> None:
    book = ledger(w, n)
    lack = private_recourse(w, n, needed, book)
    if lack:
        common_table(w, w.people[n].town, {n: lack}, {n: book})


def portions(w: World, n: str, units: int, item: str = "") -> None:
    if item not in {"", "food"} or units <= 0 or w.economy.eaten.get(n, 0) + units > 4:
        raise Invalid("Choose one to four portions of food in a day.")


def eat(w: World, n: str, units: int) -> None:
    portions(w, n, units)
    consume(w, n, "food", units)
    increase(w.economy.eaten, n, units)
    w.emit(n, "meal", f"{n} ate {units} portions.", changes={"food": -units})


def requirement(w: World, n: str) -> int:
    return 2 if w.people[n].age < 8 else 3


def need(w: World, n: str) -> int:
    goal = w.economy.rations.get(n, requirement(w, n))
    return max(0, goal - w.economy.eaten.get(n, 0) - w.people[n].inventory.get("food", 0))


def settle_meals(w: World, town: str, names: list[str]) -> None:
    e = w.economy
    # The day just ended before this boundary's births.
    names = [n for n in names if not w.people[n].born_today(w.day)]
    records: dict[str, Access] = {}
    awaiting = {}
    for n in names:
        p = w.people[n]
        book = records[n] = e.access.pop(n) if n in e.access else ledger(w, n)
        book.willing = w.manages_needs(n)
        if n in w.travel or not book.willing:
            continue
        short = need(w, n)
        if short:
            lack = private_recourse(w, n, short, book)
            if lack:
                awaiting[n] = lack
                if not at_service(w, n, "market"):
                    book.limits.append("away from the table")
                elif n in w.tasks or n in w.civic.imprisoned:
                    book.limits.append("unable to attend")
    common_table(w, town, awaiting, records)
    # Settle actual intake after local entitlements. No shopping or new labor here.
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
        drank = e.drink_credit.pop(n, 0)
        if book.willing and not drank and water.from_store(w, n):
            drank = 1
        if not drank and n not in w.travel and not water.available(w, town):
            e.water_limits[n] = "empty source"
        from .dependents import settle

        settle(w, n, consumed, max(0, base - consumed), book)
        survival.settle(w, n, base, aim, consumed, drank, book.funds, book)


def nourish(w: World, n: str) -> None:
    settle_meals(w, w.people[n].town, [n])


def fatigue(w: World, n: str) -> None:
    p = w.people[n]
    penalty = min(p.labor, p.hunger // 4 + p.thirst + w.economy.impairment.get(n, 0) // 20)
    if penalty:
        p.labor -= penalty
        increase(w.economy.work_lost, n, penalty)
