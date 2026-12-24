"""Binding, reservation and release for work that occupies the simulation clock."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import available, claims, set_aside
from ..domain.resources import Batch
from ..domain.state import H, Resolution, Task, World
from . import attendance, carriage, freight, production, provision, social


def _places(t: Task) -> list[str]:
    return t.locks + (t.batch.places() if t.batch else [])


def reserve(w: World, t: Task) -> None:
    """Test the complete set before taking anything. Holds remain on the balance sheet."""
    places = _places(t)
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
            set_aside(w, owner, item, qty)
    for key in places:
        w.economy.occupied[key] = t.actor


def release(w: World, t: Task) -> None:
    for owner, items in claims(t).items():
        for item, qty in items.items():
            set_aside(w, owner, item, -qty)
    for key in _places(t):
        del w.economy.occupied[key]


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
        or t.actor in w.civic.imprisoned
        and t.verb not in {"resist", "yield", "petition"}
    ):
        raise Invalid("The actor is unavailable.")
    if t.town != p.town or t.origin != p.site:
        raise Invalid("Return to the place where work began.")
    if t.effort and (p.health <= 15 or p.labor < t.effort - t.charged):
        raise Invalid("Not enough strength or available working time.")
    attendance.available(w, t, inviting=inviting or w.suspended.get(t.actor) is t)


def separate(w: World, t: Task, *, final: bool = True) -> None:
    for k in t.participants:
        partner = w.tasks.pop(k)
        account_time(w, partner, final=final)


def account_time(w: World, task: Task, *, final: bool = False) -> None:
    """Charge elapsed effort, preserving the unspent part when a task is paused."""
    elapsed = w.at - task.started
    if task.verb == "move":
        p = w.people[task.actor]
        hours, p.on_foot = divmod(p.on_foot + elapsed, H)
        p.labor = max(0, p.labor - hours)
    task.elapsed += elapsed
    task.started = w.at
    if task.effort:
        spent = min(task.effort, (task.elapsed + (H - 1 if final else 0)) // H)
        p = w.people[task.actor]
        p.labor = max(0, p.labor - (spent - task.charged))
        task.charged = spent


def receipt(w: World, t: Task, first: int, completed: bool, *, interrupted: bool = False) -> None:
    """Attach actual output references to the historical frame, never to a character's view."""
    if first == len(w.events):
        w.emit(t.actor, "finished", f"{t.actor} completed {t.verb}.", audience=[])
    history = w.events[first:]
    receipt = Resolution(
        operation=t.verb,
        decision=t.decision,
        attempt=t.cause,
        journey=t.journey,
        participants=[t.actor, *t.participants],
        elapsed=t.elapsed + w.at - t.started,
        attended={
            k: t.elapsed + w.at - t.started - role.after
            for k, role in t.roles.items()
            if role.state == "present"
        },
        completed=completed,
        interrupted=interrupted,
        results=[
            row.number
            for row in history
            if (t.cause in row.causes or row.number == history[0].number)
            and row.kind not in {"attempt", "resumed"}
        ],
    )
    history[0].resolution = receipt


def abandon(w: World, t: Task, why: str) -> None:
    """Release promised capacity without erasing earned wages or recording a second failure."""
    if t.commission:
        key = "contract " + t.commission.station
        if w.civic.service.get(key) == t.commission.mandate:
            del w.civic.service[key]
    if t.verb == "fetch":
        for k in t.clients:
            w.economy.water_limits[k] = "carrier unavailable"
    if t.verb == "employment":
        from .exchange import lapse

        lapse(w, t.actor, t.target, t.item, t.agreement, why)
    elif t.verb == "work" and (b := t.batch) and b.payer:
        h = w.economy.hiring.get(b.payer)
        if h and h.author == b.employer and h.signed == b.authority:
            h.committed -= b.wage
    p = w.people[t.actor]
    if (
        t.verb in {"provide", "redeem", "prepare", "seek meals"}
        and (plan := w.care_plans.get(t.target))
        and plan.carer == t.actor
    ):
        plan.obstacle = why
    if t.decision and p.focus and p.focus.source == t.decision:
        p.focus.status = "blocked"
        p.focus.obstacle = why
        p.focus.next_review = w.day + 1
    if t.routine:
        p.routine.blocked = why


