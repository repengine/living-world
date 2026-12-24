"""Approving a meal at the local stall, collecting it, and eating are separate acts."""

from dataclasses import dataclass

from ..domain import rations
from ..domain.accounts import available, cash, increase, transfer
from ..domain.presence import at_service, capable_adult
from ..domain.resources import Release
from ..domain.state import DAY, H, Invalid, Stop, Task, World
from . import (
    access,
    attendance,
    dining,
    exchange,
    households,
    journeys,
    mandates,
    needs,
    parties,
    prices,
    provision,
    support,
    timing,
)
from .proposals import Submit
from .relationships import react


@dataclass(frozen=True)
class Desk:
    official: str
    signed: int
    funds: int
    donations: int
    price: int
    stock: int


def _ready(w: World, n: str, town: str) -> bool:
    return (
        capable_adult(w, town, n)
        and n != w.player
        and n not in w.tasks
        and n not in w.suspended
        and at_service(w, n, "market")
    )


def open_table(w: World, town: str) -> None:
    """Post a limited offer while the delegate can authorize it. Stock remains for sale."""
    m = w.economy.markets[town]
    if m.meal_offer or not (limit := provision.relief_limit(w, town)):
        return
    if m.throughput < 0:
        m.throughput = limit
    if m.throughput:
        m.meal_offer = w.emit(
            m.delegate,
            "meal offer",
            f"{m.delegate} offers up to {m.throughput} surplus portions at the stall until midnight.",
            changes={"limit": m.throughput},
            town=town,
            until=(w.day + 1) * DAY,
            public=True,
        )


def _desk(w: World, town: str) -> Desk:
    m = w.economy.markets[town]
    pending = [t.release for t in w.tasks.values() if t.town == town and t.release]
    official = mandates.signer(w, town, True)
    terms = mandates.meal_budget(w, town)
    funds = cash(w, town)
    signed = 0
    if not _ready(w, official, town):
        official = ""
        if terms and _ready(w, terms.agent, town):
            official = terms.agent
            signed = terms.signed
            held = sum(
                t.quote.amount * t.quote.price
                for t in w.tasks.values()
                if t.quote and t.release and t.release.signed == signed
            )
            funds = min(funds, max(0, terms.limit - terms.committed - held))
    donated = 0
    if m.meal_offer:
        donated = max(0, m.throughput - sum(g.donated for g in pending))
    return Desk(
        official, signed, funds, donated, m.prices["food"], available(w, town + " market", "food")
    )


def _approve(w: World, town: str, desk: Desk, demand: int) -> int:
    """An office grants authority, not a decision to spend. The applicant makes the need visible."""
    n = desk.official
    if not n or desk.funds < desk.price or not desk.stock:
        return 0
    p = w.people[n]
    # An officer may retain a small balance to pay an outstanding payroll.
    arrears = sum(w.economy.arrears.get(town, {}).values())
    reserve = min(arrears, desk.funds)
    duty = p.traits.get("empathy", 50) + p.traits.get("loyalty", 50)
    scores = {
        "keep funds": p.traits.get("independence", 50) // 2 + min(40, reserve),
        "release meals": duty + min(30, demand),
    }
    choice = max(scores, key=scores.__getitem__)
    source = w.emit(
        n,
        "relief decision",
        f"{n} considered a request for {demand} portions.",
        audience=[],
        changes=scores,
        choice=choice,
        causes=[desk.signed],
    )
    return source if choice == "release meals" else 0


def _limit(w: World, n: str, reason: str) -> None:
    record = access.book(w, n)
    if reason not in record.limits:
        record.limits.append(reason)


