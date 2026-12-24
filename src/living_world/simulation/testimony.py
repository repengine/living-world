"""Transmission and correction. Only received accounts can change a listener's view."""

from ..domain import Invalid
from ..domain.claims import Assertion, Evidence, Relay, learn, withdraw
from ..domain.knowledge import remember
from ..domain.state import Task, World
from .relationships import react

VERBS = frozenset({"accuse", "deny", "correct", "gossip"})


def assertion(w: World, t: Task) -> Assertion:
    if t.verb == "deny" and not t.item:
        t.item = t.actor
    if t.item not in w.people or t.item == t.target or (t.item == t.actor and t.verb == "accuse"):
        raise Invalid("Name a third person as the subject")
    terms = t.assertion or Assertion(issue="theft")
    if terms.intent == "admit" or terms.intent == "invent" and t.verb != "accuse":
        raise Invalid("The intended assertion and its terms disagree.")
    return terms


def reference(w: World, t: Task) -> Evidence:
    terms = t.assertion
    if terms and (terms.intent == "invent" or terms.intent == "admit" and t.verb != "correct"):
        raise Invalid("Choose a statement you actually made.")
    return select(w, t.actor, t.target, t.item, t.verb, t.agreement, terms)


def eligible(e: Evidence, listener: str, verb: str) -> bool:
    if verb == "correct":
        return listener in e.passed and not e.withdrawn
    if e.withdrawn:
        return listener in e.passed and listener not in e.updated
    return (
        listener not in e.passed
        and listener != e.author
        and not any(step.speaker == listener for step in e.route)
    )


def select(
    w: World,
    n: str,
    listener: str,
    subject: str,
    verb: str,
    reference: int = 0,
    terms: Assertion | None = None,
) -> Evidence:
    """Use only the speaker's memory of the matter and any previous disclosure."""
    for e in reversed(w.people[n].reports.values()):
        if (
            (not reference or reference == e.reference)
            and e.subject == subject
            and (verb != "correct" or e.origin in w.people[n].assertions)
            and (not terms or terms.issue == e.kind and (terms.intent != "admit" or e.invented))
            and eligible(e, listener, verb)
        ):
            return e
    raise Invalid("No such report available to pass on")


def _amend(w: World, n: str, listener: str, a: Evidence, admit: bool) -> None:
    p, q = w.people[n], w.people[listener]
    if not a.withdrawn:
        action = "admitted inventing" if admit else "withdrew"
        admission = w.emit(
            n,
            "retraction",
            f"{n} {action} the statement about {a.kind} by {a.subject}.",
            counterparty=listener,
            audience=[n, listener],
            causes=[a.origin],
            channel="report",
        )
        withdraw(p, a, admission, [])
        a.admitted = admit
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
        if a.origin in p.assertions:
            react(w, listener, n, "lie" if a.admitted else "retraction", event)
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


def _declare(w: World, t: Task) -> Evidence:
    terms = assertion(w, t)
    n, listener, subject = t.actor, t.target, t.item
    supports = t.verb != "deny"
    verb = "alleged" if supports else "disputed"
    text = f"{n} {verb} {terms.issue} by {subject}."
    event = w.emit(
        n,
        "allegation" if supports else "denial",
        text,
        counterparty=listener,
        audience=[n, listener],
        channel="report",
    )
    a = Evidence(
        subject=subject,
        kind=terms.issue,
        event=event,
        origin=event,
        at=w.at,
        author=n,
        via="report",
        statement=text,
        confidence=65,
        invented=terms.intent == "invent",
        supports=supports,
        transferable=True,
    )
    w.people[n].assertions[event] = a
    return a


def tell(w: World, t: Task) -> None:
    n, listener = t.actor, t.target
    if t.verb in {"accuse", "deny"}:
        a = _declare(w, t)
        event = a.event
    else:
        a = reference(w, t)
        if t.verb == "correct" or a.withdrawn:
            _amend(w, n, listener, a, bool(t.assertion and t.assertion.intent == "admit"))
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
