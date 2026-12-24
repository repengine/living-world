"""Separate the beneficiary, the requester and the people who heard a particular reply."""

from ..domain import Invalid
from ..domain.knowledge import remember
from ..domain.presence import can_address, free_listener, present, witness
from ..domain.requests import RequestMemory, Terms
from ..domain.state import Appeal, Revisit, Task, World, timestamp
from . import attendance
from .access import responsible


def release(w: World, helper: str, person: str) -> None:
    """Release this particular review without cancelling anyone else's intention."""
    w.revisit[:] = [q for q in w.revisit if q.key() != ("promise", person, helper)]


def arrange_review(w: World, n: str, view: RequestMemory) -> None:
    release(w, n, view.person)
    if view.promised and (due := view.appointment(w.at)):
        w.revisit.append(
            Revisit(topic="promise", person=view.person, actor=n, due=due, source=view.promised)
        )


def receive(w: World, a: Appeal, source: int, helper: str = "") -> None:
    """Keep who actually received each part. A carer has a separate point of view."""
    event = w.current_event(source)
    if not event or event.at != w.at:
        raise Invalid("A request needs the original exchange.")
    a.received[source] = list(event.audience)
    if event.kind == "further request":
        a.witnesses.extend(n for n in event.audience if n not in a.witnesses)

    for listener in event.audience:
        notes = w.people[listener].requests
        view = notes.get(a.person)
        if view and view.source == a.source:
            view.update(event, listener)
            if view.promised and event.kind in {
                "volunteer",
                "extension",
                "delivery plan",
                "resolved",
                "request lapsed",
                "refusal",
            }:
                arrange_review(w, listener, view)
        elif event.kind in {"appeal", "further request"}:
            if view and view.promised:
                release(w, listener, a.person)
            notes[a.person] = RequestMemory.heard(a, event, listener)

    for n in dict.fromkeys([a.author, a.person]):
        if n not in a.witnesses or n not in event.audience:
            continue
        p = w.people[n]
        if event.kind == "explanation":
            attendance.withdraw(w, helper, n, a.source, source)
            w.revisit[:] = [
                q
                for q in w.revisit
                if not (
                    q.topic == "appeal"
                    and q.person == a.person
                    and q.actor == n
                    and q.waiting_for == helper
                    and q.source > a.source
                )
            ]
        if n == a.person:
            p.last_appeal = source
            if event.kind == "appeal" or (event.kind == "further request" and not a.heard(n, a.source)):
                p.appeal_item = a.item
                p.appeal_pressure = max(p.hunger, p.thirst)
                w.next_appeal[n] = w.day + 7
        if event.kind in {"appeal", "further request", "volunteer", "assistance", "delivery plan"}:
            continue
        if p.focus:
            p.focus.next_review = w.day
        kind = event.kind if n == a.person else "care request " + event.kind
        contact = "" if kind == "unmet" and not a.heard(n, a.source) else helper
        remember(w, n, source, kind, event.text, contact)


def arrange(w: World, a: Appeal, helper: str, lead: int) -> None:
    """A changed meeting requires a new estimate heard by the parties."""
    if lead <= a.lead:
        return
    a.lead = lead
    source = w.emit(
        helper,
        "delivery plan",
        f"{helper} plans to start arranging the delivery at {timestamp(a.dispatch_at)}.",
        audience=a.listeners(helper),
        causes=[a.source, a.promises[helper]],
        until=a.dispatch_at,
    )
    a.causes.append(source)
    receive(w, a, source, helper)


def present_parties(w: World, a: Appeal) -> list[str]:
    """A deadline can pass without anyone witnessing the shortfall."""
    ward = w.people[a.person]
    if not present(w, a.person, a.town):
        return []
    return [
        n
        for n in a.witnesses
        if n in {a.person, a.author}
        and witness(w, n, a.town, ward.site)
        and all(a.heard(n, attempt) for attempt in a.attempts.values())
    ]


def extension(w: World, t: Task) -> Appeal | None:
    """Only the person who asked and heard a volunteer's difficulty can change those terms."""
    matches = [
        a
        for a in w.appeals.values()
        if a.author == t.actor
        and (not t.agreement or a.source == t.agreement)
        and can_extend(w, a, t.target)
    ]
    return matches[0] if len(matches) == 1 else None


def can_extend(w: World, a: Appeal, helper: str) -> bool:
    return (
        not a.revised
        and not a.intake
        and w.at <= a.due
        and helper not in a.refused
        and a.heard(a.author, a.blocked.get(helper, 0))
        and can_address(w, a.author, helper)
        and w.people[a.author].town == a.town
        and a.author not in w.civic.imprisoned
        and (not a.representative or (a.person != w.player and responsible(w, a.author, a.person)))
    )


def can_offer(w: World, n: str, terms: Terms) -> bool:
    """An earlier listener can approach a person without knowing what happened since."""
    view = w.people[n].requests.get(terms.person)
    return bool(
        view
        and view.source == terms.source
        and view.may_answer(w.at)
        and n not in w.civic.imprisoned
        and w.people[n].town == view.town
        and can_address(w, n, terms.person)
    )


def check_in(w: World, t: Task, source: int) -> int:
    """Confirm an existing request in person, before collection or a proposed handoff."""
    n = t.actor
    k = t.delivery.recipient if t.delivery else t.target
    if (
        not can_address(w, n, k)
        or n in w.civic.imprisoned
        or t.collected
        and not free_listener(w, n, k)
    ):
        raise Invalid("The recipient is unavailable here.")
    view = w.people[n].requests.get(k)
    if not view or not view.may_answer(w.at):
        raise Invalid("There is no outstanding request.")
    agreement = t.delivery.agreement if t.delivery else t.agreement
    if agreement and agreement != view.source:
        raise Invalid("The original request changed. Give a new instruction.")
    if (a := w.appeals.get(k)) and a.source == view.source:
        if a.amount == view.amount and a.due == view.due:
            return 0
        if not free_listener(w, n, k):
            raise Invalid("The recipient is unavailable here.")
        event = w.emit(
            n,
            "request balance",
            f"{n} checked with {k}. The request is now for {a.description()} by {timestamp(a.due)}.",
            audience=[n],
            causes=[view.source, source],
            changes={a.item: a.amount},
            until=a.due,
        )
        a.causes.append(event)
        receive(w, a, event)
        if t.delivery and t.handoff_units > a.amount:
            if not t.delivery.partial:
                return event
            t.limit_delivery(a.amount)
        return 0
    if not free_listener(w, n, k):
        raise Invalid("The recipient is unavailable here.")
    event = w.emit(
        n,
        "request closed",
        f"{n} found that {k}'s earlier request for {view.item} was no longer open.",
        audience=[n],
        causes=[view.source, source],
    )
    view.update(w.events[-1], n)
    release(w, n, k)
    return event
