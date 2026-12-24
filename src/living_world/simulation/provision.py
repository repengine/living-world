"""Licensed work, alternative techniques, household relief and settlement of daily nutrition."""

from __future__ import annotations

from ..domain.accounts import increase
from ..domain.presence import at_service, capable_adult
from ..domain.resources import Batch
from ..domain.state import World
from . import needs, payroll, production, survival, water
from .access import ledger, settle
from .sources import depart as depart


def relief_limit(w: World, town: str) -> int:
    """At most one perishable portion in eight. This competes with paid sales."""
    e = w.economy
    donor = e.markets[town].delegate
    if not capable_adult(w, town, donor) or not at_service(w, donor, "market"):
        return 0
    explicit = w.signatures.get("meal offer " + town)
    if explicit is not None and explicit.lstrip("-") == donor:
        willing = explicit == donor
    else:
        willing = (
            donor != w.player
            and donor not in w.tasks
            and donor not in w.suspended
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
        payroll.wage(w, batch, p.routine.outcome, entitlement=grant.performance if grant else 0)
    e.days_worked[n] = w.day
    increase(e.task_log.setdefault(n, {}), skill, 1)
    from .staffing import establish

    establish(w, n, skill, p.routine.outcome)
    return hours


def settle_meals(w: World, town: str, names: list[str]) -> None:
    e = w.economy
    # The day just ended before this boundary's births.
    names = [n for n in names if not w.people[n].born_today(w.day)]
    for n in names:
        book = e.access.pop(n) if n in e.access else ledger(w, n)
        book.willing = w.manages_needs(n)
        base = needs.requirement(w, n)
        aim = e.rations.get(n, base)
        consumed = e.eaten.pop(n, 0)
        drank = e.drink_credit.pop(n, 0)
        if not drank and n not in w.travel and not water.available(w, town):
            e.water_limits[n] = "empty source"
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
