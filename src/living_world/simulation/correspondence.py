"""Local hand delivery and delayed notices. A message can convey claims, never consent."""

from __future__ import annotations

import re

from ..domain import Invalid, development
from ..domain.claims import Evidence, learn
from ..domain.experience import Letter
from ..domain.knowledge import remember
from ..domain.perception import Signal
from ..domain.presence import asleep, walking
from ..domain.state import DAY, H, Task, World, timestamp
from ..domain.ties import Notice
from ..mechanics import attempt
from . import biography, concealment, freight, loans, postage, testimony


def parse_letter(w: World, text: str, listener: str) -> Task | None:
    if match := re.fullmatch(r"intercept (?:the )?letter (?:for|to) (.+?)[.]?", text.strip(), re.I):
        target = match[1].strip()
        verb = "intercept"
        body = ""
    elif match := re.fullmatch(
        r"(?:reply|write(?: (?:a )?letter)?|(?:send (?:a )?)?letter)(?: to)?\s+([^,:]+?)\s*[,:]\s*(.+)",
        text.strip(),
        re.I | re.S,
    ):
        target = match[1].strip()
        body = match[2].strip()
        verb = "write"
    else:
        return None
    who = next((n for n in w.people if n.casefold() == target.casefold()), "")
    if not who or who == w.player or listener and listener != who:
        raise Invalid("Name one intended recipient.")
    if len(body) > 500 or verb == "write" and not body:
        raise Invalid("Use one message of at most 500 characters.")
    question = 0
    if text.split(maxsplit=1)[0].casefold() == "reply":
        question = w.people[w.player].awaiting.get(who, 0)
        if not question:
            raise Invalid("There is no unanswered letter from that person.")
    return Task(actor=w.player, verb=verb, item=body, target=who, agreement=question)


def _file(
    w: World, n: str, other: str, event: int, kind: str, text: str, *, received: Notice | None = None
) -> None:
    p = w.people[n]
    entry = remember(
        w,
        n,
        event,
        kind,
        text,
        other,
        source=other if kind == "letter received" else n,
        weight=3,
    )
    letter = Letter(
        **entry.model_dump(),
        posting=received.source if received else 0,
        answers=received.answers if received else 0,
    )
    letter.check(w, n)
    p.mailbox = [*p.mailbox, letter][-24:]


def desk(w: World, t: Task, *, starting: bool = False) -> None:
    """Posting commits the address on the envelope, never the recipient's hidden location."""
    n, k = t.actor, t.target
    p = w.people[n]
    if starting:
        t.effort = 1
    if t.verb == "intercept":
        postage.check_desk(w, n)
        if starting:
            t.locks = ["sorting desk:" + p.town]
        return
    if starting:
        t.proof = postage.address(w, n, k)
    demand = postage.terms(w, n, t.proof)
    if starting:
        t.holds = demand
    if t.holds != demand or not t.item.strip() or len(t.item) > 500:
        raise Invalid("A written message takes a free hour and one coin.")
    if t.citation:
        account = testimony.reference(w, t)
        if testimony.prepare(w, t, account).describe(n) != t.item:
            raise Invalid("The statement no longer matches the account.")
    elif t.assertion:
        raise Invalid("No source for a written report.")
    if t.agreement and (
        not p.received(k, t.agreement) or starting and p.awaiting.get(k) != t.agreement
    ):
        raise Invalid("This message has already had a reply.")


def post(w: World, t: Task) -> None:
    n, k = t.actor, t.target
    p = w.people[n]
    account = testimony.reference(w, t) if t.citation else None
    question = p.received(k, t.agreement) if t.agreement else None
    destination = t.proof
    postage.pay(w, n)
    p.labor -= 1
    due = w.at + postage.transit(p.town, destination)
    text = f"To {k} in {destination} · “{t.item}”"
    event = w.emit(
        n,
        "letter sent",
        text,
        until=due,
        causes=[t.agreement, t.citation, account.passed.get(k, 0) if account else 0],
        changes={"coins": -postage.fee(), "hours": -1},
        channel="letter",
        counterparty=k,
    )
    _file(w, n, k, event, "letter sent", text)
    if t.agreement and p.awaiting.get(k) == t.agreement:
        del p.awaiting[k]
    packet = testimony.send(w, t, account, testimony.prepare(w, t, account), event) if account else None
    if not t.agreement and not packet:
        development.attempted(w, n, event)
    w.society.notices.append(
        Notice(
            recipient=k,
            subject=n,
            source=event,
            posted=w.at,
            town=p.town,
            address=destination,
            due=due,
            expires=due + 7 * DAY,
            kind="letter",
            text=t.item,
            reply_to=t.agreement,
            answers=question.posting if question else 0,
            account=packet,
        )
    )


def intercept(w: World, t: Task) -> None:
    n = t.actor
    p = w.people[n]
    items = [
        m
        for m in w.society.notices
        if m.kind == "letter"
        and m.recipient == t.target
        and n not in {m.subject, m.recipient}
        and m.departure == p.town
        and m.sent <= w.at < min(m.sent + 3 * H, m.due)
        and n not in m.attempted
    ]
    p.labor -= 1
    if not items:
        w.emit(n, "post search", "No accessible letter turned up.", changes={"hours": -1})
        return
    m = items[0]
    m.attempted.append(n)
    check = attempt(
        w,
        "intercept post",
        p.skills.get("stealth", 0),
        2,
        (
            "The sealed letter is taken.",
            "A clerk sees the letter taken.",
            "The clerk stops the attempt.",
        ),
        stream="post",
        observers=concealment.observers(w, n),
    )
    identified = check.result != "success"
    witness = 0
    if identified:
        witness = w.emit(
            n,
            "tampering",
            f"A clerk caught {n} trying to take mail.",
            public=True,
            causes=m.evidence(),
            check=check,
            changes={"hours": -1},
        )
    if check.result == "setback":
        return
    w.society.notices.remove(m)
    event = w.emit(
        n,
        "letter intercepted",
        f"{n} read a letter from {m.subject} to {m.recipient}. “{m.text}”",
        causes=[*m.evidence(), witness],
        channel="letter",
        check=None if identified else check,
        signal=None
        if identified
        else Signal(
            f"{n} slipped a letter out of the post.",
            unidentified="Someone slipped a letter out of the post.",
            issue="tampering",
        ),
        changes={} if identified else {"hours": -1},
    )
    _read(w, n, m, event, "letter intercepted", w.events[-1].text)


