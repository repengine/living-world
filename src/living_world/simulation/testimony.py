"""Transmission and correction. Only received accounts can change a listener's view."""

from ..domain import Invalid
from ..domain.claims import Assertion, Channel, Dispatch, Evidence, Relay, learn, withdraw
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
    if terms.intent in {"admit", "withdraw"} or terms.intent == "invent" and t.verb != "accuse":
        raise Invalid("The intended assertion and its terms disagree.")
    return terms


def reference(w: World, t: Task) -> Evidence:
    terms = t.assertion
    if t.verb == "write":
        if t.agreement or not t.citation:
            raise Invalid("A report needs its own source.")
        verb = "correct" if terms and terms.intent in {"admit", "withdraw"} else "gossip"
        subject = ""
        event = t.citation
    else:
        verb, subject, event = t.verb, t.item, t.agreement
    if terms and (
        terms.intent == "invent" or terms.intent in {"admit", "withdraw"} and verb != "correct"
    ):
        raise Invalid("Choose a statement you actually made.")
    return select(w, t.actor, t.target, subject, verb, event, terms)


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
            and (e.subject == subject or not subject and reference)
            and (verb != "correct" or e.origin in w.people[n].assertions)
            and (not terms or terms.issue == e.kind and (terms.intent != "admit" or e.invented))
            and eligible(e, listener, verb)
        ):
            return e
    raise Invalid("No such report available to pass on")


def prepare(w: World, t: Task, a: Evidence) -> Dispatch:
    """Take a detached copy before handoff. Inferences and declarations retain their source."""
    revising = bool(
        a.withdrawn
        or t.verb == "correct"
        or t.assertion
        and t.assertion.intent in {"admit", "withdraw"}
    )
    return a.dispatch(
        t.target,
        own=a.origin in w.people[t.actor].assertions,
        revising=revising,
        admit=bool(t.assertion and t.assertion.intent == "admit"),
    )


def send(w: World, t: Task, a: Evidence, message: Dispatch, event: int) -> Dispatch:
    """Record sending once. The original source can change their mind while a letter travels."""
    if message.amendment:
        if not a.withdrawn:
            withdraw(w.people[t.actor], a, event, [])
            a.admitted = message.amendment == "admitted"
        a.updated[t.target] = event
    else:
        a.passed[t.target] = event
    return a.dispatch(
        t.target, own=a.origin in w.people[t.actor].assertions, revising=bool(message.amendment)
    )


def receive(
    w: World, n: str, listener: str, message: Dispatch, event: int, *, sent: int = 0, posted: int = 0
) -> None:
    q = w.people[listener]
    trust = q.bonds[n].trust if n in q.bonds else 0
    confidence = 100 if message.amendment else max(0, min(message.confidence - 10, 50 + trust // 2))
    via: Channel = "letter" if sent else "report"
    step = Relay(
        event=event,
        at=w.at,
        speaker=n,
        listener=listener,
        via=via,
        confidence=confidence,
        sent=sent,
        posted=posted,
    )
    path = [*message.route, step]
    origin = message.origin
    text = message.describe(n)
    if message.amendment:
        prior = q.reports.get(origin)
        if not prior:
            q.withdrawals.setdefault(origin, message.model_copy(update={"route": path}))
        elif not prior.withdrawn:
            withdraw(q, prior, event, path)
            if message.amendment in {"retracted", "admitted"} and not message.route:
                react(w, listener, n, "lie" if message.amendment == "admitted" else "retraction", event)
    elif origin not in q.withdrawals and not any(hop.speaker == listener for hop in message.route):
        # Intercepting one's own story does not supply independent evidence.
        received = Evidence(
            origin=origin,
            basis=message.basis,
            occasion=message.occasion,
            tentative=message.tentative,
            event=event,
            at=w.at,
            author=n,
            via=via,
            statement=text,
            supports=message.supports,
            confidence=confidence,
            route=path,
            transferable=True,
        )
        learn(q, message.subject, message.kind, received)
    if not sent:
        remember(
            q, w.at, event, "correction" if message.amendment else "report", text, n, via=via, source=n
        )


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
        message = prepare(w, t, a)
    else:
        a = reference(w, t)
        message = prepare(w, t, a)
        event = w.emit(
            n,
            "correction" if message.amendment else "testimony",
            message.describe(n),
            counterparty=listener,
            audience=[n, listener],
            causes=[a.event, a.withdrawn, a.passed.get(listener, 0)],
            channel="report",
        )
    receive(w, n, listener, send(w, t, a, message, event), event)
