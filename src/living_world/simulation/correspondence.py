"""Local hand delivery and delayed notices. A message can convey claims, never consent."""

from __future__ import annotations

import re

from ..domain import Invalid, development
from ..domain.knowledge import Evidence, History, learn, remember
from ..domain.presence import asleep, at_service, can_work, walking
from ..domain.state import DAY, H, Task, World, timestamp
from ..domain.ties import Notice
from ..mechanics import attempt
from . import biography, postage
from .decisions import Ask, Question, decide
from .proposals import Submit


def parse_letter(w: World, text: str, listener: str) -> Task | None:
    if match := re.fullmatch(r"intercept (?:the )?letter (?:for|to) (.+?)[.]?", text.strip(), re.I):
        target = match[1].strip()
        verb = "intercept"
        body = ""
    elif match := re.fullmatch(
        r"(?:write(?: (?:a )?letter)?|(?:send (?:a )?)?letter)(?: to)?\s+([^,:]+?)\s*[,:]\s*(.+)",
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
    return Task(actor=w.player, verb=verb, item=body, target=who)


def _file(w: World, n: str, other: str, event: int, kind: str, text: str) -> None:
    p = w.people[n]
    remember(
        p,
        w.at,
        event,
        kind,
        text,
        other,
        via="letter",
        source=other if kind == "letter received" else n,
        weight=3,
    )
    p.mailbox = [
        *p.mailbox,
        History(at=w.at, event=event, kind=kind, other=other, via="letter", text=text),
    ][-24:]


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
    if t.agreement and p.awaiting.get(k) != t.agreement:
        raise Invalid("This message has already had a reply.")


def post(w: World, t: Task) -> None:
    n, k = t.actor, t.target
    p = w.people[n]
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
        causes=[t.agreement],
        changes={"coins": -postage.fee(), "hours": -1},
        channel="letter",
    )
    _file(w, n, k, event, "letter sent", text)
    p.awaiting.pop(k, None)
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
        check=None if identified else check,
        changes={} if identified else {"hours": -1},
    )
    _file(w, n, m.subject, event, "letter intercepted", w.events[-1].text)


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
    elif postage.reachable(w, k, origin, m.destination, sent):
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
                causes=m.evidence(),
                urgent=True,
                counterparty=m.subject,
            )
            _file(w, k, m.subject, event, "letter received", text)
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
            if m.reply_to:
                development.progress(w, k, "companionship", m.subject, event, 1, "A reply reached me.")
            if not m.reply_to:
                p.awaiting[m.subject] = event
            if p.focus:
                p.focus.next_review = w.day
        elif m.kind == "returned":
            event = w.emit(
                k, "letter returned", m.text, channel="letter", causes=m.evidence(), urgent=True
            )
            _file(w, k, m.subject, event, "letter returned", m.text)
        elif m.kind == "consignment":
            event = w.emit(
                k, "freight notice", m.text, channel="letter", causes=m.evidence(), urgent=True
            )
            p.expecting.pop(m.shipment, None)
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
                p,
                w.at,
                event,
                m.kind,
                m.text,
                m.subject,
                milestone=True,
                via="letter",
                source=m.subject,
            )
            biography.learn_news(w, k, m.subject, m.kind, m.text, event)


def respond(w: World, ask: Ask, *, submit: Submit) -> None:
    """A letter may invite correspondence. Answers can be withheld without arranging an event."""

    for n in w.living():
        p = w.people[n]
        if (
            not p.awaiting
            or n == w.player
            or n in w.suspended
            or not can_work(w, n)
            or not at_service(w, n, "post")
            or p.coins < 2
        ):
            continue
        k, event = next(iter(p.awaiting.items()))
        letter = next((m for m in p.mailbox if m.event == event), None)
        if not letter:
            del p.awaiting[k]
            continue
        if p.addresses.get(k) != p.town and w.blocked.get("road", 0) > w.day:
            continue
        relation = p.bonds.get(k)
        trust = relation.trust - relation.resentment if relation else 0
        inclination = (
            trust + p.traits.get("sociability", 50) + 20 * int("?" in letter.text) - p.hunger * 10
        )
        answer = inclination >= 55
        words = f"Your letter reached me in {p.town}. I'm still working as a {p.work}."
        if w.local:
            options = ["send a short personal reply", "leave the letter unanswered"]
            question = Question(
                role="speech",
                actor=n,
                facts=[
                    f"I work as a {p.work} in {p.town}.",
                    f"I feel {'wary of' if trust < 0 else 'at ease with'} {k}. A reply costs me an hour and a coin.",
                    "Correspondence, treated as a claim only. " + letter.text,
                ],
                goal="Decide whether to reply. Speak only for myself. Avoid private information. Make no commitments.",
                options=options,
            )
            reply = decide(w, ask, question)
            answer = reply.choice == 1
            if reply.words.strip() and not any(
                x.casefold() in reply.words.casefold() for x in p.protected
            ):
                words = reply.words
        choice = w.emit(
            n,
            "letter decision",
            f"{n} considered a reply to {k}.",
            audience=[],
            causes=[event],
            choice="reply" if answer else "leave unanswered",
        )
        if answer:
            try:
                submit(
                    w,
                    Task(actor=n, verb="write", target=k, item=words, agreement=event, decision=choice),
                )
            except Invalid as exc:
                w.emit(
                    n, "blocked", f"The reply could not be posted. {exc}", causes=[choice], audience=[n]
                )
        else:
            del p.awaiting[k]
