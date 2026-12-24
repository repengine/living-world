"""Binding, reservation and release for work that occupies the simulation clock."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.accounts import increase, inventory
from ..domain.resources import Batch
from ..domain.state import H, Task, World
from . import economy, production, social


def reserve(w: World, t: Task) -> None:
    """Supplies in a task remain part of the balance sheet but cannot be spent twice."""
    b = t.batch
    if not b:
        return
    if any(k in w.economy.occupied for k in b.places()):
        raise Invalid("Someone is using the required workspace.")
    if not production.supplied(w, b):
        raise Invalid("The agreed materials are unavailable.")
    for account, items in b.supplies().items():
        for item, qty in items.items():
            inventory(w, account)[item] -= qty
    for place in b.places():
        w.economy.occupied[place] = t.actor


def release(w: World, t: Task) -> None:
    if b := t.batch:
        for account, items in b.supplies().items():
            for item, qty in items.items():
                increase(inventory(w, account), item, qty)
        for place in b.places():
            del w.economy.occupied[place]


def join(w: World, t: Task) -> None:
    """Block the partner's clock for precisely the same interval as the lead."""
    if not t.partner:
        return
    b = t.batch
    k = t.partner
    if not b or k in w.tasks or k in w.travel or k in w.civic.imprisoned or k == t.actor:
        raise Invalid("The other participant is unavailable.")
    w.tasks[k] = Task(
        actor=k,
        verb="attend",
        town=t.town,
        target=t.actor,
        item=t.item,
        started=t.started,
        due=t.due,
        elapsed=t.elapsed,
        charged=t.charged,
        cause=t.cause,
        agreement=t.agreement,
        batch=Batch(
            worker=k,
            account=k,
            skill=b.skill,
            detail=b.detail,
            rank=w.people[k].skills.get(b.skill, 0),
            town=t.town,
            hours=b.hours,
            improvised=False,
        ),
    )


def separate(w: World, t: Task, *, final: bool = True) -> None:
    if not t.partner:
        return
    partner = w.tasks.pop(t.partner)
    account_time(w, partner, final=final)


def account_time(w: World, task: Task, *, final: bool = False) -> None:
    """Charge each elapsed whole hour once. A cancelled part hour is also spent."""
    task.elapsed += w.at - task.started
    task.started = w.at
    if task.batch:
        spent = min(task.batch.hours, (task.elapsed + (H - 1 if final else 0)) // H)
        p = w.people[task.actor]
        p.labor = max(0, p.labor - (spent - task.charged))
        task.charged = spent


def stop(w: World, n: str, *, suspend: bool = False) -> Task:
    if suspend and n in w.suspended:
        raise Invalid("Finish your earlier interrupted task or cancel this one.")
    if w.tasks[n].verb == "attend":
        n = w.tasks[n].target
        suspend = False
    task = w.tasks.pop(n)
    separate(w, task, final=not suspend)
    release(w, task)
    account_time(w, task, final=not suspend)
    task.due -= w.at
    if suspend:
        w.suspended[n] = task
    return task


def resume(w: World, n: str) -> Task:
    if n in w.travel or n in w.tasks or n not in w.suspended or n in w.civic.imprisoned:
        raise Invalid("No interrupted work is available.")
    t = w.suspended[n]
    if t.town != w.people[n].town:
        raise Invalid("Return to the place where work began.")
    validate(w, t)
    if t.partner and t.batch and w.people[t.partner].labor < t.batch.hours - t.charged:
        raise Invalid("Leave enough time for both participants.")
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


def bind(w: World, t: Task, seconds: int) -> int:
    """Bind the physical operation and its exact terms once, before time passes."""
    n = t.actor
    p = w.people[n]
    t.town = p.town
    from . import making, ways

    if t.verb in making.ACTIONS:
        duration = making.bind(w, t)
        reserve(w, t)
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
        reserve(w, t)
        return hours * H
    if t.verb == "repair" and (t.item in {"clothes", "roof"} or t.item.endswith(" roof")):
        from .shelter import repair_plan

        t.batch = repair_plan(w, t)
        reserve(w, t)
        return t.batch.hours * H
    if t.verb == "repair" and t.routine:
        return t.units * H
    if t.item in {"well", "cistern"} and t.verb in {"prospect", "build", "repair"}:
        from .water import water_options

        if t.verb + " " + t.item not in water_options(w, n):
            t.obstacle = "The site, working time or materials are unavailable."
            return 60
    skill = ""
    field = ""
    if t.verb == "petition" and t.item == "delegate":
        return H
    if t.verb == "answer":
        appeal = w.appeals.get(t.target)
        if appeal:
            t.agreement = appeal.source
            if appeal.item == "water":
                return H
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
        return 300
    if t.verb == "contribute":
        offer = social.find(w, n, t.target)
        if not offer or not offer.accepted or offer.kind != "project" or n in offer.contributions:
            t.obstacle = "No outstanding joint work."
            return seconds
        if t.agreement and t.agreement != offer.accepted:
            t.obstacle = "That project expired."
            return 60
        t.agreement = offer.accepted
        from . import projects

        try:
            t.batch = projects.bind(w, t, offer)
            reserve(w, t)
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
            w.economy.contracts.remove(contract)
    if t.verb in {"employment", "prepare"} and t.batch:
        reserve(w, t)
        return t.batch.hours * H
    if t.verb == "work":
        skill = t.item or production.trade(p.work)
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
            if t.batch.payer:
                livelihoods.accept(w, t.batch)
        reserve(w, t)
        return t.batch.hours * H
    return seconds


def validate(w: World, t: Task) -> None:
    from . import making

    if t.obstacle:
        raise Invalid(t.obstacle)
    if t.verb in making.ACTIONS:
        making.check(w, t)
    if t.verb == "move":
        from .ways import route

        route(w, t)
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
    if t.agreement and t.verb == "answer":
        appeal = w.appeals.get(t.target)
        if not appeal or appeal.source != t.agreement:
            raise Invalid("That request has ended.")
