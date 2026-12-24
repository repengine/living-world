"""Transmission and correction. Only received accounts can change a listener's view."""

from ..domain import Invalid
from ..domain.claims import Evidence, Relay, learn, withdraw
from ..domain.knowledge import remember
from ..domain.state import World
from .relationships import react


def eligible(e: Evidence, listener: str, verb: str) -> bool:
    if verb == "correct":
        return listener in e.passed and not e.withdrawn and e.invented
    if e.withdrawn:
        return listener in e.passed and listener not in e.updated
    return (
        listener not in e.passed
        and listener != e.author
        and not any(step.speaker == listener for step in e.route)
    )


def select(w: World, n: str, listener: str, subject: str, verb: str, reference: int = 0) -> Evidence:
    """Use only the speaker's memory of the matter and any previous disclosure."""
    for e in reversed(w.people[n].reports.values()):
        if (
            (not reference or reference == e.reference)
            and e.subject == subject
            and eligible(e, listener, verb)
        ):
            return e
    raise Invalid("No such report available to pass on")


def _amend(w: World, n: str, listener: str, a: Evidence) -> None:
    p, q = w.people[n], w.people[listener]
    if not a.withdrawn:
        admission = w.emit(
            n,
            "retraction",
            f"{n} admitted inventing the accusation against {a.subject}.",
            counterparty=listener,
            audience=[n, listener],
            causes=[a.origin],
            channel="report",
        )
        withdraw(p, a, admission, [])
    prior = q.reports.get(a.origin)
    text = f"{n} told {listener} that the claim of {a.kind} by {a.subject} was withdrawn."
    event = w.emit(
        n,
        "correction",
        text,
        counterparty=listener,
        audience=[n, listener],
        causes=[a.withdrawn, a.passed[listener]],
        channel="report",
    )
    a.updated[listener] = event
    if prior and not prior.withdrawn:
        step = Relay(event=event, at=w.at, speaker=n, listener=listener, via="report", confidence=100)
        withdraw(q, prior, event, [*a.correction, step])
        if a.invented:
            react(w, listener, n, "lie", event)
    remember(q, w.at, event, "correction", text, n, via="report", source=n)


def describe(n: str, a: Evidence) -> str:
    position = "suspects" if a.tentative else "reported" if a.supports else "disputed"
    incident = a.occasion.describe() if a.occasion else a.kind
    return f"{n} {position} {a.subject} in connection with {incident}."


def _receive(w: World, n: str, listener: str, a: Evidence, event: int) -> None:
    q = w.people[listener]
    trust = q.bonds[n].trust if n in q.bonds else 0
    confidence = max(0, min(a.confidence - 10, 50 + trust // 2))
    statement = describe(n, a)
    if a.route:
        statement += f" The account came from {a.claimant}."
    step = Relay(
        event=event, at=w.at, speaker=n, listener=listener, via="report", confidence=confidence
    )
    # Two people who were there can testify separately. Further repetitions
    # keep the same source even when they return by a different route.
    direct = a.via in {"observation", "sight", "sound"}
    received = Evidence(
        event=event,
        origin=event if direct else a.origin,
        basis=a.event if direct else a.basis,
        occasion=a.occasion,
        tentative=a.tentative,
        at=w.at,
        author=n,
        via="report",
        statement=statement,
        supports=a.supports,
        confidence=confidence,
        route=[*a.route, step],
        transferable=True,
    )
    a.passed[listener] = event
    learn(q, a.subject, a.kind, received)
    remember(q, w.at, event, "report", statement, n, via="report", source=n)


def tell(w: World, n: str, listener: str, subject: str, verb: str, reference: int) -> None:
    if verb == "accuse":
        # The unsupported allegation is the speaker's assertion. Its listener
        # has no access to the intention or a supposed underlying event.
        text = f"{n} alleged that {subject} had stolen something."
        event = w.emit(
            n, "allegation", text, counterparty=listener, audience=[n, listener], channel="report"
        )
        a = Evidence(
            subject=subject,
            kind="theft",
            event=event,
            origin=event,
            at=w.at,
            author=n,
            via="report",
            statement=text,
            confidence=65,
            invented=True,
            transferable=True,
        )
        w.people[n].assertions[event] = a
    else:
        a = select(w, n, listener, subject, verb, reference)
        if verb == "correct" or a.withdrawn:
            _amend(w, n, listener, a)
            return
        event = w.emit(
            n,
            "testimony",
            describe(n, a),
            counterparty=listener,
            audience=[n, listener],
            causes=[a.event],
            channel="report",
        )
    _receive(w, n, listener, a, event)


def dispute(w: World, n: str, listener: str, subject: str) -> None:
    subject = subject or n
    if subject not in w.people:
        raise Invalid("Name a person whose conduct you mean to defend.")
    q = w.people[listener]
    text = f"{n} disputes the accusation against {subject}."
    event = w.emit(n, "denial", text, counterparty=listener, audience=[n, listener], channel="report")
    trust = q.bonds[n].trust if n in q.bonds else 0
    confidence = max(10, min(90, 45 + trust // 2))
    step = Relay(
        event=event, at=w.at, speaker=n, listener=listener, via="report", confidence=confidence
    )
    learn(
        q,
        subject,
        "theft",
        Evidence(
            event=event,
            origin=event,
            at=w.at,
            author=n,
            via="report",
            statement=text,
            supports=False,
            confidence=confidence,
            transferable=True,
            route=[step],
        ),
    )
    remember(q, w.at, event, "denial", text, n, via="report", source=n)
