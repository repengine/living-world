"""Occupancy and consent follow the participant's physical role in the work."""

from ..domain.participation import Attendance, ExpectedDelivery
from ..domain.presence import asleep, together
from ..domain.requests import witnessed_intake
from ..domain.state import DAY, H, Invalid, Meeting, Revisit, Stop, Task, World, timestamp
from . import timing

# A hand-to-hand exchange takes this interval, including when it is the
# final part of a longer collection. The recipient does no production.
HANDOFF = 60


class Declined(Invalid):
    def __init__(self, person: str, *, intake: int = 0) -> None:
        self.person = person
        self.intake = intake
        super().__init__(
            f"{person} no longer needs the delivery." if intake else f"{person} declined the offer."
        )

    def record(self, w: World, t: Task) -> int:
        source = w.emit(
            self.person,
            "unneeded delivery" if self.intake else "declined",
            str(self),
            counterparty=t.actor,
            audience=[t.actor, self.person],
            causes=[t.cause, t.decision, self.intake],
        )
        if self.intake and (a := w.appeals.get(self.person)) and a.intake == self.intake:
            witnessed_intake(w, a, t.actor, source)
        return source


def check(w: World, t: Task, k: str, r: Attendance, *, inviting: bool = False) -> None:
    if not together(w, t.actor, k) or k in w.tasks or k in w.civic.imprisoned:
        raise Invalid("The other participant is unavailable.")
    q = w.people[k]
    if t.share(k) and (q.health <= 15 or q.labor < t.share(k) - t.charged):
        raise Invalid("Leave enough time for all participants.")
    if not r.basis:
        return
    # A debt, an accepted undertaking or a person's own request already
    # identifies the recipient's right. No such authority comes from a donor.
    if r.basis == "request" and t.verb == "answer":
        if (a := w.appeals.get(k)) and a.intake and a.source == t.agreement:
            raise Declined(k, intake=a.intake)
    if r.basis in {"request", "obligation"}:
        return
    if k == w.player:
        if inviting and not authorized(w, k, r):
            raise Invalid("The recipient must agree first.")
        return
    if r.basis == "provision" and not w.manages_needs(k):
        raise Invalid("The recipient is not expecting a delivery.")
    if r.basis in {"offer", "provision"} and not welcomes(w, k, t.actor):
        raise Declined(k)


def welcomes(w: World, recipient: str, proposer: str) -> bool:
    """A person who distrusts this offer may also refuse the proposer's help in person."""
    q = w.people[recipient]
    b = q.bonds.get(proposer)
    return q.reputation.get(proposer, 0) >= -5 and (not b or b.trust >= max(0, b.resentment))


def authorized(w: World, k: str, r: Attendance) -> bool:
    return (
        k != w.player
        or r.basis in {"obligation", "request"}
        or r.basis == "care"
        and w.routines
        or r.basis == "provision"
        and w.manages_needs(k)
    )


def schedule(w: World, t: Task, seconds: int) -> None:
    if not t.valid_assistance():
        raise Invalid("The person being assisted has changed.")
    # Preserve the quoted interval across interruption, resume and replay.
    if (t.water and not t.water.draw) or any(r.role == "recipient" for r in t.roles.values()):
        t.handoff = HANDOFF
    else:
        t.handoff = 0
    for k, r in t.roles.items():
        if r.role != "recipient" or r.state == "missed":
            continue
        if not authorized(w, k, r):
            raise Invalid("The recipient must agree first.")
        if seconds < t.handoff:
            raise Invalid("Allow time for the handoff.")
        r.after = seconds - t.handoff
        if r.after:
            r.state = "expected"


def accept(w: World, t: Task, k: str, r: Attendance, *, inviting: bool) -> bool:
    """A failed optional invitation cannot revoke another participant's place."""
    try:
        check(w, t, k, r, inviting=inviting)
        return True
    except Invalid as exc:
        if not r.optional:
            raise
        r.state = "missed"
        r.declined = isinstance(exc, Declined)
        return False


def available(w: World, t: Task, *, inviting: bool = False) -> None:
    for k, r in t.roles.items():
        if r.state == "present":
            accept(w, t, k, r, inviting=inviting)


def meeting(site: str, reason: Meeting) -> Stop:
    """Allow time for an exchange. The appointment grants no rights to one."""
    return Stop(
        destination="site:" + site,
        review="meeting",
        meeting=reason,
        seconds=HANDOFF,
    )


def handoff(site: str, offer: Task, *recipients: str) -> Stop:
    """Bind the proposed meeting to a leg of the carrier's own plan."""
    return Stop(
        destination="site:" + site,
        task=offer,
        seconds=HANDOFF,
        recipients=list(recipients) or [offer.target],
    )


def timely_drink(w: World, n: str, at: int) -> bool:
    """A requested drink or a late supply can warrant a separate intake review."""
    elapsed = at % DAY
    return bool(
        elapsed
        and elapsed + timing.MINUTES["drink"] * 60 <= DAY
        and (w.people[n].thirst or elapsed >= timing.DRINKS[-1] * H)
    )