def stop(
    w: World, n: str, *, suspend: bool = False, paused: bool = False, reason: str = "", source: int = 0
) -> Task:
    if suspend and n in w.suspended:
        raise Invalid("Finish your earlier interrupted task or cancel this one.")
    if paused or n not in w.tasks:
        if suspend or n not in w.suspended:
            raise Invalid("Nothing is in progress.")
        task = w.suspended.pop(n)
        task.started = w.at
        # Charge a final incomplete hour once, never the intervening idle time.
        partial = int(bool(task.effort and task.elapsed % H and task.charged < task.effort))
        if partial:
            for person in [n, *task.participants]:
                p = w.people[person]
                if task.share(person):
                    p.labor = max(0, p.labor - 1)
            task.charged += 1
    else:
        if w.tasks[n].verb == "attend":
            if suspend:
                raise Invalid("You can leave the appointment with cancel, or wait until free.")
            lead = w.tasks[w.tasks[n].target]
            if lead.roles[n].optional:
                attendee = w.tasks.pop(n)
                account_time(w, attendee, final=True)
                lead.roles[n].state = "missed"
                w.emit(
                    n,
                    "interruption",
                    reason or f"{n} left the handoff.",
                    causes=[source, lead.cause],
                    audience=[n, lead.actor],
                )
                return attendee
            n = lead.actor
        task = w.tasks.pop(n)
        separate(w, task, final=not suspend)
        release(w, task)
        account_time(w, task, final=not suspend)
        task.due -= w.at
    first = len(w.events)
    description = reason or f"{n} {'paused' if suspend else 'cancelled'} {task.verb}."
    task.interrupted = w.emit(
        n,
        "interruption",
        description,
        causes=[source, task.cause, task.interrupted],
        audience=[n, *task.participants],
        urgent=bool(reason),
    )
    receipt(w, task, first, False, interrupted=True)
    if suspend:
        w.suspended[n] = task
    else:
        abandon(w, task, description)
        if task.journey:
            from .journeys import conclude

            conclude(w, n, description, task.interrupted, cancelled=True)
    return task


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
    )
    attendance.join(w, t)
    return t


# Time for the operation, independent of the caller. Batches, routes and
# projects quote their own durations below. Unrecognized operations fail closed.
MINUTES = {
    "apply": 5,
    "appoint": 2,
    "reject": 2,
    "inspect": 15,
    "donate": 1,
    "lend": 5,
    "barter": 5,
    "hire": 10,
    "will": 10,
    "steal": 2,
    "denounce": 2,
    "nominate": 5,
    "ask about harm": 60,
    "forgive": 5,
    "write": 60,
    "intercept": 60,
    "buy": 60,
    "sell": 60,
    "store": 60,
    "retrieve": 60,
    "explain": 15,
    "resign": 60,
    "seek meals": 5,
    "support": 2,
    "oppose": 2,
    "petition": 5,
    "visit": 2,
    "gather": 2,
    "project": 10,
    "pledge": 5,
    "family": 15,
    "partner": 15,
    "separate": 15,
    "contest": 60,
    "correct": 5,
    "deny": 5,
    "accuse": 5,
    "gossip": 5,
    "adopt": 30,
    "request": 5,
    "record": 1,
    "drink": 1,
    "eat": 15,
    "divert": 1,
    "mint": 60,
    "retire": 5,
    "audit": 15,
    "arrest": 1,
    "free": 1,
    "threaten": 1,
    "raid": 1,
    "challenge": 5,
}
POSTURES = {
    "strike",
    "defend",
    "yield",
    "desert",
    "flee",
    "withdraw",
    "parley",
    "enlist",
    "stand",
    "resist",
    "pursue",
}
DECLARATIONS = POSTURES | {
    "study",
    "withdrawal",
    "quit",
    "host",
    "accept",
    "decline",
    "refuse",
    "volunteer",
    "delay",
    "conserve",
    "ration",
    "tax",
    "toll",
    "reserve",
}


