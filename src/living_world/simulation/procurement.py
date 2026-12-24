"""Collect or hand over the quoted food. A claim on a stall is not a meal."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import available, increase, transfer
from ..domain.presence import at_home, at_service, together
from ..domain.resources import Access, Parcel
from ..domain.state import DAY, H, Task, World
from . import attendance, dependents, exchange, production, provision
from .proposals import Submit

# Supplies can be collected after a shift or water round. A last review
# leaves a full hour before the close of the day.
HOURS = (19, 21, 22, 23)
ORDERS = {"provide", "redeem", "provision", "swap"}


def book(w: World, n: str) -> Access:
    access = w.economy.access
    if n not in access:
        access[n] = provision.ledger(w, n)
    else:
        provision.observe_stall(w, n, access[n])
    return access[n]


def _authority(w: World, t: Task, who: str, *, starting: bool = False) -> None:
    n = t.actor
    c = w.care_plans.get(who)
    if t.item != "food" or not 1 <= t.units <= 4:
        raise Invalid("Choose one to four portions of food.")
    if t.verb == "swap" and who != n:
        raise Invalid("A stall exchange requires your own grain.")
    if t.verb == "provide" or t.verb == "redeem" and who != n:
        if not dependents.responsible(w, n, who):
            raise Invalid("Choose a dependent in your care here.")
    elif n != who:
        if (
            not together(w, n, who)
            or who in w.civic.imprisoned
            or not at_home(w, n)
            or at_home(w, n) != at_home(w, who)
        ):
            raise Invalid("This offer only covers a present member of the household.")
    if t.agreement and (not c or c.carer != n or c.decision != t.agreement or c.settled):
        raise Invalid("That care arrangement has ended.")
    if (
        t.routine
        and (starting or w.suspended.get(n) is t)
        and (not w.manages_needs(n) or n == w.player and (who != n or t.proof or t.verb != "provision"))
    ):
        raise Invalid("The standing instruction has ended.")


def bind(w: World, t: Task) -> int:
    """Allocate a specific parcel once. Resume cannot substitute the carer's or ward's purse."""
    n, who = t.actor, t.target or t.actor
    p = w.people[n]
    _authority(w, t, who, starting=True)
    parcel = t.parcel = Parcel(beneficiary=who)
    market = t.town + " market"
    e = w.economy
    desired = min(t.units, provision.need(w, who)) if t.agreement else t.units
    if not desired:
        raise Invalid("The dependent already has today's meals.")
    can_collect = not t.collected and production.can_work(w, n) and at_service(w, n, "market")
    if t.verb == "swap":
        parcel.issuer = e.markets[t.town].delegate
        parcel.barter = min(desired, available(w, n, "grain"), available(w, market, "food"))
        if parcel.barter:
            t.holds = {n: {"grain": parcel.barter}, market: {"food": parcel.barter}}
    elif t.verb == "redeem":
        parcel.price = e.markets[t.town].prices[t.item]
        parcel.issuer = e.markets[t.town].delegate
        debt = e.arrears.get(market, {}).get(n, 0)
        parcel.earned = min(desired, debt // parcel.price, available(w, market, t.item))
        if parcel.earned:
            t.holds = {market: {t.item: parcel.earned}}
    else:
        left = desired
        if who != n:
            keep = 0
            if t.routine and not t.collected:
                keep = provision.requirement(w, n) if t.verb == "provision" or p.hunger else 0
            parcel.held = min(left, max(0, available(w, n, t.item) - keep))
            left -= parcel.held
        if left and can_collect:
            payer = n
            if t.verb == "provision" and t.proof:
                if not at_home(w, n) or t.proof != p.home or not e.homes[p.home].pooled:
                    raise Invalid("The household fund is out of reach.")
                payer = t.proof + " pantry"
            q = exchange.quote(w, who, t.item, left, True, payer=payer)
            if q.amount:
                t.quote = q
                t.holds = q.holds()
                parcel.purchased = q.amount
        if parcel.held:
            t.holds.setdefault(n, {})[t.item] = parcel.held
    if not parcel.amount():
        raise Invalid("No portions could be obtained.")
    t.receive(who, "offer")
    t.effort = int(parcel.amount() > parcel.held)
    validate(w, t)
    return H if t.effort else attendance.HANDOFF


def validate(w: World, t: Task) -> None:
    parcel = t.parcel
    n = t.actor
    if not parcel or parcel.beneficiary != (t.target or n) or not 1 <= parcel.amount() <= t.units:
        raise Invalid("The parcel is missing or addressed elsewhere.")
    who = parcel.beneficiary
    _authority(w, t, who)
    if t.agreement and parcel.amount() > provision.need(w, who):
        raise Invalid("Some of that need has already been met.")
    if t.effort and (not production.can_work(w, n) or not at_service(w, n, "market")):
        raise Invalid("Leave time to collect at the stall.")
    if t.quote:
        q = t.quote
        if q.buyer != who or q.item != t.item or q.amount != parcel.purchased:
            raise Invalid("The purchase covers a different parcel.")
        if q.payer != n and (
            not t.proof
            or q.payer != t.proof + " pantry"
            or at_home(w, n) != t.proof
            or not w.economy.homes[t.proof].pooled
        ):
            raise Invalid("Permission to use the household fund has changed.")
        exchange.check_quote(w, q, n)
    if parcel.barter and w.economy.markets[t.town].delegate != parcel.issuer:
        raise Invalid("The person offering the exchange has changed.")
    if parcel.earned:
        e = w.economy
        if (
            e.arrears.get(t.town + " market", {}).get(n, 0) < parcel.price * parcel.earned
            or e.markets[t.town].delegate != parcel.issuer
        ):
            raise Invalid("The unpaid wage or issuing office has changed.")


def supply(w: World, t: Task) -> None:
    parcel = t.parcel
    if not parcel:
        raise Invalid("No parcel is reserved.")
    n, who = t.actor, parcel.beneficiary
    p = w.people[n]
    e = w.economy
    shop = t.town + " market"
    b = book(w, who)
    if t.quote:
        q = t.quote
        exchange.spot(w, who, q.item, q.requested, True, order=q, routine=True)
        if who == n:
            if q.payer == n:
                b.purchased += q.amount
            else:
                b.household += q.amount
    if parcel.held:
        transfer(w, n, who, t.item, parcel.held)
    if parcel.barter:
        transfer(w, n, shop, "grain", parcel.barter)
        transfer(w, shop, n, "food", parcel.barter)
        increase(e.markets[t.town].fallback, "grain barter", parcel.barter)
        b.bartered += parcel.barter
    value = parcel.earned * parcel.price
    if parcel.earned:
        transfer(w, shop, who, t.item, parcel.earned)
        claims = e.arrears[shop]
        claims[n] -= value
        if not claims[n]:
            del claims[n]
        p.arrears -= value
        increase(e.in_kind, n, parcel.earned)
        b.earned += parcel.earned
    p.labor -= t.effort
    c = w.care_plans.get(who)
    total = parcel.amount()
    if parcel.barter:
        kind = "meal exchange"
        text = f"{n} traded {total} grain for {total} portions."
    elif value:
        kind = "payment in kind"
        text = f"{n} redeemed {value} coins of overdue pay for {total} portions for {who}."
    elif n == who:
        kind = "food collection"
        text = f"{n} collected {total} of {t.units} portions."
    else:
        kind = "food aid"
        text = f"{n} provided {total} of {t.units} portions for {who}."
    event = w.emit(
        n,
        kind,
        text,
        audience=[n, who],
        causes=[t.agreement, c.source if c else 0],
        movement=w.assistance(n, who, t.item, total) if n != who else None,
        changes={
            t.item: total,
            "from stores": parcel.held,
            "purchased": parcel.purchased,
            "coins": -t.quote.price * parcel.purchased if t.quote else 0,
            "hours": -t.effort,
            "debt": -value,
            "grain": -parcel.barter,
        },
    )
    b.requests.append(event)
    if t.routine and t.effort:
        e.food_line[t.town] = w.people[who].claim_order
    if who != n:
        from .handoffs import acknowledge

        acknowledge(w, n, who, t.item, total, event, earned=bool(value))


def _queue(w: World, town: str, names: list[str]) -> list[str]:
    order = sorted(names, key=lambda k: w.people[k].claim_order)
    cursor = w.economy.food_line.get(town, 0)
    start = next((i for i, n in enumerate(order) if w.people[n].claim_order > cursor), 0)
    return order[start:] + order[:start]


def personal(w: World, n: str, missing: int, surplus: bool) -> Task | None:
    """A personal order uses only one's purse or entitlements at this address."""
    p = w.people[n]
    town = p.town
    shop = town + " market"
    price = w.economy.markets[town].prices["food"]
    if not production.can_work(w, n) or not at_service(w, n, "market") or n in w.suspended:
        return None
    book(w, n)
    if not available(w, shop, "food"):
        return None
    # On a well stocked day keep a single portion for a journey after breakfast.
    desired = min(4, missing + int(surplus and not w.economy.rations.get(n)))
    if not desired:
        return None
    t = Task(actor=n, verb="provision", item="food", units=desired, routine=True)
    if p.coins >= price:
        return t
    if not missing or n == w.player:
        return None
    t.units = missing
    if (
        (home := at_home(w, n))
        and w.economy.homes[home].pooled
        and available(w, home + " pantry", "coins") >= price
    ):
        t.proof = home
        return t
    if w.economy.arrears.get(shop, {}).get(n, 0) >= price:
        t.verb = "redeem"
        return t
    if p.inventory.get("grain", 0):
        t.verb = "swap"
        return t
    return None