def bind(w: World, t: Task) -> int:
    n = t.actor
    if (
        t.target
        or t.item != "food"
        or not 1 <= t.units <= 4
        or t.holds
        or t.quote
        or not at_service(w, n, "market")
        or t.routine
        and not w.manages_needs(n)
    ):
        raise Invalid("Request food for yourself at the market.")
    missing = rations.need(w, n) - dining.entitlement(w, n)
    if missing <= 0:
        raise Invalid("You already have your meals for today.")
    town = t.town
    m = w.economy.markets[town]
    open_table(w, town)
    desk = _desk(w, town)
    record = access.book(w, n)
    record.public_stock = desk.stock
    record.public_funds = desk.funds
    requested = min(missing, t.units, desk.stock)
    decision = _approve(w, town, desk, requested)
    public = min(requested, desk.funds // desk.price) if decision else 0
    donated = min(requested - public, desk.donations)
    if public + donated < t.units:
        if not desk.stock:
            _limit(w, n, "public stock exhausted")
        elif not desk.official:
            _limit(w, n, "relief unavailable")
        elif desk.funds < desk.price:
            _limit(w, n, "unfunded relief")
        elif not decision:
            _limit(w, n, "relief declined")
    if not public + donated:
        raise Invalid("No portions were released for that request.")
    issuer = desk.official if public else m.delegate
    t.units = public + donated
    t.holds = {town + " market": {"food": t.units}}
    if public:
        t.quote = exchange.quote(w, n, "food", public, True, payer=town)
        t.holds[town] = {"coins": public * desk.price}
    source = w.emit(
        issuer,
        "meal available",
        f"{n} may collect {t.units} " + ("portion" if t.units == 1 else "portions") + " at the stalls.",
        audience=[issuer, n],
        causes=[decision, m.meal_offer if donated else 0, t.cause, t.decision],
        changes={"public": public, "donated": donated},
    )
    t.release = Release(
        author=mandates.signer(w, town, True) if public else "",
        official=desk.official if public else "",
        signed=desk.signed if public else 0,
        approved=source,
        day=w.day,
        public=public,
        donated=donated,
        donor=m.delegate if donated else "",
        offer=m.meal_offer if donated else 0,
    )
    t.cause = source
    return attendance.HANDOFF


def validate(w: World, t: Task) -> None:
    r = t.release
    n = t.actor
    town = t.town
    if (
        not r
        or not t.valid_release(w.serial)
        or r.day != w.day
        or not at_service(w, n, "market")
        or rations.need(w, n) < t.units
        or t.routine
        and not w.manages_needs(n)
        or available(w, town + " market", "food") < t.units
    ):
        raise Invalid("The same meal can no longer be claimed here.")
    if r.public:
        if not t.quote or r.author != mandates.signer(w, town, True):
            raise Invalid("The public authority has changed.")
        exchange.check_quote(w, t.quote, n)
        if r.signed:
            terms = mandates.meal_budget(w, town)
            if (
                not terms
                or r.signed != terms.signed
                or r.official != terms.agent
                or terms.committed + r.public * t.quote.price > terms.limit
            ):
                raise Invalid("The relief budget has expired or been withdrawn.")
    if r.donated and (
        r.offer != w.economy.markets[town].meal_offer
        or r.donor != w.economy.markets[town].delegate
        or w.economy.markets[town].throughput < r.donated
        or w.signatures.get("meal offer " + town) == "-" + r.donor
    ):
        raise Invalid("The offer of surplus meals has changed.")
    if t.paused(w):
        desk = _desk(w, town)
        if (
            r.public
            and (
                desk.signed != r.signed
                or desk.official != r.official
                or not t.quote
                or desk.funds < r.public * t.quote.price
            )
            or desk.donations < r.donated
        ):
            raise Invalid("The same allocation is unavailable.")


def pickup(w: World, t: Task) -> None:
    t.require_completion(w)
    r = t.release
    if not r:
        raise Invalid("There is no release for this meal.")
    n = t.actor
    town = t.town
    m = w.economy.markets[town]
    b = access.book(w, n)
    if r.public and t.quote:
        public = exchange.spot(w, n, "food", r.public, True, order=t.quote, routine=True)
        cost = t.quote.price * r.public
        if r.signed:
            w.economy.relief_authority[town].committed += cost
        increase(w.economy.relief, town, r.public)
        b.public += r.public
        event = w.emit(
            n,
            "public meals",
            f"{n} collected {r.public} portions approved by {r.official}.",
            audience=[n, r.official],
            causes=[r.approved, r.signed],
            changes={"food": r.public, "coins": -cost},
            stock=(public,),
        )
        b.requests.append(event)
    if r.donated:
        gift = transfer(w, town + " market", n, "food", r.donated)
        b.donated += r.donated
        m.throughput -= r.donated
        increase(m.fallback, "surplus relief", r.donated)
        event = w.emit(
            n,
            "food aid",
            f"{n} collected {r.donated} portions offered by {r.donor}.",
            movement=w.assistance(r.donor, n, "food", r.donated) if r.donor != n else None,
            audience=[r.donor, n],
            causes=[r.approved],
            changes={"food": r.donated},
            stock=(gift,),
        )
        b.requests.append(event)
        if r.donor != n:
            react(w, n, r.donor, "aid", event)
    w.economy.relief_line[town] = w.people[n].claim_order


def _short(w: World, n: str) -> int:
    if (
        at_service(w, n, "market")
        or not rations.need(w, n)
        or not dining.ready(w, n, before=attendance.HANDOFF)
        or needs.assisted(w, n)
        or any(s.item == "food" for s in attendance.expected(w, n).values())
    ):
        return 0
    return max(0, rations.need(w, n) - dining.entitlement(w, n))


def _company(w: World) -> dict[str, dict[str, int]]:
    """Only a present carer can check whether a promise left someone hungry."""
    going: dict[str, dict[str, int]] = {}
    for k in sorted(w.care_plans):
        c = access.active(w, k)
        if not c or not access.contact(w, c) or not parties.can_accompany(w, c.carer, k):
            continue
        n = c.carer
        if not (missing := _short(w, k)) or prices.sold_out(w, n, "food"):
            continue
        if not support.available(w, n, k, attendance.HANDOFF) or attendance.expected(w, n):
            continue
        report = access.check_in(w, c)
        source = support.decide(
            w,
            n,
            k,
            "escort decision",
            "walk together",
            seconds=0,
            urgent=True,
            needed=missing,
            causes=(report, c.decision, w.people[k].last_appeal),
        )
        if source:
            going.setdefault(n, {})[k] = source
    return going


def approach(w: World, *, submit: Submit) -> None:
    """Look for a meal if earlier remedies failed. No one here knows the terms at a distance."""
    today = w.day * DAY
    by = today + timing.LAST_MEAL - attendance.HANDOFF
    if not today + timing.MEALS[-2] * H <= w.at < by:
        return
    escorts = _company(w)
    for n in dict.fromkeys([*escorts, *w.living()]):
        if n in w.tasks or w.people[n].age < 12 or prices.sold_out(w, n, "food"):
            continue
        missing = _short(w, n)
        wards = escorts.get(n, {})
        if not (missing or wards):
            continue
        value = needs.meal_value(w, n, missing)
        reason = "I am still short of food for today."
        decision = w.people[n].last_appeal
        due = by
        group = parties.escort(w, n, wards, "market") if wards else None
        if not (group or missing):
            continue
        if group:
            decision = group.source
            reason = "We can look for a meal together."
            for k in group.members:
                due = attendance.free_until(w, k, due)
                if k != n:
                    value += needs.meal_value(w, k, _short(w, k))
        journeys.consider(
            w,
            n,
            "seek relief",
            [Stop(destination="market", review="relief", seeks="food")],
            value=value,
            due=due,
            household=True,
            decision=decision,
            reason=reason,
            party=group,
            submit=submit,
        )


def rounds(w: World, names: list[str], *, submit: Submit) -> None:
    """Present claimants queue for remaining need. Only collection changes priority."""
    tables: dict[str, dict[str, int]] = {}
    shares = dining.shares(w, names)
    for n in names:
        if not dining.ready(w, n, before=attendance.HANDOFF):
            continue
        missing = rations.need(w, n) - shares.get(n, 0)
        if missing <= 0:
            continue
        if not at_service(w, n, "market"):
            _limit(w, n, "away from the table")
            continue
        tables.setdefault(w.people[n].town, {})[n] = missing
    for town, claims in tables.items():
        open_table(w, town)
        desk = _desk(w, town)
        total = min(desk.stock, desk.donations + (desk.funds // desk.price if desk.official else 0))
        offers = households.divide(w, claims, total, w.economy.relief_line.get(town, 0))
        for n, units in offers.items():
            try:
                submit(
                    w,
                    Task(
                        actor=n,
                        verb="claim",
                        item="food",
                        units=units,
                        routine=True,
                        cause=access.book(w, n).inquiry,
                    ),
                )
            except Invalid as exc:
                w.emit(n, "relief unavailable", str(exc), audience=[n])
        for n, short in claims.items():
            if n not in offers:
                record = access.book(w, n)
                record.public_stock = desk.stock
                record.public_funds = desk.funds
            if offers.get(n, 0) < short:
                _limit(
                    w,
                    n,
                    "public stock exhausted"
                    if total == desk.stock
                    else "public funds exhausted"
                    if desk.official
                    else "relief unavailable",
                )
