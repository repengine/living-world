"""A witness can promise help, then reconsider how to supply it when the time comes."""

from ..domain import rations
from ..domain.accounts import available, free_jar, room
from ..domain.participation import Delivery
from ..domain.presence import at_service, can_address, can_answer
from ..domain.requests import Terms
from ..domain.resources import JAR
from ..domain.state import Appeal, H, Invalid, Meeting, Task, World
from . import attendance, directions, errands, journeys, outreach, request_news, water
from .proposals import Submit

KEEP_TIME = 50


def interest(w: World, a: Terms, n: str) -> int:
    p = w.people[n]
    score = p.traits.get("empathy", 50) + p.reputation.get(a.person, 0)
    if b := p.bonds.get(a.person):
        score += b.obligation * 8 + b.trust - b.resentment
    if (note := p.requests.get(a.person)) and note.source == a.source and note.promised:
        score += 25
    return score


def reserve(w: World, n: str, item: str) -> int:
    return {"food": rations.remaining(w, n), "coins": 8}.get(item, 0)


def direct_supply(w: World, a: Terms, n: str, *, keep: int = 0) -> tuple[int, int]:
    """How much can change hands here and by when? Consent is still checked at handoff."""
    if n in w.tasks or not request_news.can_offer(w, n, a):
        return 0, 0
    if a.item != "water":
        if w.at + attendance.HANDOFF > a.due:
            return 0, 0
        return max(0, min(a.amount, available(w, n, a.item) - keep)), attendance.HANDOFF
    for qty in range(min(a.amount, JAR, room(w, a.person)), 0, -1):
        try:
            quote = water.carrying(w, n, a.item, a.person, qty)
        except Invalid:
            continue
        duration = H if quote.draw else attendance.HANDOFF
        if w.at + duration <= a.due:
            return qty, duration
    return 0, 0


def order(a: Terms, *, deadline: int, budget: int = 0, partial: bool = False) -> Delivery:
    return Delivery(
        recipient=a.person,
        method="answer",
        agreement=a.source,
        partial=partial,
        deadline=deadline,
        budget=budget,
    )


def offer(w: World, a: Appeal, n: str) -> errands.Offer | None:
    """Look at the helper's own means and known sources. Only a visit can secure the load."""
    if n in w.tasks or n in w.suspended or not can_answer(w, a, n) or w.people[n].age < 14:
        return None
    value = interest(w, a, n)
    desired = a.amount
    direct, duration = direct_supply(w, a, n, keep=reserve(w, n, a.item))
    evidence = []
    if a.item == "water":
        desired = min(desired, room(w, a.person), JAR)
        if not at_service(w, n, "water") and (report := directions.current_service(w, n, "water")):
            evidence.append(report.source)
            desired = min(desired, free_jar(w, n) + (report.service or 0))
    if not desired:
        return None
    options = []
    if direct:
        qty = min(desired, direct)
        t = Task(actor=n, verb="answer", target=a.person, item=a.item, units=qty, cause=a.source)
        options.append(errands.Offer(t, value, 0, duration, tuple(evidence)))
    if direct < desired and (a.item != "water" or not at_service(w, n, "water")):
        deadline = attendance.free_until(w, n, a.due)
        delivery = order(a, deadline=deadline, partial=True)
        offers = errands.options(
            w, n, a.item, desired, delivery, value=value - 5 * desired, protected=reserve(w, n, "coins")
        )
        options.extend(offers.values())
    return max(options, key=lambda o: (o.task.handoff_units, o.score), default=None)


def consider(w: World, a: Appeal, n: str, *, submit: Submit) -> int:
    """A voluntary promise sets an earlier review if collection and return will take time."""
    if a.person not in w.people[n].bonds or not (plan := offer(w, a, n)):
        return H
    if plan.score >= 75 and plan.task.handoff_units >= a.amount:
        submit(w, Task(actor=n, verb="volunteer", target=a.person, decision=a.source))
        if plan.task.delivery and n in a.pledged:
            return H + plan.duration - attendance.HANDOFF
    elif plan.score < 25:
        submit(w, Task(actor=n, verb="refuse", target=a.person, decision=a.source))
    return H


def begin(
    w: World, a: Appeal, plan: errands.Offer, amount: int, *, after: int = 0, submit: Submit
) -> int:
    t = plan.task
    t.limit_delivery(min(t.handoff_units, amount))
    if not t.delivery:
        t.decision = after
        submit(w, t)
        return t.units if t.actor in w.tasks else 0
    purpose = f"make {t.handoff_item} by {t.item} work" if t.verb == "work" else f"{t.verb} {t.item}"
    t.decision = w.emit(
        t.actor,
        "supply decision",
        f"{t.actor} chose to {purpose} for {a.person}.",
        choice=t.verb,
        audience=[t.actor],
        causes=[a.source, after, *plan.evidence],
        changes={"amount": t.handoff_units, "time": plan.duration, "burden": plan.cost},
    )
    why = journeys.consider(
        w,
        t.actor,
        f"bring {t.handoff_item} to {a.person}",
        errands.stops(w, t),
        value=plan.value,
        decision=t.decision,
        due=t.delivery.deadline,
        reason=f"{a.person} asked for {t.handoff_item}.",
        submit=submit,
    )
    return 0 if why else t.handoff_units