def _neighbor(w: World, n: str, who: str, needed: int) -> Task | None:
    """What this donor can offer without spending a relative's money or sacrificing their own meal."""
    if (
        n in {who, w.player, w.people[who].guardian}
        or n in w.tasks
        or n in w.suspended
        or n in w.civic.imprisoned
    ):
        return None
    p = w.people[n]
    if p.age < 18 or p.health <= 15 or not together(w, n, who):
        return None
    held = max(0, available(w, n, "food") - provision.requirement(w, n))
    buy = 0
    if production.can_work(w, n) and at_service(w, n, "market"):
        price = w.economy.markets[p.town].prices["food"]
        buy = min(max(0, p.coins - 6) // price, available(w, p.town + " market", "food"))
    qty = min(needed, held + buy)
    if not qty:
        return None
    regard = p.bonds.get(who)
    attachment = (regard.trust + regard.affection - regard.resentment) if regard else 0
    scores = {
        "keep": 80 + 10 * p.hunger + 8 * p.thirst,
        "share": p.traits.get("empathy", 50) + p.traits.get("loyalty", 50) + attachment,
    }
    choice = max(scores, key=scores.__getitem__)
    src = w.emit(
        n,
        "household decision",
        f"{n} considered sharing food with {who}.",
        choice=choice,
        audience=[],
        changes=scores,
    )
    if choice != "share":
        return None
    return Task(
        actor=n,
        target=who,
        verb="provision",
        units=qty,
        item="food",
        routine=True,
        cause=src,
        decision=src,
    )


def rounds(w: World, *, submit: Submit) -> None:
    """Seek supplies before intake. Available portions can be reserved only once."""

    e = w.economy
    towns: dict[str, list[str]] = {town: [] for town in w.towns}
    families: dict[str, list[str]] = {}
    for n in w.living():
        if n in w.travel or n in w.civic.imprisoned:
            continue
        towns[w.people[n].town].append(n)
        if home := at_home(w, n):
            families.setdefault(home, []).append(n)
    # An agreed delivery in progress is neither a completed meal nor another request.
    expected = {t.parcel.beneficiary for t in w.tasks.values() if t.parcel}
    for town, names in towns.items():
        shop = town + " market"
        queue = _queue(w, town, names)
        communal = {h: e.stock[h + " pantry"].get("food", 0) for h in families if e.homes[h].pooled}
        surplus = available(w, shop, "food") > 4 * len(names)
        neighbors: dict[str, int] = {}
        for n in queue:
            if not w.manages_needs(n) or n in expected:
                continue
            p = w.people[n]
            short = provision.need(w, n)
            if not short:
                if (
                    not at_service(w, n, "market")
                    or not surplus
                    or w.at % DAY != 19 * H
                    or p.inventory.get("food", 0) + e.eaten.get(n, 0) != provision.requirement(w, n)
                ):
                    continue
            home = at_home(w, n)
            if home and short and communal.get(home, 0):
                share = min(short, communal[home])
                communal[home] -= share
                short -= share
                if not short:
                    continue
            access = book(w, n)
            if not at_service(w, n, "market"):
                from .visits import supplies

                if short and production.can_work(w, n) and supplies(w, n, short, submit=submit):
                    expected.add(n)
                    continue
                task = None
            else:
                task = personal(w, n, short, surplus)
            if task:
                from .journeys import with_return

                with_return(w, task, "collect food", household=True, submit=submit)
                expected.add(n)
                continue
            if short and w.at % DAY == 22 * H and home and n != w.player and n not in w.tasks:
                neighbors[n] = short
            if short and n in w.tasks and "occupied at collection" not in access.limits:
                access.limits.append("occupied at collection")
                from .visits import defer

                defer(w, n, "food")
        for n, short in neighbors.items():
            for k in families[at_home(w, n)]:
                if candidate := _neighbor(w, k, n, short):
                    submit(w, candidate)
                    break


def weekly(w: World, *, submit: Submit) -> None:
    """Membership may authorize a contribution. Moving goods still needs a free person."""

    e = w.economy
    for n in w.living():
        p = w.people[n]
        if n == w.player or n in w.suspended or not production.can_work(w, n):
            continue
        home = at_home(w, n)
        if p.inventory.get("grain", 0) > 40 and at_service(w, n, "market"):
            t = Task(
                actor=n,
                verb="sell",
                item="grain",
                units=min(14, p.inventory["grain"] - 40),
                routine=True,
            )
        elif (
            home
            and e.homes[home].pooled
            and e.pledge.get(n)
            and p.age >= 18
            and p.inventory.get("food", 0) > 6
            and provision.free_space(w, home) > 0
        ):
            t = Task(actor=n, verb="store", item="food", routine=True)
        else:
            continue
        t.cause = w.emit(
            n, "household plan", f"{n} chose to {t.verb} {t.item}.", choice=t.verb, audience=[]
        )
        submit(w, t)
