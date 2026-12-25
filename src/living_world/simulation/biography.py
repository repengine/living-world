"""Record shared life events for the people who experienced them."""

from ..domain import DAY, Invalid, development
from ..domain.deliberation import remind
from ..domain.state import Person, World
from ..domain.ties import Notice, bond, remember
from . import postage


def milestone(
    w: World,
    n: str,
    kind: str,
    text: str,
    other: str = "",
    *,
    audience: list[str] | None = None,
    causes: list[int] | None = None,
    urgent: bool = False,
) -> int:
    listeners = audience if audience is not None else [n, other] if other else [n]
    event = w.emit(
        n,
        kind,
        text,
        audience=list(dict.fromkeys(listeners)),
        counterparty=other,
        causes=[i for i in causes or [] if i],
        urgent=urgent,
    )
    for k in w.events[-1].audience:
        partner = other if k == n else n
        remember(
            w,
            k,
            event,
            kind,
            text,
            partner,
            milestone=True,
        )
    return event


def welcome(p: Person, child: str) -> None:
    b = bond(p, child)
    b.affection = max(35, b.affection)
    b.trust = max(25, b.trust)
    b.familiarity = max(10, b.familiarity)


def birth_notice(w: World, n: str, child: str) -> None:
    p = w.people[n]
    if child in p.unannounced:
        p.unannounced.remove(child)
        welcome(p, child)


def learn_news(w: World, recipient: str, subject: str, kind: str, text: str, source: int) -> None:
    """An occurrence and a later report have the same significance but different sources."""
    p = w.people[recipient]
    if kind == "birth":
        birth_notice(w, recipient, subject)
    elif kind == "inheritance":
        p.inheritances[subject] = source
        if w.society.estates.get(subject) == recipient:
            p.formation = p.estate_source = source
    elif kind == "death" and recipient != w.player:
        development.interpret(w, recipient, source, "bereavement", -1, "bereaved", text, lasting=True)
        p.grief = max(60, p.grief)
        remind(w, recipient, source, aims=True)
        remind(w, recipient, source)


def announce(w: World, subject: str, recipients: list[str], source: int, text: str) -> None:
    """Follow the published audience, including at a birth or after the subject's death."""
    if not (event := w.current_event(source)):
        raise Invalid("Family news must follow its recorded occurrence.")
    for k in dict.fromkeys(recipients):
        person = w.people[k]
        if not person.alive:
            continue
        if k in event.audience:
            learn_news(w, k, subject, event.kind, text, event.number)
            continue
        w.society.notices.append(
            Notice(
                recipient=k,
                subject=subject,
                source=event.number,
                due=postage.round_day(w, event.town, person.town) * DAY,
                town=event.town,
                posted=w.at,
                kind=event.kind,
                text=text,
            )
        )
