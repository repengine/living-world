"""Which existing matter a person can address, before taking time or moving.

An instruction to buy something can seek a new sale. An instruction to
accept an offer, withdraw a filing or pay a debt concerns one earlier
event. Remembering it grants neither access nor an advance reservation.
"""

from ..domain.agreements import open_business
from ..domain.presence import can_address
from ..domain.state import Invalid, Task, World
from . import bargains, households, notices, relationships, request_news, staffing, testimony


def identify(w: World, t: Task, *, delayed: bool = False) -> None:
    """Bind once, including rights held at founding (source zero).

    A new immediate attempt with no such subject still gets the owner's
    ordinary refusal. It cannot be stored as an open-ended authorization.
    """
    n, k, verb = t.actor, t.target, t.verb
    p = w.people[n]
    if verb in {"store", "retrieve"} and delayed:
        pool = households.destination(w, n, t.item)
        if not pool or t.proof and t.proof != pool:
            raise Invalid("There is no matching household agreement.")
        t.proof = pool
        return
    source: int | None
    if verb == "request":
        from .outreach import active

        current = active(w, t)
        source = current.source if current else 0
    elif verb == "lodge":
        if not t.room or t.room.offer.host != k:
            raise Invalid("Choose a room notice first.")
        source = t.room.offer.source
    elif verb == "check out":
        s = w.society.stays.get(n)
        source = s.source if s else None
    elif verb == "list rooms":
        h = w.economy.homes.get(t.item)
        if not h or h.owner != n:
            raise Invalid("Only the owner can post terms.")
        source = h.offer.source if h.offer else 0
    elif verb == "quote":
        source = bargains.subject(w, t).receipt
    elif verb in {"accept", "decline", "contribute", "fulfill"}:
        source = business(w, t, delayed=delayed)
    elif verb in {"answer", "refuse", "volunteer", "explain"} and delayed:
        known = p.requests.get(k)
        source = known.source if known and known.may_answer(w.at) else None
    elif verb in {"answer", "refuse", "volunteer", "delay", "explain"}:
        appeal = request_news.extension(w, t) if verb == "delay" else w.appeals.get(k)
        if verb != "delay" and not can_address(w, n, k):
            raise Invalid("The requested meeting is unavailable.")
        source = appeal.source if appeal and n in appeal.witnesses else None
    elif verb in {"approve shift", "decline shift", "withdraw shift"}:
        paper = w.civic.shifts.get(n if verb == "withdraw shift" else k)
        source = paper.event if paper and paper.known(n) else None
    elif verb in {"appoint", "reject", "withdrawal"}:
        filing = w.civic.applications.get(n if verb == "withdrawal" else k)
        source = filing.event if filing and filing.known(n) else None
    elif verb == "quit":
        source = staffing.name(w, p.town, t.item).members.get(n)
    elif verb == "host":
        stay = w.society.lodging.get(k)
        source = stay.source if stay and stay.host == n and not stay.due and not stay.consent else None
    elif verb in {"support", "oppose"}:
        source = next(
            (o.source for o in w.civic.hearings if o.person == k and notices.hearing_known(w, n, o)),
            None,
        )
    elif verb in {"arrest", "denounce"}:
        from .politics import fresh_evidence

        source = fresh_evidence(w, n, k)
        if not source:
            raise Invalid("You lack new evidence for this allegation.")
    elif verb == "free":
        source = w.civic.sentences.get(k)
        if source is None:
            raise Invalid("That person is not held.")
    elif verb == "repay":
        source = w.economy.loan_source.get(n, {}).get(k, 0) if p.known_debts.get(k) else None
    elif verb in {"forgive", "ask about harm"}:
        concern = p.concerns.get(k)
        bond = p.bonds.get(k)
        if verb == "forgive" and (not bond or not bond.resentment):
            raise Invalid("No outstanding resentment")
        if concern and not concern.settled:
            source = concern.event
        elif verb == "forgive" and bond:
            source = bond.remembered_harm
        else:
            raise Invalid("There is no unresolved matter to ask about.")
    elif verb in testimony.VERBS:
        if verb in {"accuse", "deny"}:
            testimony.assertion(w, t)
            return
        source = testimony.reference(w, t).reference
    else:
        return
    if (t.anchored or t.agreement) and source != t.agreement:
        raise Invalid("The original matter has changed or ended. Give a new instruction.")
    if source is None:
        if delayed:
            raise Invalid("Choose an existing matter you know about before arranging a response.")
        return
    t.anchored = True
    t.agreement = source


def business(w: World, t: Task, *, delayed: bool) -> int | None:
    """An order follows remembered terms. Recheck reality only at the meeting."""
    n, k, verb = t.actor, t.target, t.verb
    expected = {"contribute": "project", "fulfill": "pledge"}.get(verb)
    p = w.people[n]
    prior = next(
        (
            note
            for note in reversed(open_business(p, w.at))
            if note.meeting.other == k
            and (not note.agreed and not expected or note.agreed and note.terms.kind == expected)
        ),
        None,
    )
    if delayed:
        if (
            not prior
            or expected
            and not prior.expects_action(n)
            or verb == "accept"
            and prior.meeting.source == n
        ):
            return None
        return prior.meeting.event
    if verb == "contribute":
        if prior and (p.town, p.site) != (prior.meeting.place, prior.meeting.site):
            raise Invalid("Visit the agreed site to check the work.")
    elif not can_address(w, n, k):
        raise Invalid("The other person is unavailable here.")
    offer = relationships.find(w, n, k)
    if not offer:
        return None
    if not expected and not offer.accepted:
        return offer.event
    if expected and offer.accepted:
        return offer.accepted
    return None