def bind(w: World, t: Task) -> int:
    if t.roles:
        raise Invalid("The operation determines who can participate.")
    t.town, t.origin = w.people[t.actor].town, w.people[t.actor].site
    _available(w, t)
    if t.commission and t.commission.operation != t.verb:
        raise Invalid("This authorization covers a different undertaking.")
    if type(t.units) is not int or t.units <= 0:
        raise Invalid("Choose a positive amount.")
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
        reserve(w, t)
        try:
            if t.verb == "employment":
                w.economy.contracts = [c for c in w.economy.contracts if c.source != t.agreement]
            elif t.verb == "work" and t.batch and t.batch.payer:
                from .livelihoods import accept

                accept(w, t.batch)
        except Invalid:
            release(w, t)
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
    from . import exchange, instruction, kin, making, ways
    from .politics import procedure

    procedure(w, t, starting=True)
    if t.verb in {carriage.ISSUE, carriage.RETURN}:
        return carriage.validate(w, t, starting=True)
    from . import staffing

    if t.verb in staffing.PAPERS:
        staffing.check(w, t, starting=True)
    if t.verb in {"write", "intercept"}:
        from .correspondence import desk

        desk(w, t, starting=True)
    if t.verb in kin.MOVES:
        return kin.preparation(w, t, starting=True)
    if t.verb == "collect":
        from .custody import bind

        return bind(w, t)
    if t.verb == "pack":
        from .meals import offer as packing_offer

        t.target = t.target or n
        if t.item != "food" or not (job := packing_offer(w, n, t.target, t.units)):
            raise Invalid("No offer to pack for food is available here.")
        t.batch = job
        t.verb = "prepare"
        t.item = job.skill
    from . import procurement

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
        t.effort = 1

    if t.verb == "eat":
        provision.portions(w, n, t.units, t.item)
        t.holds = {n: {"food": t.units}}
    if t.verb == "drink":
        from .sources import reserve_drink

        reserve_drink(w, t, starting=True)
    if t.verb == "rest":
        return t.units * H
    if t.verb == "repair road" or t.commission:
        from .publicworks import quote

        return quote(w, t)
    if t.verb == "meet":
        return social.attendees(w, t)
    if t.verb == "teach":
        instruction.check(w, t, starting=True)
        return H
    if t.verb in exchange.PARTIES:
        exchange.terms(w, t, starting=True)
        if t.target in t.roles and t.roles[t.target].role == "recipient":
            return attendance.HANDOFF
    if t.verb in social.ADDRESSED:
        # Addressing someone does not obtain their time or imply assent.
        social.check_pair(w, n, t.target)
        social.bind_report(w, t, starting=True)
        if t.verb == "ask about harm":
            t.effort = 1
    if t.verb in {"buy", "sell"}:
        t.quote = exchange.quote(w, n, t.item, t.units, t.verb == "buy")
        t.holds = t.quote.holds()
        t.effort = 1
    if t.verb in freight.OPERATIONS:
        return freight.bind(w, t)
    if t.verb in {"store", "retrieve"}:
        t.proof = p.home
        pool = provision.pantry_account(w, n, t.verb, t.item, t.units)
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
        t.involve(t.target, working=False)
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
    if production.workshop(t):
        t.batch = production.workshop_plan(w, t, starting=True)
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
        from .appeals import check_request

        check_request(w, t)
    if t.verb == "answer":
        from .appeals import delivery

        return delivery(w, t, starting=True)
    if t.verb == "fulfill":
        pledge = social.find(w, n, t.target)
        if not pledge or not pledge.accepted or pledge.kind != "pledge" or pledge.actor != n:
            t.obstacle = "There is no accepted pledge to settle."
            return 0
        if t.agreement and t.agreement != pledge.accepted:
            t.obstacle = "That pledge no longer applies."
            return 0
        t.agreement = pledge.accepted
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
        offer = social.find(w, n, t.target)
        if not offer or not offer.accepted or offer.kind != "project" or n in offer.contributions:
            t.obstacle = "No outstanding joint work."
            return 0
        if t.agreement and t.agreement != offer.accepted:
            t.obstacle = "That project expired."
            return 0
        t.agreement = offer.accepted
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
        from .livelihoods import quote_shift

        t.batch = quote_shift(w, t)
        return t.batch.hours * H if t.batch else 0
    if t.verb not in MINUTES:
        raise Invalid("No physical method has been agreed for this action.")
    return MINUTES[t.verb] * 60


