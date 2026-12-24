"""Collect or hand over the quoted food. A claim on a stall is not a meal."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import available, increase, transfer
from ..domain.presence import at_home, at_service, together
from ..domain.resources import Access, Parcel
from ..domain.state import H, Task, World
from . import dependents, exchange, production, provision


def book(w: World, n: str) -> Access:
    access = w.economy.access
    if n not in access:
        access[n] = provision.ledger(w, n)
    return access[n]


def _authority(w: World, t: Task, who: str) -> None:
    n = t.actor
    c = w.care_plans.get(who)
    if t.item != "food" or not 1 <= t.units <= 4:
        raise Invalid("Choose one to four portions of food.")
    if t.verb == "provide" or t.verb == "redeem" and who != n:
        if who == w.player or not dependents.responsible(w, n, who):
            raise Invalid("Choose a dependent in your care here.")
    elif n != who:
        if (
            n == w.player
            or who == w.player
            or not together(w, n, who)
            or who in w.civic.imprisoned
            or not at_home(w, n)
            or at_home(w, n) != at_home(w, who)
        ):
            raise Invalid("This offer only covers a present member of the household.")
    if t.agreement and (not c or c.carer != n or c.decision != t.agreement or c.settled):
        raise Invalid("That care arrangement has ended.")
    if t.verb == "provision" and not w.manages_needs(n):
        raise Invalid("The standing instruction has ended.")


def bind(w: World, t: Task) -> int:
    """Allocate a specific parcel once. Resume cannot substitute the carer's or ward's purse."""
    n, who = t.actor, t.target or t.actor
    p = w.people[n]
    _authority(w, t, who)
    parcel = t.parcel = Parcel(beneficiary=who)
    market = t.town + " market"
    e = w.economy
    desired = min(t.units, provision.need(w, who)) if t.agreement else t.units
    if not desired:
        raise Invalid("The dependent already has today's meals.")
    can_collect = production.can_work(w, n) and at_service(w, n, "market")
    if t.verb == "redeem":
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
            if t.routine:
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
    t.effort = int(parcel.amount() > parcel.held)
    validate(w, t)
    return H if t.effort else 60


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
    if value:
        kind = "payment in kind"
        text = f"{n} redeemed {value} coins of overdue pay for {total} portions for {who}."
    elif n == who:
        kind = "food collection"
        text = f"{n} collected {total} of {t.units} portions."
    else:
        kind = "food aid"
        text = f"{n} provided {total} of {t.units} portions for {who}."
    if who != n and t.verb == "provide":
        b.guardian += total
        if c and not c.choice:
            c.choice = "provide"
            c.decision = t.cause
    elif who != n and not value:
        b.given += total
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
            "hours": -t.effort,
            "debt": -value,
        },
    )
    b.requests.append(event)
    if who != n:
        from .social import react

        dependents.credit(w, who, total, event)
        react(w, who, n, "aid", event)
