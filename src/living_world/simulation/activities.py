"""Binding, reservation and release for work that occupies the simulation clock."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import available, claims, set_aside
from ..domain.recovery import Rest
from ..domain.resources import Batch
from ..domain.state import H, Task, World
from . import (
    attendance,
    carriage,
    dining,
    errands,
    geography,
    households,
    occupation,
    parties,
    production,
    relationships,
    relief,
    replies,
    residence,
    shipping,
    social,
    stays,
    workshop,
)
from . import notebook as journal
from .occupation import stop as stop
from .timing import DECLARATIONS, MINUTES, POSTURES, TRADE_HOURS


def reserve(w: World, t: Task) -> None:
    """Test the complete set before taking anything. Holds remain on the balance sheet."""
    places = occupation.places(t)
    if len(places) != len(set(places)) or any(k in w.economy.occupied for k in places):
        raise Invalid("Someone is using the required workspace.")
    if t.batch and not production.supplied(w, t.batch):
        raise Invalid("The agreed materials are unavailable.")
    if t.batch and not production.sources(w, t.batch):
        raise Invalid("The natural supplies or the required stage of work changed.")
    holds = claims(t)
    for owner, items in holds.items():
        for item, qty in items.items():
            if qty < 1 or qty > available(w, owner, item):
                raise Invalid(f"Insufficient {item} to set aside.")
    if t.batch and t.batch.skill == "till" and t.batch.raw.get("water") and w.weather[t.town] == "rain":
        t.batch.raw.pop("water")
        t.batch.carried_water = 0
    for owner, items in holds.items():
        for item, qty in items.items():
            set_aside(w, t, owner, item, qty)
    for key in places:
        w.economy.occupied[key] = t.actor


def responding(w: World, t: Task) -> bool:
    assigned = w.tasks.get(t.actor)
    return bool(assigned and assigned.verb == "confrontation" and t.verb in POSTURES)


def _available(w: World, t: Task, *, inviting: bool = False) -> None:
    p = w.people[t.actor]
    if (
        not p.alive
        or p.away
        and t.verb != "return"
        or (t.actor in w.tasks and not responding(w, t))
        or t.actor in w.travel
        and not w.during_crossing(t)
        or t.actor in w.civic.imprisoned
        and t.verb not in {"resist", "yield", "petition", "rest"}
    ):
        raise Invalid("The actor is unavailable.")
    if t.town != p.town or t.origin != p.site:
        raise Invalid("Return to the place where work began.")
    if t.effort and (p.health <= 15 or p.labor < t.effort - t.charged):
        raise Invalid("Not enough strength or available working time.")
    attendance.available(w, t, inviting=inviting or t.paused(w))


def resume(w: World, n: str) -> Task:
    if n in w.travel or n in w.tasks or n not in w.suspended or n in w.civic.imprisoned:
        raise Invalid("No interrupted work is available.")
    t = w.suspended[n]
    validate(w, t)
    reserve(w, t)
    t.started = w.at
    t.due += w.at
    w.tasks[n] = w.suspended.pop(n)
    t.cause = w.emit(
        n,
        "resumed",
        f"{n} resumes {t.verb} {t.item}.".replace(" .", "."),
        until=t.due,
        causes=[t.cause, t.interrupted],
        engagement=t.engagement(),
    )
    attendance.join(w, t)
    return t


def bind(w: World, t: Task) -> int:
    if t.materials == "market" and (t.verb != "repair" or not workshop.handles(t)):
        raise Invalid("Choose supplies for a particular equipment repair.")
    if t.room and t.verb != "lodge":
        raise Invalid("Only an overnight stay can use a room offer.")
    if t.quotation and t.verb != "quote":
        raise Invalid("Answer a commercial offer at the market.")
    if t.in_return and t.verb != "barter":
        raise Invalid("A counteroffer needs an exchange.")
    if t.rest is not None or t.roles or t.release:
        raise Invalid("The operation determines who can participate.")
    t.town, t.origin = w.people[t.actor].town, w.people[t.actor].site
    _available(w, t)
    if t.commission and t.commission.operation != t.verb:
        raise Invalid("This authorization covers a different undertaking.")
    if type(t.units) is not int or t.units <= 0:
        raise Invalid("Choose a positive amount.")
    replies.identify(w, t)
    if t.verb in DECLARATIONS:
        from .politics import procedure

        procedure(w, t, starting=True)
        if t.batch or t.holds or t.locks or t.roles or t.effort:
            raise Invalid("A decision alone cannot claim resources or perform work.")
        return 0
    duration = _terms(w, t)
    if not t.obstacle:
        if t.batch:
            t.effort = t.batch.hours
        attendance.schedule(w, t, duration)
        _available(w, t, inviting=True)
        from .geography import check

        check(w, t)
        errands.validate(w, t)
        reserve(w, t)
        try:
            if t.verb == "employment":
                w.economy.contracts = [c for c in w.economy.contracts if c.source != t.agreement]
            elif t.verb == "work" and t.batch and t.batch.payer:
                from .shifts import accept

                accept(w, t.batch)
        except Invalid:
            occupation.release(w, t)
            raise
    else:
        t.batch = None
        t.holds.clear()
        t.locks.clear()
        t.roles.clear()
        t.effort = 0
    return duration


def _terms(w: World, t: Task) -> int:
    """Bind the physical operation and its exact terms once, before time passes."""
    n = t.actor
    p = w.people[n]
    t.town = p.town
    from . import exchange, instruction, making, ways
    from .politics import procedure

    procedure(w, t, starting=True)
    if t.verb == "record":
        journal.source(w, t)
    if t.verb in carriage.HANDLING:
        return carriage.validate(w, t, starting=True)
    from . import staffing

    if t.verb in staffing.PAPERS:
        staffing.check(w, t, starting=True)
    if t.verb in {"write", "intercept"}:
        from .correspondence import desk

        desk(w, t, starting=True)
    if t.verb == "admit":
        parties.admission(w, t)
        return 0
    if t.verb in residence.MOVES:
        return residence.preparation(w, t, starting=True)
    if t.verb == "lodge":
        stays.bind(w, t, starting=True)
        return attendance.HANDOFF
    if t.verb == "collect":
        from .custody import bind

        bind(w, t)
        return attendance.HANDOFF
    if t.verb == "pack":
        from .meals import offer as packing_offer

        t.target = t.target or n
        if t.item != "food" or not (job := packing_offer(w, n, t.target, t.units)):
            raise Invalid("No offer to pack for food is available here.")
        t.batch = job
        t.verb = "prepare"
        t.item = job.skill
    from . import procurement

    if t.verb == "claim":
        return relief.bind(w, t)
    if t.verb in procurement.ORDERS:
        return procurement.bind(w, t)
    if t.verb in {"fetch", "carry"}:
        from .water import trip

        return trip(w, t, starting=True)
    if t.verb == "speak":
        if not t.words.strip():
            raise Invalid("Choose what to say.")
        social.check_pair(w, n, t.target)
        t.involve(t.target, working=False)
        return 8 + len(t.words.split()) // 2
    if t.verb == "contest":
        from .kin import can_contest

        if not can_contest(w, n, t.target):
            raise Invalid("No outstanding competing claim here")
        t.effort = 1

    if t.verb in dining.MEALS:
        dining.bind(w, t)
        return dining.DURATION
    if t.verb == "drink":
        from .sources import reserve_drink

        reserve_drink(w, t, starting=True)
    if t.verb == "rest":
        if t.units > 24 or t.target or t.item:
            raise Invalid("Choose up to 24 hours of rest for yourself.")
        t.rest = Rest()
        return t.units * H
    if t.verb == "repair road" or t.commission:
        from .publicworks import quote

        return quote(w, t)
    if t.verb == "meet":
        return social.attendees(w, t)
    if t.verb == "teach":
        instruction.check(w, t, starting=True)
        return H
    if t.verb in geography.EXCHANGES:
        exchange.terms(w, t, starting=True)
        if t.target in t.roles and t.roles[t.target].role == "recipient":
            return attendance.HANDOFF
    if t.verb in geography.ADDRESSED:
        # Addressing someone does not obtain their time or imply assent.
        social.check_pair(w, n, t.target)
        if t.verb == "ask about harm":
            t.effort = 1
    if t.verb in {"buy", "sell"}:
        t.quote = exchange.quote(
            w, n, t.item, t.units, t.verb == "buy", budget=t.delivery.budget if t.delivery else None
        )
        exchange.check_limit(w, t)
        t.holds = t.quote.holds()
        t.effort = TRADE_HOURS
    if t.verb in geography.CONSIGNMENTS:
        return shipping.bind(w, t)
    if t.verb in {"store", "retrieve"}:
        pool = households.pantry_account(w, n, t.verb, t.item, t.units)
        if t.proof and t.proof != pool:
            raise Invalid("The household agreement changed.")
        t.proof = pool
        t.holds = {pool if t.verb == "retrieve" else n: {t.item: t.units}}
        t.effort = 1
    if t.verb == "mint":
        t.holds = {n: {"iron": 1}}
    if t.verb in {"retire", "divert"}:
        if n != w.civic.leaders[p.town]:
            raise Invalid("Only the authorized holder may reserve treasury funds.")
        t.holds = {p.town: {"coins": t.units}}
    if t.verb == "donate":
        t.holds = {n: {"coins": t.units}}
    if t.verb == "inspect":
        from .politics import document

        t.proof = document(w, n, t.item)
        document_id = t.item if t.item in w.civic.records else "accounts"
        t.locks = ["record:" + t.proof + ":" + document_id]

    if t.verb in making.ACTIONS:
        duration = making.bind(w, t)
        return duration

    if t.verb == "move":
        return 60 * ways.route(w, t, starting=True).minutes
    if t.verb in ways.PERMISSIONS:
        return 300
    if t.verb == "express":
        return 600
    if t.verb in {"supervise", "care"}:
        if t.target not in w.people or t.actor == t.target:
            raise Invalid("Choose a patient or dependent here.")
        from .kin import patient

        if f"care:{t.target}" in w.economy.occupied:
            raise Invalid("Someone is using the required workspace.")
        patient(w, t, starting=True)
        t.assist()
        hours = t.units if t.verb == "supervise" else 1
        t.batch = Batch(
            worker=n,
            skill=t.verb,
            account=n,
            town=p.town,
            hours=hours,
            rank=0,
            improvised=False,
            detail=t.target,
            station="care:" + t.target,
        )
        if p.labor < hours:
            raise Invalid("Set aside enough time for care.")
        return hours * H
    if t.verb == "repair" and (t.item in {"clothes", "roof"} or t.item.endswith(" roof")):
        from .shelter import repair_plan

        t.batch = repair_plan(w, t)
        return t.batch.hours * H
    if workshop.handles(t):
        t.batch = workshop.plan(w, t, starting=True)
        return t.batch.hours * H
    if t.verb in {"prospect", "build", "repair"}:
        from .water import project_plan

        t.batch = project_plan(w, t)
        return H * t.batch.hours
    if t.verb == "lease":
        from .livelihoods import claim_land

        return claim_land(w, t)
    if t.verb == "explain":
        from .appeals import explanation

        explanation(w, t, starting=True)
    if t.verb == "seek meals":
        from . import dependents

        dependents.check_request(w, t)
    if t.verb == "request":
        from . import outreach

        outreach.check(w, t, starting=True)
    if t.verb == "answer":
        from .appeals import delivery

        return delivery(w, t, starting=True)
    if t.verb == "fulfill":
        pledge = relationships.find(w, n, t.target)
        if not pledge or not pledge.accepted or pledge.kind != "pledge" or pledge.actor != n:
            t.obstacle = "There is no accepted pledge to settle."
            return 0
        if not t.item:
            t.units = pledge.units - pledge.delivered
            t.item = pledge.item
        if pledge.item != t.item or t.units > pledge.units - pledge.delivered:
            t.obstacle = "Deliver only what remains of the agreed item."
            return 0
        social.check_pair(w, n, t.target)
        t.holds = {n: {t.item: t.units}}
        t.receive(t.target, "obligation")
        return attendance.HANDOFF
    if t.verb == "contribute":
        offer = relationships.find(w, n, t.target)
        if not offer or not offer.accepted or offer.kind != "project" or n in offer.contributions:
            t.obstacle = "No outstanding joint work."
            return 0
        from . import projects

        try:
            t.batch = projects.bind(w, t, offer)
        except Invalid as exc:
            t.batch = None
            t.obstacle = str(exc)
            return 0
        return t.batch.hours * H
    if t.verb == "employment" or (t.verb == "work" and not t.work_for and not t.batch):
        if hired := exchange.hire_shift(w, t):
            return hired.hours * H
    if t.verb == "prepare":
        from .meals import check

        check(w, t, starting=True)
        t.receive(t.target, "provision")
        assert t.batch
        return t.batch.hours * H
    if t.verb == "work":
        from .shifts import quote_shift

        t.batch = quote_shift(w, t)
        return t.batch.hours * H if t.batch else 0
    if t.verb not in MINUTES:
        raise Invalid("No physical method has been agreed for this action.")
    return MINUTES[t.verb] * 60


def validate(w: World, t: Task) -> None:
    from . import making

    if t.obstacle:
        raise Invalid(t.obstacle)
    if not t.valid_assistance():
        raise Invalid("The person being assisted has changed.")
    _available(w, t)
    from .geography import check as check_access

    check_access(w, t)
    errands.validate(w, t)
    from . import exchange, instruction
    from .politics import procedure

    procedure(w, t)
    if t.verb == "record":
        journal.source(w, t)
    if t.verb in carriage.HANDLING:
        carriage.validate(w, t)
    from . import staffing

    if t.verb in staffing.PAPERS:
        staffing.check(w, t)
    replies.identify(w, t)
    if t.verb in {"write", "intercept"}:
        from .correspondence import desk

        desk(w, t)
    if t.verb in dining.MEALS:
        dining.validate(w, t)
    if t.verb == "drink":
        from .sources import reserve_drink

        reserve_drink(w, t)
    if t.verb == "work":
        from .shifts import recheck

        recheck(w, t)
    if t.verb == "lodge":
        stays.bind(w, t)
    if t.verb == "collect":
        from .custody import check

        check(w, t)
    if t.verb == "admit":
        parties.admission(w, t)
    if t.verb in residence.MOVES:
        residence.preparation(w, t)

    if t.verb in {"care", "supervise"}:
        from .kin import patient

        patient(w, t)
    if t.verb in geography.CONSIGNMENTS:
        shipping.validate(w, t, remaining=t.remaining(w))
    if t.verb == "employment":
        exchange.appointment(w, t)
    from . import procurement

    if t.verb == "claim":
        relief.validate(w, t)
    if t.verb in procurement.ORDERS:
        procurement.validate(w, t)
    if t.verb == "prepare":
        from .meals import check

        check(w, t)
    if t.quote:
        exchange.check_limit(w, t)
        exchange.check_quote(w, t.quote, t.actor)
    if t.verb in {"store", "retrieve"}:
        if t.proof != households.pantry_account(w, t.actor, t.verb, t.item, t.units):
            raise Invalid("The household agreement changed.")
    if t.verb == "inspect":
        from .politics import document

        if document(w, t.actor, t.item) != t.proof:
            raise Invalid("The record changed hands.")
    if t.verb == "repair road" or t.commission:
        from .publicworks import validate as authorize

        authorize(w, t)
    if t.verb == "teach":
        instruction.check(w, t)
    elif t.verb in geography.EXCHANGES:
        exchange.terms(w, t)
    if t.verb in making.ACTIONS:
        making.check(w, t)
    if t.verb == "move":
        from .ways import route

        route(w, t)
    if workshop.handles(t):
        workshop.check(w, t)
    if t.batch and t.batch.skill == "waterworks":
        from .water import project_plan

        if t.batch != project_plan(w, t):
            raise Invalid("The site or existing works have changed.")
    if t.verb == "lease":
        from .livelihoods import tenancy

        tenancy(w, t)
    if t.verb == "repair" and t.batch and (t.batch.station.endswith(" roof") or t.item == "clothes"):
        from .shelter import repair_plan

        if t.batch != repair_plan(w, t):
            raise Invalid("The repair conditions changed.")
    if t.town and t.town != w.people[t.actor].town:
        raise Invalid("The work was arranged elsewhere.")
    if t.verb in geography.ADDRESSED or t.verb == "fulfill":
        social.check_pair(w, t.actor, t.target)
    if t.agreement and t.verb in {"contribute", "fulfill"}:
        offer = relationships.find(w, t.actor, t.target)
        if not offer or offer.accepted != t.agreement or w.day > offer.due:
            raise Invalid("The project terms no longer apply.")
        if t.verb == "contribute":
            from . import projects

            projects.check(w, offer, t.actor, t.batch)
        elif offer.actor != t.actor or offer.item != t.item or t.units > offer.units - offer.delivered:
            raise Invalid("The outstanding delivery changed.")
    if (
        t.batch
        and t.verb in {"work", "employment", "prepare", "contribute"}
        and t.batch.skill not in {"packing", "prepare"}
        and not production.workplace(w, t.batch)
    ):
        raise Invalid("The agreed equipment, authority or working conditions changed.")
    if t.verb == "explain":
        from .appeals import explanation

        explanation(w, t)
    if t.verb == "seek meals":
        from . import dependents

        dependents.check_request(w, t)
    if t.verb == "request":
        from . import outreach

        outreach.check(w, t)
    if t.verb == "answer":
        from .appeals import delivery

        delivery(w, t)
    if t.verb in {"carry", "fetch"}:
        from .water import trip

        trip(w, t)
