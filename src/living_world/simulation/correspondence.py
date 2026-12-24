"""Local hand delivery and delayed notices. A message can convey claims, never consent."""

from __future__ import annotations

import re

from ..domain import Invalid, development
from ..domain.accounts import transfer
from ..domain.knowledge import Evidence, History, learn, remember
from ..domain.presence import asleep, at_service, can_work, together, walking
from ..domain.state import DAY, H, Task, World, timestamp
from ..domain.ties import Notice
from ..mechanics import attempt
from . import biography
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


def address(w: World, n: str, k: str) -> str:
    p = w.people[n]
    if not k or k == n or k not in w.people:
        raise Invalid("Choose one recipient.")
    if together(w, n, k):
        return p.town
    if k in p.addresses:
        return p.addresses[k]
    for town, keeper in w.society.inn_register.items():
        if k == keeper:
            return town
    if k in p.bonds or k in p.contacts or k in p.parents or k in p.known_children:
        return p.town
    raise Invalid("You need an address or a prior contact to send a letter.")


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
    if not at_service(w, n, "post") or not can_work(w, n):
        raise Invalid("The sorting desk is out of reach.")
    if starting:
        t.effort = 1
    if t.verb == "intercept":
        if starting:
            t.locks = ["sorting desk:" + p.town]
        return
    if starting:
        t.proof = address(w, n, k)
        t.holds = {n: {"coins": 1}}
    destination = t.proof
    if not destination or p.coins < 1 or not t.item.strip() or len(t.item) > 500:
        raise Invalid("A written message takes a free hour and one coin.")
    if destination != p.town and w.blocked.get("road", 0) > w.day:
        raise Invalid("Post across the pass is suspended.")
    if t.agreement and p.awaiting.get(k) != t.agreement:
        raise Invalid("This message has already had a reply.")


def post(w: World, t: Task) -> None:
    n, k = t.actor, t.target
    p = w.people[n]
    destination = t.proof
    transfer(w, n, p.town + " market", "coins", 1)
    p.labor -= 1
    due = w.at + (6 * H if destination == p.town else DAY)
    text = f"To {k} in {destination} · “{t.item}”"
    event = w.emit(
        n,
        "letter sent",
        text,
        until=due,
        causes=[t.agreement],
        changes={"coins": -1, "hours": -1},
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
        and m.town == p.town
        and m.posted <= w.at < min(m.posted + 3 * H, m.due)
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
            causes=[m.source],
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
        causes=[m.source, witness],
        check=None if identified else check,
        changes={} if identified else {"hours": -1},
    )
    _file(w, n, m.subject, event, "letter intercepted", w.events[-1].text)


def _return(w: World, m: Notice) -> None:
    w.society.notices.remove(m)
    if w.people[m.subject].alive:
        w.society.notices.append(
            Notice(
                town=m.address,
                subject=m.recipient,
                recipient=m.subject,
                kind="returned",
                text=f"The post could not reach {m.recipient}.",
                source=m.source,
                posted=w.at,
                due=w.at + DAY,
            )
        )


def deliver(w: World) -> None:
    for m in list(w.society.notices):
        if w.at < m.due:
            continue
        k = m.recipient
        p = w.people[k]
        if not p.alive or (m.expires and m.expires <= w.at):
            if m.kind == "letter":
                _return(w, m)
            else:
                w.society.notices.remove(m)
            continue
        if asleep(w, k) or walking(w, k):
            free = w.tasks[k].due
            m.due = min(free, m.expires) if m.expires else free
            continue
        if (
            p.away
            or k in w.travel
            or (m.address and m.address != p.town)
            or (p.town != m.town and w.blocked.get("road", 0) > w.day)
        ):
            m.due = min(w.at + DAY, m.expires) if m.expires else w.at + DAY
            continue
        w.society.notices.remove(m)
        if m.kind == "letter":
            text = f"From {m.subject}, written at {timestamp(m.posted)} in {m.town} · “{m.text}”"
            event = w.emit(
                k,
                "letter received",
                text,
                channel="letter",
                causes=[m.source],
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
                k, "letter returned", m.text, channel="letter", causes=[m.source], urgent=True
            )
            _file(w, k, m.subject, event, "letter returned", m.text)
        elif m.kind == "consignment":
            event = w.emit(
                k, "freight notice", m.text, channel="letter", causes=[m.source], urgent=True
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
                causes=[m.source],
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
            if m.kind == "inheritance" and w.society.estates.get(m.subject) == k:
                p.formation = p.estate_source = m.source
            if m.kind == "birth":
                biography.birth_notice(w, k, m.subject)
            if m.kind == "death":
                if k != w.player:
                    development.interpret(
                        p, event, w.at, "bereavement", -1, "bereaved", m.text, lasting=True
                    )
                p.grief = max(60, p.grief)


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