def dispatch(w: World, a: Appeal, *, submit: Submit) -> None:
    if a.dispatched or w.at != a.dispatch_at:
        raise Invalid("The delivery window is not open.")
    a.dispatched = True
    _respond(w, a, a.witnesses, submit=submit)
    if a.person not in w.tasks and not any(a.heard(a.author, event) for event in a.blocked.values()):
        outreach.reconsider(w, a, a.source, submit=submit)


def invited(w: World, a: Appeal, k: str, *, submit: Submit) -> None:
    if k == w.player:
        return
    lead = consider(w, a, k, submit=submit)
    if k in a.refused:
        return
    if a.dispatched:
        _respond(w, a, [k], submit=submit)
    elif w.at + lead >= a.due:
        a.dispatched = True
        _respond(w, a, a.witnesses, submit=submit)
    else:
        request_news.arrange(w, a, k, lead)


def _respond(w: World, a: Appeal, listeners: list[str], *, after: int = 0, submit: Submit) -> None:
    willing = []
    for n in listeners:
        if (
            n in {a.representative, w.player}
            or n in a.informed
            or n in a.refused
            or not can_answer(w, a, n)
            or n in w.tasks
            or n in w.suspended
        ):
            continue
        view = w.people[n].requests.get(a.person)
        if not view or not view.may_answer(w.at) or view.source != a.source:
            continue
        if view.promised:
            request_news.release(w, n, a.person)
        if a.intake:
            attendance.Declined(a.person, intake=a.intake).record(
                w, Task(actor=n, verb="answer", cause=a.source)
            )
            continue
        if (view.amount, view.due) != (a.amount, a.due):
            try:
                request_news.check_in(
                    w, Task(actor=n, verb="answer", target=a.person, agreement=a.source), view.latest
                )
            except Invalid:
                continue
        plan = offer(w, a, n)
        if plan and plan.score >= KEEP_TIME:
            # The requester can prefer an existing promise and a familiar supplier.
            # A volunteer's private reasons for helping cannot rank other witnesses.
            listener = a.author if can_address(w, n, a.author) else a.person
            judge = w.people[listener]
            tie = judge.bonds.get(n) if listener in a.witnesses else None
            trust = tie.trust - tie.resentment if tie else 0
            willing.append(((a.heard(listener, a.promises.get(n, 0)), trust, -plan.duration), n, plan))
        elif n in a.pledged and n not in a.blocked and n not in a.attempts and not plan:
            try:
                submit(
                    w,
                    Task(
                        actor=n,
                        verb="explain",
                        target=a.person,
                        cause=a.source,
                        decision=after,
                        agreement=a.source,
                    ),
                )
            except Invalid as exc:
                w.emit(n, "blocked", f"{n} could not explain. {exc}", audience=[n], causes=[a.source])
    remaining = a.amount
    for _, n, candidate in sorted(willing, key=lambda case: case[0], reverse=True):
        try:
            remaining -= begin(w, a, candidate, remaining, after=after, submit=submit)
        except Invalid as exc:
            w.emit(n, "blocked", f"{n} could not set out. {exc}", audience=[n], causes=[a.source])
        if not remaining:
            break


def follow(
    w: World, n: str, meeting: Meeting, source: int, *, submit: Submit, arrived: bool = False
) -> None:
    """Review a promise even when the request has changed or closed out of sight."""
    p = w.people[n]
    k = meeting.person
    view = p.requests.get(k)
    if (
        n == w.player
        or n in w.tasks
        or n in w.travel
        or n in w.suspended
        or n in w.civic.imprisoned
        or p.away
        or not p.alive
        or not view
        or not view.may_answer(w.at)
        or view.promised != meeting.source
    ):
        return
    statement = view.statements[-1]
    if view.town == p.town and can_address(w, n, k):
        proposed = Task(actor=n, verb="answer", target=k, agreement=view.source)
        try:
            if not request_news.check_in(w, proposed, source):
                _respond(w, w.appeals[k], [n], after=source, submit=submit)
            return
        except Invalid as exc:
            why = str(exc)
    elif not arrived and view.town == p.town and p.site != statement.site:
        # The person's last address comes from the encounter, not a live locator.
        stop = attendance.meeting(statement.site, meeting)
        journeys.consider(
            w,
            n,
            f"meet {k} about the promised {view.item}",
            [stop],
            value=interest(w, view, n),
            alternatives=KEEP_TIME,
            decision=meeting.source,
            due=view.due,
            reason=f"I heard the request at {statement.site}.",
            submit=submit,
        )
        return
    else:
        why = f"I could not reach {k} about the {view.item}."
    w.emit(n, "missed meeting", why, audience=[n], causes=[meeting.source, source, statement.event])
