"""A worker can ask for an unposted shift. Only the signer can promise pay."""

from ..domain import DAY, Invalid, content_digest, lots
from ..domain.accounts import cash
from ..domain.deliberation import Alternative
from ..domain.employment import ShiftProposal
from ..domain.presence import at_service, can_address
from ..domain.resources import Batch
from ..domain.state import H, Task, World, timestamp
from . import demand, freight, hiring_desk, production, shifts
from .decisions import Ask, weigh
from .proposals import Submit


def parse(w: World, n: str, text: str) -> Task | None:
    if text.startswith("propose paid "):
        return Task(actor=n, verb="propose paid", item=text.removeprefix("propose paid ").strip())
    if text == "withdraw shift":
        return Task(actor=n, verb=text)
    for verb in ("approve shift", "decline shift"):
        if text.startswith(verb + " "):
            name = text.removeprefix(verb + " ").strip()
            person = next((k for k in w.people if k.casefold() == name), "")
            return Task(actor=n, verb=verb, target=person)
    return None


def candidate(w: World, n: str, skill: str) -> Batch:
    p = w.people[n]
    if n in w.civic.shifts:
        raise Invalid("You already have a shift proposal. Withdraw it first.")
    if not at_service(w, n, "market"):
        raise Invalid("Bring a shift proposal to the market.")
    if demand.requested(w, p.town, skill):
        raise Invalid("There is a call for this work already. Check the offered terms.")
    b = production.quote(w, n, skill, p.town + " market", anticipate=True)
    if not shifts.terms(w, b) or b.employer == n:
        raise Invalid("A different authorized employer with enough payroll must sign.")
    return b


def signature(w: World, b: Batch) -> str:
    return content_digest([shifts.workplace(w, b), b.model_dump()])


def check(w: World, t: Task, *, starting: bool = False) -> None:
    n = t.actor
    if t.batch or t.holds or t.units != 1 or t.docket:
        raise Invalid("A shift proposal cannot take supplies.")
    if t.verb == "propose paid":
        b = candidate(w, n, t.item)
        if starting:
            t.proof = signature(w, b)
            t.target = b.employer
        elif (t.proof, t.target) != (signature(w, b), b.employer):
            raise Invalid("The proposed shift terms changed.")
        return
    withdrawal = t.verb == "withdraw shift"
    a = w.civic.shifts.get(n if withdrawal else t.target)
    if not a or a.event != t.agreement or a.expiry <= w.at or not hiring_desk.here(w, n, a):
        raise Invalid("No matching shift proposal at this desk.")
    if withdrawal:
        return
    if a.approved or not hiring_desk.answerable(w, n, a):
        raise Invalid("The proposal needs its signer and worker here together.")
    if t.verb == "approve shift":
        b = production.quote(w, a.applicant, a.role, a.town + " market", anticipate=True)
        if not shifts.terms(w, b) or signature(w, b) != a.terms:
            raise Invalid("The proposed work or payroll terms changed.")


def file(w: World, t: Task) -> None:
    n = t.actor
    b = candidate(w, n, t.item)
    heard = can_address(w, n, b.employer)
    expiry = w.at + DAY
    event = w.emit(
        n,
        "shift proposal",
        f"{n} asks {b.employer} for {b.hours} hours of {b.skill} at {shifts.workplace(w, b)} for {b.wage} coins.",
        audience=[n, b.employer] if heard else [n],
        causes=[t.decision, b.authority],
        until=expiry,
        urgent=heard and b.employer == w.player,
    )
    w.civic.shifts[n] = ShiftProposal(
        applicant=n,
        recipient=b.employer,
        role=b.skill,
        office="market",
        town=b.town,
        site=w.people[n].site,
        received=event if heard else 0,
        event=event,
        authority=b.authority,
        terms=t.proof,
        experience=w.people[n].skills.get(b.skill, 0),
        expiry=expiry,
        reconsider=w.at,
        payer=b.payer,
        pay=b.wage,
        appointment=b.appointment,
        workplace=shifts.workplace(w, b),
        hours=b.hours,
        outputs=b.outputs,
        inputs=b.inputs,
        privilege=b.privilege,
        premium=b.premium,
        period=b.period,
        entitlement=b.entitlement,
        filed_at=w.at,
    )


def release(w: World, n: str) -> None:
    a = w.civic.shifts.pop(n, None)
    if a and a.approved:
        h = w.economy.hiring.get(a.payer)
        if h and (h.author, h.signed) == (a.recipient, a.authority):
            h.committed -= a.pay


def deliver(w: World, t: Task) -> None:
    t.require_completion(w)
    if t.verb == "propose paid":
        file(w, t)
        return
    if t.verb == "withdraw shift":
        a = w.civic.shifts[t.actor]
        w.emit(
            t.actor,
            "shift withdrawn",
            f"{t.actor} withdrew the offer to work on {a.role}.",
            audience=[t.actor, a.recipient] if a.received else [t.actor],
            causes=[a.event, a.approved],
        )
        release(w, t.actor)
        return
    a = w.civic.shifts[t.target]
    approved = t.verb == "approve shift"
    if approved:
        w.economy.hiring[a.payer].committed += a.pay
        a.expiry = w.at + DAY
        a.decision = t.decision
    action = "approved" if approved else "declined"
    terms = f" Start by {timestamp(a.expiry)}." if approved else ""
    source = w.emit(
        t.actor,
        "shift " + action,
        f"{t.actor} {action} {t.target}’s {a.role} shift for {a.pay} coins.{terms}",
        audience=[t.actor, t.target],
        causes=[a.event, a.received, t.decision, a.authority],
        changes={"wage": a.pay} if approved else {},
        urgent=t.target == w.player,
        until=a.expiry if approved else 0,
    )
    if approved:
        a.approved = source
        a.reconsider = w.at
    else:
        release(w, t.target)
    hiring_desk.update(
        w, t.target, source, "" if approved else f"{t.actor} declined my proposal for {a.role}."
    )


