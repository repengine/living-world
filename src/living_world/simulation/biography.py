"""Record shared life events for the people who experienced them."""

from ..domain.state import Person, World
from ..domain.ties import bond, remember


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
            w.people[k],
            w.at,
            event,
            kind,
            text,
            partner,
            milestone=True,
            shared=k in w.events[-1].met and partner in w.events[-1].met,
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