def _read(w: World, n: str, m: Notice, event: int, kind: str, text: str) -> None:
    _file(w, n, m.subject, event, kind, text, received=m if kind == "letter received" else None)
    if m.account:
        testimony.receive(w, m.subject, n, m.account, event, sent=m.source, posted=m.posted)


def _return(w: World, m: Notice) -> None:
    if not w.people[m.subject].alive:
        return
    location = m.destination if m.at_desk is not None else m.departure
    due = w.at + postage.transit(location, m.town)
    event = w.emit(
        "",
        "post unclaimed",
        "A sealed letter could not be delivered.",
        town=location,
        site=w.services[location]["post"],
        channel="letter",
        audience=[],
        causes=m.evidence(),
        until=due,
    )
    w.society.notices.append(
        Notice(
            town=location,
            address=m.town,
            subject=m.recipient,
            recipient=m.subject,
            kind="returned",
            text=f"The post could not reach {m.recipient}.",
            source=event,
            posted=w.at,
            due=due,
            expires=due + 7 * DAY,
        )
    )


def _arrives(w: World, m: Notice) -> bool:
    """The desk can redirect a sealed bag without consulting the addressee's whereabouts."""
    k = m.recipient
    origin, sent = m.departure, m.sent
    next_round = w.at + DAY
    if m.address:
        if m.at_desk is None:
            m.at_desk = postage.connection(w, origin, m.destination, sent)
        if m.at_desk is None:
            m.due = min(next_round, m.expires)
            return False
        if postage.redirect(w, m):
            return False
        origin, sent = m.destination, m.at_desk
    if (not m.destination or w.people[k].town == m.destination) and (asleep(w, k) or walking(w, k)):
        next_round = w.tasks[k].due
    elif postage.reachable(w, k, origin, m.destination, sent, collection=m.collection):
        return True
    m.due = min(next_round, m.expires) if m.expires else next_round
    return False


def deliver(w: World) -> None:
    # File forms before sorting letters on the same round.
    for m in sorted(w.society.notices, key=lambda notice: notice.kind != "registration"):
        if w.at < m.due:
            continue
        k = m.recipient
        p = w.people[k]
        if not p.alive or (m.expires and m.expires <= w.at):
            w.society.notices.remove(m)
            if m.kind == "letter":
                _return(w, m)
            continue
        if m.kind == "registration":
            if postage.file(w, m):
                w.society.notices.remove(m)
            else:
                m.due = w.at + DAY
            continue
        if not _arrives(w, m):
            continue
        w.society.notices.remove(m)
        if m.kind == "letter":
            marks = "".join(f" · Forwarded from {r.town} at {timestamp(r.sent)}" for r in m.relays)
            text = f"From {m.subject}, written at {timestamp(m.posted)} in {m.town}{marks} · “{m.text}”"
            event = w.emit(
                k,
                "letter received",
                text,
                channel="letter",
                causes=[*m.evidence(), m.answers],
                urgent=True,
                counterparty=m.subject,
            )
            _read(w, k, m, event, "letter received", text)
            p.addresses[m.subject] = m.town
            p.contacts[m.subject] = w.day
            learn(
                p,
                m.subject,
                "sent me a letter",
                Evidence(
                    event=event,
                    origin=m.source,
                    at=w.at,
                    via="letter",
                    author=m.subject,
                    statement=f"I received a letter signed by {m.subject}.",
                    confidence=50,
                ),
            )
            if m.answers:
                development.progress(w, k, "companionship", m.subject, event, 1, "A reply reached me.")
            if not m.reply_to and not m.account:
                p.awaiting[m.subject] = event
            if p.focus:
                p.focus.next_review = w.day
        elif m.kind == "returned":
            event = w.emit(
                k, "letter returned", m.text, channel="letter", causes=m.evidence(), urgent=True
            )
            _file(w, k, m.subject, event, "letter returned", m.text)
        elif m.statement:
            loans.receive(w, m.statement)
        elif m.kind == "consignment":
            event = w.emit(
                k, "freight notice", m.text, channel="letter", causes=m.evidence(), urgent=True
            )
            p.freight_reports.pop(m.shipment, None)
            if m.loss:
                learned = m.loss.model_copy(update={"observed": w.at, "evidence": event})
                freight.report_loss(w, k, m.shipment, learned)
            if m.pickup:
                p.pickups[m.shipment] = m.pickup.model_copy(update={"evidence": event})
        else:
            event = w.emit(
                k,
                "family notice",
                f"News reached {k}. {m.text}",
                channel="letter",
                causes=m.evidence(),
                urgent=True,
            )
            remember(
                w,
                k,
                event,
                m.kind,
                m.text,
                m.subject,
                milestone=True,
                source=m.subject,
            )
            biography.learn_news(w, k, m.subject, m.kind, m.text, event)