def validate(w: World, t: Task) -> None:
    from . import making

    if t.obstacle:
        raise Invalid(t.obstacle)
    _available(w, t)
    from .geography import check as check_access

    check_access(w, t)
    from . import exchange, instruction, kin
    from .politics import procedure

    procedure(w, t)
    if t.verb in {carriage.ISSUE, carriage.RETURN}:
        carriage.validate(w, t)
    from . import staffing

    if t.verb in staffing.PAPERS:
        staffing.check(w, t)
    if t.verb in {"write", "intercept"}:
        from .correspondence import desk

        desk(w, t)
    if t.verb == "eat":
        provision.portions(w, t.actor, t.units, t.item)
    if t.verb == "drink":
        from .sources import reserve_drink

        reserve_drink(w, t)
    if t.verb == "work":
        from .livelihoods import recheck

        recheck(w, t)
    if t.verb == "collect":
        from .custody import check

        check(w, t)
    if t.verb in kin.MOVES:
        kin.preparation(w, t)

    if t.verb in {"care", "supervise"}:
        from .kin import patient

        patient(w, t)
    if t.verb in freight.OPERATIONS:
        freight.validate(w, t, remaining=t.due if w.suspended.get(t.actor) is t else 0)
    if t.verb == "employment":
        exchange.appointment(w, t)
    from . import procurement

    if t.verb in procurement.ORDERS:
        procurement.validate(w, t)
    if t.verb == "prepare":
        from .meals import check

        check(w, t)
    if t.quote:
        exchange.check_quote(w, t.quote, t.actor)
    if t.verb in {"store", "retrieve"}:
        if t.proof != w.people[t.actor].home:
            raise Invalid("The household changed.")
        provision.pantry_account(w, t.actor, t.verb, t.item, t.units)
    if t.verb == "inspect":
        from .politics import document

        if document(w, t.actor, t.item) != t.proof:
            raise Invalid("The record changed hands.")
    if t.verb == "repair road" or t.commission:
        from .publicworks import validate as authorize

        authorize(w, t)
    if t.verb == "teach":
        instruction.check(w, t)
    elif t.verb in exchange.PARTIES:
        exchange.terms(w, t)
    if t.verb in making.ACTIONS:
        making.check(w, t)
    if t.verb == "move":
        from .ways import route

        route(w, t)
    if t.batch and production.workshop(t) and t.batch != production.workshop_plan(w, t):
        raise Invalid("The agreed tool, sample or repair conditions changed.")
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
    if t.verb in social.ADDRESSED or t.verb == "fulfill":
        social.check_pair(w, t.actor, t.target)
        social.bind_report(w, t)
    if t.agreement and t.verb in {"contribute", "fulfill"}:
        offer = social.find(w, t.actor, t.target)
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
        from .appeals import check_request

        check_request(w, t)
    if t.verb == "answer":
        from .appeals import delivery

        delivery(w, t)
    if t.verb in {"carry", "fetch"}:
        from .water import trip

        trip(w, t)