def value(w: World, a: ShiftProposal) -> tuple[int, str]:
    """Price only usable output, allowing for known issues before resupply."""
    town = a.town
    market = w.economy.markets[town]
    shop = town + " market"
    supply = demand.forecast(w, town).stock
    due = w.at + a.hours * H
    costs = a.pay + sum(market.prices.get(item, 0) * q for item, q in a.inputs.items())
    benefit = 0
    reasons = []
    for item, q in a.outputs.items():
        committed = sum(
            other.outputs.get(item, 0)
            for other in w.civic.shifts.values()
            if other.approved and other.town == town and other.expiry > w.at
        )
        stock = supply.get(item, 0) + committed
        stock += freight.assess(w, shop, item, observer=a.recipient).due_by(w.at, due)
        dates = w.economy.dates.get(shop, {}).get(item, {})
        stock -= lots.expired(dates, due // DAY)
        target = market.needs.get(item, 0) + freight.forecast_use(w, town, item)
        useful = min(q, max(0, target - stock))
        benefit += useful * market.prices.get(item, 0)
        reasons.append(
            f"{item}: {stock} expected against {target} needed, {useful} useful from this shift"
        )
    p = w.people[a.recipient]
    relation = p.reputation.get(a.applicant, 0)
    if tie := p.bonds.get(a.applicant):
        relation += tie.trust - tie.resentment
    risk = max(0, 2 - a.experience) + max(0, -relation // 10)
    if cash(w, a.payer) < a.pay:
        risk += a.pay
    reason = (
        f"{a.applicant} proposes {a.role} for {a.pay} coins. "
        + ", ".join(reasons)
        + f". Expected value {benefit}, cost {costs}, allowance for risk {risk}."
    )
    return benefit - costs - risk, reason


def consider(w: World, a: ShiftProposal, ask: Ask, *, submit: Submit) -> None:
    n = a.recipient
    if n == w.player or n in w.tasks or n in w.suspended or not hiring_desk.answerable(w, n, a):
        return
    task = Task(actor=n, verb="approve shift", target=a.applicant, agreement=a.event)
    try:
        check(w, task)
    except Invalid:
        return
    net, reason = value(w, a)
    scores = {"decline shift": 0, "approve shift": net}
    options = {
        k: Alternative(
            reason=reason if k == "approve shift" else "Keep the payroll and materials for other work.",
            score=v,
            basis=[a.received],
        )
        for k, v in scores.items()
    }
    task.verb, task.decision = weigh(
        w, n, reason, scores, ask, kind="shift decision", causes=(a.received,), reasons_for=options
    )
    submit(w, task)


def reviews(w: World, ask: Ask, *, submit: Submit) -> None:
    for worker, a in list(w.civic.shifts.items()):
        if a.expiry <= w.at:
            what = "unused approval" if a.approved else "unanswered proposal"
            w.emit(
                worker,
                "shift lapsed",
                f"{worker}’s {what} for {a.role} expired.",
                causes=[a.event, a.approved],
                audience=[worker, a.recipient] if a.received else [worker],
            )
            release(w, worker)
            continue
        if a.approved:
            continue
        new = not a.received and hiring_desk.authorized(w, a)
        if new:
            a.received = w.emit(
                a.recipient,
                "shift proposal read",
                f"{a.recipient} read {worker}’s proposal for {a.role} at {a.pay} coins.",
                audience=[a.recipient],
                causes=[a.event],
                urgent=a.recipient == w.player,
            )
        if new or a.reconsider <= w.at:
            a.reconsider = w.at + H
            consider(w, a, ask, submit=submit)


def entries(w: World, n: str) -> list[str]:
    result = []
    for a in w.civic.shifts.values():
        if a.applicant == n or a.known(n) and hiring_desk.here(w, n, a):
            state = "approved" if a.approved else "proposed"
            result.append(
                f"{a.applicant} and {a.recipient} · {state} {a.role} at {a.workplace} for {a.hours} hours, {a.pay} coins from {a.payer}. Expires at {timestamp(a.expiry)}."
            )
    return result


def actions(w: World, n: str) -> list[str]:
    result = []
    if a := w.civic.shifts.get(n):
        if hiring_desk.here(w, n, a):
            result.append("withdraw shift")
            if a.approved:
                result.append("travel for work paid " + a.role)
    elif at_service(w, n, "market"):
        skill = production.intention(w.people[n])
        try:
            candidate(w, n, skill)
        except Invalid:
            pass
        else:
            result.append("propose paid " + skill)
    for paper in w.civic.shifts.values():
        if not paper.approved and hiring_desk.answerable(w, n, paper):
            result.extend(["approve shift " + paper.applicant, "decline shift " + paper.applicant])
    return result
