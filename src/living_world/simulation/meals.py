"""Material alternatives before settlement, when the worker still has time to act."""

from ..domain import Invalid
from ..domain.accounts import increase, transfer
from ..domain.presence import at_service, can_work
from ..domain.resources import Batch
from ..domain.state import DAY, H, Task, World
from . import access, cargo, mandates, needs, production
from .handoffs import acknowledge
from .proposals import Submit


def forecast(w: World, n: str) -> int:
    """The resident knows personal stores, the posted quote and stall availability."""
    person = w.people[n]
    town = person.town
    market = w.economy.markets[town]
    short = needs.need(w, n)
    if not at_service(w, n, "market") or not can_work(w, n):
        return short
    affordable = min(w.economy.stock[town + " market"]["food"], person.coins // market.prices["food"])
    return max(0, short - affordable)


def offer(w: World, n: str, who: str, short: int) -> Batch | None:
    p = w.people[n]
    town = p.town
    shop = town + " market"
    h = mandates.authority(w, town)
    if (
        not h
        or not short
        or not at_service(w, n, "market")
        or (n != who and not access.responsible(w, n, who))
        or p.labor < 2
        or not can_work(w, n)
    ):
        return None
    qty = min(3, short, w.economy.stock[shop]["food"])
    if not qty:
        return None
    return Batch(
        worker=n,
        skill="packing",
        account=shop,
        town=town,
        hours=2,
        rank=p.skills.get("haul", 0),
        improvised=False,
        detail="packing deliveries",
        inputs={"food": qty},
        employer=h.author,
        authority=h.signed,
    )


def local_batch(w: World, n: str, skill: str, *, planning: bool = False) -> Batch | None:
    """Cooking and gathering here use the same tools, water and access as private work."""
    b = production.plan(w, n, skill, n, anticipate=planning)
    if not b or not b.outputs.get("food"):
        return None
    try:
        cargo.prepare_water(w, b, routine=True)
    except Invalid:
        return None
    if not production.workplace(w, b) or not production.sources(w, b, record=False):
        return None
    return b


def options(w: World, n: str, who: str, lack: int) -> dict[str, Batch]:
    """Compare local work before selecting it for oneself or a dependent."""
    if (
        n == w.player
        or who == w.player
        or n in w.suspended
        or not lack
        or not can_work(w, n)
        or who != n
        and not access.responsible(w, n, who)
    ):
        return {}
    choices: dict[str, Batch] = {}
    if packing := offer(w, n, who, lack):
        choices["packing"] = packing
    for skill in ("hearth", "roast", "gather"):
        if batch := local_batch(w, n, skill, planning=True):
            choices[skill] = batch
    return {k: b for k, b in choices.items() if w.at % DAY + b.hours * H <= DAY}


def prepare(w: World, n: str, who: str = "", *, cause: int = 0, submit: Submit) -> bool:
    """One activity with costs, a named beneficiary, and no guarantee of success."""
    who = who or n
    lack = forecast(w, who)
    choices = options(w, n, who, lack)
    if not choices:
        return False
    p = w.people[n]

    def score(item: str) -> int:
        b = choices[item]
        amount = b.inputs["food"] if item == "packing" else b.outputs["food"]
        return (
            min(lack, amount) * 20
            + int(item in {"hearth", "roast"}) * 8
            + int(item == "packing") * 4
            + p.skills.get(item, 0)
        )

    method = max(choices, key=score)
    work = choices[method]
    event = w.emit(
        n,
        "meal plan",
        f"{n} chose {method} to cover {who}'s shortfall of {lack} portions.",
        audience=[],
        choice=method,
        causes=[cause, work.authority],
        changes={k: score(k) for k in choices},
    )
    submit(
        w, Task(actor=n, verb="prepare", item=method, target=who, units=lack, batch=work, cause=event)
    )
    return True


def check(w: World, t: Task, *, starting: bool = False) -> None:
    b = t.batch
    n = t.actor
    p = w.people[n]
    who = t.target
    if who not in w.people:
        raise Invalid("Choose a beneficiary.")
    q = w.people[who]
    if starting:
        actual = offer(w, n, who, t.units) if t.item == "packing" else local_batch(w, n, t.item)
        if not actual or b != actual:
            raise Invalid("The preparation or food yield changed.")
        b = t.batch = actual
    if (
        not b
        or not can_work(w, n)
        or p.labor < b.hours - t.charged
        or q.town != b.town
        or q.away
        or not q.alive
        or who in w.travel
        or (who != n and not access.responsible(w, n, who))
    ):
        raise Invalid("The planned meal or recipient is unavailable.")
    if b.skill == "packing":
        h = mandates.authority(w, b.town)
        if (
            not at_service(w, n, "market")
            or not h
            or h.author != b.employer
            or h.signed != b.authority
            or b.account != b.town + " market"
            or not 1 <= b.inputs.get("food", 0) <= min(3, t.units)
        ):
            raise Invalid("The offer to pay in food is no longer authorized.")


def finish(w: World, t: Task) -> None:
    b = t.batch
    if not b:
        raise Invalid("No meal batch was reserved.")
    n, who = t.actor, t.target
    p = w.people[n]
    if b.skill == "packing":
        units = b.inputs["food"]
        transfer(w, b.account, who, "food", units)
        p.labor -= b.hours - t.charged
        increase(w.economy.work, "packing", b.hours)
        increase(w.economy.markets[b.town].fallback, "labor for food", units)
        result = w.emit(
            n,
            "packing",
            f"{n} packed deliveries for two hours in exchange for {units} portions for {who}.",
            audience=[n, who],
            causes=[b.authority],
            changes={"food": units, "hours": -b.hours},
            practice=b.skill,
        )
    else:
        if not production.produce(w, n, b.skill, n, batch=b, charged=t.charged, routine=True):
            raise Invalid("The food could not be prepared.")
        units = min(t.units, b.outputs["food"])
        result = p.routine.outcome
        if n != who:
            transfer(w, n, who, "food", units)
    if n != who:
        event = w.emit(
            n,
            "food aid",
            f"{n} provided {units} portions for {who}.",
            causes=[result],
            counterparty=who,
            movement=w.assistance(n, who, "food", units),
            audience=[n, who],
            changes={"food": units},
        )
        acknowledge(w, n, who, "food", units, event)


def evening(w: World, *, submit: Submit) -> None:
    for n in w.living():
        if n != w.player and n not in w.travel and needs.need(w, n):
            prepare(w, n, submit=submit)