def expect(w: World, t: Task, k: str, site: str, at: int, source: int) -> None:
    """Only an intended recipient present for the arrangements can plan around them."""
    n, verb, item = t.actor, t.verb, t.handoff_item
    if at <= w.at or not together(w, n, k) or w.people[k].site != site:
        return
    if asleep(w, k):
        return
    p = w.people[k]
    appeal = w.appeals.get(k) if verb == "answer" else None
    agreement = appeal.source if appeal else t.agreement if verb == "provide" else 0
    heard = w.emit(
        n,
        "expected delivery",
        f"{k} expects {n} to bring {item} here around {timestamp(at)}.",
        audience=appeal.listeners(n) if appeal else [n, k],
        counterparty=k,
        until=at + HANDOFF,
        causes=[source, agreement],
    )
    p.deliveries[n] = ExpectedDelivery(
        town=p.town, site=site, item=item, at=at, source=heard, agreement=agreement
    )
    if (
        appeal
        and appeal.author in w.events[-1].audience
        and appeal.peer
        and n in appeal.witnesses
        and at + HANDOFF < appeal.due
        and not any(q.topic == "appeal" and q.person == k for q in w.revisit)
    ):
        w.revisit.append(
            Revisit(
                actor=appeal.author,
                person=k,
                topic="appeal",
                waiting_for=n,
                due=at + HANDOFF,
                source=heard,
            )
        )
    if (
        (
            verb == "fetch"
            or item == "water"
            and verb in {"answer", "carry"}
            and timely_drink(w, k, at + HANDOFF)
        )
        and w.manages_needs(k)
        and at + HANDOFF < (w.day + 1) * DAY
        and not any(q.person == k and q.topic == "drink" for q in w.revisit)
    ):
        w.revisit.append(
            Revisit(actor=k, person=k, topic="drink", waiting_for=n, due=at + HANDOFF, source=heard)
        )


def withdraw(w: World, n: str, k: str, agreement: int, source: int) -> None:
    """Only a personally received correction supersedes an appointment."""
    p = w.people[k]
    event = w.current_event(source)
    due = p.deliveries.get(n)
    if not due or due.agreement != agreement or not event or k not in event.audience:
        return
    del p.deliveries[n]
    for q in w.revisit:
        if q.topic == "drink" and q.person == k and q.source == due.source:
            q.due, q.source = w.at, source


def expected(w: World, n: str) -> dict[str, ExpectedDelivery]:
    p = w.people[n]
    return {
        k: due
        for k, due in p.deliveries.items()
        if due.at + HANDOFF > w.at and (due.town, due.site) == (p.town, p.site)
    }


def free_until(w: World, n: str, before: int) -> int:
    """What the person already has reason to expect, including a promised handover."""
    for appointment in w.revisit:
        if appointment.actor == n and appointment.topic != "promise":
            before = min(before, appointment.due)
    for order in w.orders:
        if order.actor == n:
            before = min(before, order.due)
    for due in expected(w, n).values():
        before = min(before, due.at)
    for request in w.people[n].requests.values():
        if review := request.appointment(w.at):
            before = min(before, review)
    return before


def announced(w: World, n: str) -> list[str]:
    lines = []
    for k, due in expected(w, n).items():
        lines.append(f"You expect {k} to bring {due.item} here around {timestamp(due.at)}.")
    return lines


def join(w: World, t: Task) -> None:
    """A participant's own elapsed time starts at their actual engagement."""
    for k, role in t.roles.items():
        if role.state == "expected":
            expect(w, t, k, t.origin, t.started + role.after - t.elapsed, t.cause)
        elif role.role == "recipient" and role.state == "present":
            notice = w.people[k].deliveries.get(t.actor)
            if notice and notice.item == t.handoff_item:
                del w.people[k].deliveries[t.actor]
    for k in t.participants:
        if k in w.tasks:
            continue
        w.tasks[k] = Task(
            actor=k,
            verb="attend",
            attending=t.verb,
            town=t.town,
            origin=t.origin,
            target=t.actor,
            item=t.item,
            started=t.started,
            due=t.due,
            elapsed=t.elapsed - t.roles[k].after,
            charged=min(t.charged, t.share(k)),
            cause=t.cause,
            agreement=t.agreement,
            effort=t.share(k),
        )


def convene(w: World, t: Task) -> None:
    """Completion at the same instant frees a participant before a new stage begins."""
    from .occupation import account_time, stop

    incoming = [
        (k, r)
        for k, r in t.roles.items()
        if r.state == "expected" and t.started + r.after - t.elapsed == w.at
    ]
    if not incoming:
        return
    # Check everyone before committing a single new attendance.
    accepted = []
    for k, r in incoming:
        try:
            if accept(w, t, k, r, inviting=True):
                accepted.append(r)
        except Invalid as exc:
            if isinstance(exc, Declined):
                exc.record(w, t)
            stop(w, t.actor, reason=f"{t.verb} interrupted. {exc}")
            return
    for k in t.participants:
        account_time(w, w.tasks[k])
    account_time(w, t)
    for role in accepted:
        role.state = "present"
    join(w, t)
