"""Quote a shift against one authority, then validate and commit the accepted terms."""

from ..domain import Invalid
from ..domain.accounts import increase
from ..domain.presence import at_service
from ..domain.resources import Batch
from ..domain.state import Task, World
from . import cargo, demand, geography, mandates, production
from .mandates import authority, holds


def workplace(w: World, b: Batch) -> str:
    return (
        ", ".join(sorted({geography.address(w, b.town, k) for k in geography.facilities(w, b)}))
        or w.services[b.town]["market"]
    )


def vacancy(w: World, b: Batch) -> str:
    if not demand.agreed(w, b.worker, b.skill) and not demand.requested(w, b.town, b.skill):
        return f"No shift in {b.skill} is requested. Try ‘propose paid {b.skill}’ at the hiring desk."
    if not terms(w, b):
        return "No authorized paid shift is available."
    return ""


def offer(w: World, b: Batch) -> bool:
    """The worker can claim only a current posting or a personal agreement."""
    return not vacancy(w, b)


def terms(w: World, b: Batch) -> bool:
    """A quote carries the actual payer and signer until this shift ends."""
    paused = w.suspended.get(b.worker)
    if (
        not holds(w, b)
        or not (at_service(w, b.worker, "market") or cargo.attached(w, b))
        or (paused and paused.verb == "work" and paused.batch and paused.batch.payer)
        or w.economy.days_worked.get(b.worker) == w.day
        or b.account != b.town + " market"
    ):
        return False
    if a := demand.agreed(w, b.worker, b.skill):
        if not a.matches(w, b) or workplace(w, b) != a.workplace:
            return False
        b.approval = a.approved
        b.payer, b.wage, b.employer, b.authority = a.payer, a.pay, a.recipient, a.authority
        b.privilege, b.premium, b.period, b.entitlement = (
            a.privilege,
            a.premium,
            a.period,
            a.entitlement,
        )
        return True
    b.approval = 0
    payer, wage = mandates.wage(w, b.worker, b.skill)
    b.privilege, b.premium, b.period, b.entitlement = "", 0, -1, 0
    for key, grant in w.civic.concessions.items():
        period = w.day // grant.period
        if (
            grant.town == b.town
            and grant.skill == b.skill
            and w.civic.custody.get(key) == b.worker
            and period > grant.last_period
        ):
            b.privilege, b.premium, b.period, b.entitlement = key, grant.share, period, grant.authority
            wage += grant.share
            break
    willing = authority(w, b.town, payer == b.town)
    if not willing or willing.committed + wage > willing.limit:
        return False
    b.payer, b.wage, b.employer, b.authority = payer, wage, willing.author, willing.signed
    return True


def accept(w: World, b: Batch) -> None:
    # Requote before accepting a caller's proposed terms. A prepared batch
    # cannot increase the wage, invent an employer or borrow another title.
    quoted = b.model_copy()
    # Demand was checked by quote_shift immediately before this task's own
    # reservation. Repricing here must not subtract its inputs a second time.
    if not terms(w, quoted) or quoted != b:
        raise Invalid("The offered shift or compensation changed.")
    if b.approval:
        del w.civic.shifts[b.worker]
        return
    h = w.economy.hiring.get(b.payer)
    if (
        not h
        or h.revoked
        or h.signed != b.authority
        or h.author != b.employer
        or h.expires <= w.day
        or h.committed + b.wage > h.limit
    ):
        raise Invalid("The payroll authorization has changed.")
    h.committed += b.wage


def contribution(w: World, n: str, batch: Batch) -> bool:
    """Permission for voluntary processing of market stores, never a second wage."""
    return bool(
        batch.account == batch.town + " market"
        and batch.worker == n
        and batch.outputs
        and not batch.payer
        and (at_service(w, n, "market") or cargo.attached(w, batch))
        and authority(w, batch.town)
    )


def quote_shift(w: World, t: Task, *, planning: bool = False) -> Batch | None:
    """A proposed method or quote cannot specify the yield, time or price."""
    from .production import work_account

    n = t.actor
    p = w.people[n]
    shop = p.town + " market"
    proposed = t.batch
    t.item = t.item or production.intention(p)
    if t.units != 1:
        raise Invalid("Choose one shift at a time.")
    if t.work_for:
        account = n if t.work_for == "private" else shop
    elif proposed:
        account = proposed.account
    else:
        account = work_account(w, n, t.item)
    if account not in (shop, n):
        raise Invalid("This work needs an agreement with the beneficiary.")
    if n in w.economy.loads and account == shop:
        carried = cargo.unpack(w, t)
        if carried.payer and not offer(w, carried.model_copy()):
            raise Invalid("The work order has changed.")
        if not carried.payer:
            recheck(w, t.model_copy(update={"batch": carried}))
        return carried
    if account == shop and not at_service(w, n, "market"):
        raise Invalid("Visit the market to check the work order and collect supplies.")
    b = production.plan(w, n, t.item, account, t.target, anticipate=planning)
    if not b:
        t.obstacle = "Not enough time, materials or access for this work."
        return None
    if account == shop:
        if t.work_for == "voluntary":
            if not contribution(w, n, b):
                raise Invalid("The market has not authorized this contribution.")
            grant = authority(w, p.town)
            assert grant
            t.proof = grant.author
            t.agreement = grant.signed
        else:
            bare = b.model_copy()
            if obstacle := vacancy(w, b):
                t.obstacle = obstacle
                return None
            if proposed and not proposed.payer and proposed == bare:
                proposed = None
            if b.privilege:
                t.locks.append(f"share {b.privilege} {b.period}")
    if b.account == n and not planning:
        cargo.prepare_water(w, b)
    if proposed and proposed != b:
        raise Invalid("The proposed work, output or compensation changed.")
    return b


def recheck(w: World, t: Task) -> None:
    b = t.batch
    if not b or (b.worker, b.skill) != (t.actor, t.item) or not holds(w, b):
        raise Invalid("This post is no longer held.")
    if b.account == t.actor:
        return
    if not (cargo.attached(w, b) if b.container else at_service(w, t.actor, "market")):
        raise Invalid("The place of work has changed.")
    if b.payer:
        if w.economy.days_worked.get(t.actor) == w.day:
            raise Invalid("The day's paid shift has been taken.")
    else:
        grant = authority(w, b.town)
        if (
            not contribution(w, t.actor, b)
            or not grant
            or grant.author != t.proof
            or grant.signed != t.agreement
        ):
            raise Invalid("Permission for this contribution changed.")


def deposited(
    w: World,
    b: Batch,
    performance: int,
    authorization: int,
    *,
    delivery: int = 0,
    contents: dict[str, int] | None = None,
) -> None:
    """Only a market receipt can count output. Goods in transit are still in custody."""
    n = b.worker
    if (
        b.payer
        or b.account != b.town + " market"
        or not performance
        or (contents is not None) != bool(delivery)
    ):
        raise Invalid("A contribution requires market work and its delivery.")
    received = {
        k: min(q, contents.get(k, 0)) if contents is not None else q for k, q in b.outputs.items()
    }
    delivered = {k: q for k, q in received.items() if q > 0}
    if not delivered:
        return
    if w.economy.days_worked.get(n) == w.day:
        increase(w.economy.markets[b.town].fallback, "second shift", 1)
    w.emit(
        n,
        "market contribution",
        f"{n} delivered the result of {b.detail} to {b.account} without pay.",
        causes=[performance, authorization, delivery],
        changes=delivered,
    )
