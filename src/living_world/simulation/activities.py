"""Binding, reservation and release for work that occupies the simulation clock."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import available, increase, set_aside
from ..domain.presence import together
from ..domain.resources import Batch
from ..domain.state import H, Resolution, Task, World
from . import economy, freight, production, provision, social


def _claims(t: Task) -> dict[str, dict[str, int]]:
    goods = {n: row.copy() for n, row in t.holds.items()}
    if t.batch:
        for owner, row in t.batch.supplies().items():
            for item, amount in row.items():
                increase(goods.setdefault(owner, {}), item, amount)
    return goods


def _places(t: Task) -> list[str]:
    return t.locks + (t.batch.places() if t.batch else [])


def reserve(w: World, t: Task) -> None:
    """Test the complete set before taking anything. Holds remain on the balance sheet."""
    places = _places(t)
    if len(places) != len(set(places)) or any(k in w.economy.occupied for k in places):
        raise Invalid("Someone is using the required workspace.")
    if t.batch and not production.supplied(w, t.batch):
        raise Invalid("The agreed materials are unavailable.")
    holds = _claims(t)
    for owner, items in holds.items():
        for item, qty in items.items():
            if qty < 1 or qty > available(w, owner, item):
                raise Invalid(f"Insufficient {item} to set aside.")
    for owner, items in holds.items():
        for item, qty in items.items():
            set_aside(w, owner, item, qty)
    for key in places:
        w.economy.occupied[key] = t.actor


def release(w: World, t: Task) -> None:
    for owner, items in _claims(t).items():
        for item, qty in items.items():
            set_aside(w, owner, item, -qty)
    for key in _places(t):
        del w.economy.occupied[key]


def responding(w: World, t: Task) -> bool:
    assigned = w.tasks.get(t.actor)
    return bool(assigned and assigned.verb == "confrontation" and t.verb in POSTURES)


def _available(w: World, t: Task) -> None:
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
    if len(set(t.participants)) != len(t.participants):
        raise Invalid("Repeated participant.")
    for k in t.participants:
        if not together(w, t.actor, k) or k in w.tasks or k in w.civic.imprisoned:
            raise Invalid("The other participant is unavailable.")
        if t.share(k) and (w.people[k].health <= 15 or w.people[k].labor < t.share(k) - t.charged):
            raise Invalid("Leave enough time for all participants.")


def join(w: World, t: Task) -> None:
    """All attendees are checked before anything is reserved or published."""
    for k in t.participants:
        w.tasks[k] = Task(
            actor=k,
            verb="attend",
            town=t.town,
            origin=t.origin,
            target=t.actor,
            item=t.item,
            started=t.started,
            due=t.due,
            elapsed=t.elapsed,
            charged=min(t.charged, t.share(k)),
            cause=t.cause,
            agreement=t.agreement,
            effort=t.share(k),
        )


def separate(w: World, t: Task, *, final: bool = True) -> None:
    for k in t.participants:
        partner = w.tasks.pop(k)
        account_time(w, partner, final=final)


def account_time(w: World, task: Task, *, final: bool = False) -> None:
    """Charge elapsed effort, preserving the unspent part when a task is paused."""
    task.elapsed += w.at - task.started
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
        participants=[t.actor, *t.participants],
        elapsed=t.elapsed + w.at - t.started,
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
            n = w.tasks[n].target
            suspend = False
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
    join(w, t)
    return t


# Time for the operation, independent of the caller. Batches, routes and
# projects quote their own durations below. Unrecognized operations fail closed.
MINUTES = {
    "apply": 5,
    "appoint": 2,
    "reject": 2,
    "inspect": 15,
    "repay": 1,
    "give": 1,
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
    "aid": 1,
    "contest": 60,
    "correct": 5,
    "deny": 5,
    "accuse": 5,
    "gossip": 5,
    "adopt": 30,
    "work": 120,
    "teach": 60,
    "care": 60,
    "move": 15,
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
    "fulfill": 1,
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
    t.town, t.origin = w.people[t.actor].town, w.people[t.actor].site
    _available(w, t)
    if t.commission and t.commission.operation != t.verb:
        raise Invalid("This authorization covers a different undertaking.")
    if t.units <= 0:
        raise Invalid("Choose a positive amount.")
    if t.verb in DECLARATIONS:
        from .politics import procedure

        procedure(w, t, starting=True)
        if t.batch or t.holds or t.locks or t.participants or t.effort:
            raise Invalid("A decision alone cannot claim resources or perform work.")
        return 0
    duration = _terms(w, t)
    if not t.obstacle:
        if t.batch:
            t.effort = t.batch.hours
        _available(w, t)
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
        t.participants.clear()
        t.passive.clear()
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
        t.participants = [t.target]
        return 8 + len(t.words.split()) // 2
    if t.verb == "contest":
        t.effort = 1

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
    if t.verb in {
        "visit",
        "gather",
        "partner",
        "family",
        "project",
        "pledge",
        "adopt",
        "gossip",
        "separate",
        "deny",
        "accuse",
        "correct",
        "will",
        "aid",
        "forgive",
        "ask about harm",
    }:
        # Addressing someone does not obtain their time or imply assent.
        social.check_pair(w, n, t.target)
        if t.verb == "ask about harm":
            t.effort = 1
        if t.verb == "aid":
            t.holds = {n: {t.item or "food": t.units}}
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
        patient(w, t)
        t.participants = [t.target]
        t.passive = [t.target]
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
    skill = ""
    field = ""
    if t.verb == "explain":
        from .appeals import explanation

        explanation(w, t)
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
            return 60
        if t.agreement and t.agreement != pledge.accepted:
            t.obstacle = "That pledge no longer applies."
            return 60
        t.agreement = pledge.accepted
        if not t.item:
            t.units = pledge.units - pledge.delivered
            t.item = pledge.item
        if pledge.item != t.item or t.units > pledge.units - pledge.delivered:
            t.obstacle = "Deliver only what remains of the agreed item."
            return 60
        if not together(w, n, t.target):
            raise Invalid("Find the recipient first.")
        t.holds = {n: {t.item: t.units}}
        return 60
    if t.verb == "contribute":
        offer = social.find(w, n, t.target)
        if not offer or not offer.accepted or offer.kind != "project" or n in offer.contributions:
            t.obstacle = "No outstanding joint work."
            return 60
        if t.agreement and t.agreement != offer.accepted:
            t.obstacle = "That project expired."
            return 60
        t.agreement = offer.accepted
        from . import projects

        try:
            t.batch = projects.bind(w, t, offer)
        except Invalid as exc:
            t.batch = None
            t.obstacle = str(exc)
            return 60
        return t.batch.hours * H
    if t.verb == "work" and n == w.player:
        contract = next(
            (c for c in w.economy.contracts if c.worker == n and c.task == t.item and c.due == w.day),
            None,
        )
        if contract:
            batch = production.plan(w, n, t.item, contract.employer)
            if not batch:
                raise Invalid("You do not have the time or supplies for that shift.")
            t.target = batch.employer = batch.payer = contract.employer
            t.verb = "employment"
            batch.wage = contract.wage
            t.agreement = batch.authority = contract.source
            t.batch = batch

    if t.verb == "employment":
        exchange.appointment(w, t)
        if not any(
            c.source == t.agreement
            and c.worker == n
            and c.task == t.item
            and c.employer == t.target
            and c.town == t.town
            and c.site == t.origin
            and c.due == w.day
            and t.batch
            and t.batch.wage == c.wage
            for c in w.economy.contracts
        ):
            raise Invalid("No current appointment for that shift.")
    if t.verb == "prepare":
        from .meals import check

        check(w, t)
    if t.verb in {"employment", "prepare"} and t.batch:
        return t.batch.hours * H
    if t.verb == "work":
        skill = t.item or production.intention(p)
        t.item = skill
        field = t.target
    if skill:
        if t.batch is None:
            t.batch = production.plan(w, n, skill, economy.work_account(w, n, skill), field)
        if t.batch is None:
            t.obstacle = "Not enough time, materials or access for this work."
            return 60
        if t.batch.account == p.town + " market":
            from . import livelihoods

            if not t.routine and not livelihoods.offer(w, t.batch):
                t.batch = None
                t.obstacle = "No authorized paid shift is available."
                return 60
            if t.batch.privilege:
                t.locks.append(f"share {t.batch.privilege} {t.batch.period}")
        return t.batch.hours * H
    if t.verb not in MINUTES:
        raise Invalid("No physical method has been agreed for this action.")
    return MINUTES[t.verb] * 60


def validate(w: World, t: Task) -> None:
    from . import making

    if t.obstacle:
        raise Invalid(t.obstacle)
    _available(w, t)
    from . import exchange, instruction, kin
    from .politics import procedure

    procedure(w, t)
    from . import staffing

    if t.verb in staffing.PAPERS:
        staffing.check(w, t)
    if t.verb in {"write", "intercept"}:
        from .correspondence import desk

        desk(w, t)
    if t.verb == "work" and t.batch and not staffing.authorized(w, t.actor, t.item):
        raise Invalid("This post is no longer held.")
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
    if t.verb == "repair" and t.batch and t.batch.station.endswith(" roof"):
        from .shelter import roof_access

        if t.agreement != roof_access(w, t.actor, t.batch.station):
            raise Invalid("Permission to repair this roof changed.")
    if t.town and t.town != w.people[t.actor].town:
        raise Invalid("The work was arranged elsewhere.")
    if t.agreement and t.verb in {"contribute", "fulfill"}:
        offer = social.find(w, t.actor, t.target)
        if not offer or offer.accepted != t.agreement or w.day > offer.due:
            raise Invalid("The project terms no longer apply.")
    if t.verb == "explain":
        from .appeals import explanation

        explanation(w, t)
    if t.verb == "request":
        from .appeals import check_request

        check_request(w, t)
    if t.verb == "answer":
        from .appeals import delivery

        delivery(w, t)
    if t.verb in {"carry", "fetch"}:
        from .water import trip

        trip(w, t)
