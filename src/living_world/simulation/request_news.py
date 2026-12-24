"""Separate the beneficiary, the requester and the people who heard a particular reply."""

from ..domain import Invalid
from ..domain.knowledge import remember
from ..domain.presence import present, witness
from ..domain.state import Appeal, World


def receive(w: World, a: Appeal, source: int, helper: str = "") -> None:
    """Keep who actually received each part. A carer has a separate point of view."""
    event = w.current_event(source)
    if not event or event.at != w.at:
        raise Invalid("A request needs the original exchange.")
    a.received[source] = list(event.audience)
    if event.kind == "further request":
        a.witnesses.extend(n for n in event.audience if n not in a.witnesses)

    for n in dict.fromkeys([a.author, a.person]):
        if n not in a.witnesses or n not in event.audience:
            continue
        p = w.people[n]
        if n == a.person:
            p.last_appeal = source
            if event.kind == "appeal" or (event.kind == "further request" and not a.heard(n, a.source)):
                p.appeal_item = a.item
                p.appeal_pressure = max(p.hunger, p.thirst)
                w.next_appeal[n] = w.day + 7
        if event.kind in {"appeal", "further request", "volunteer", "assistance"}:
            continue
        if p.focus:
            p.focus.next_review = w.day
        kind = event.kind if n == a.person else "care request " + event.kind
        contact = "" if kind == "unmet" and not a.heard(n, a.source) else helper
        remember(w, n, source, kind, event.text, contact)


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
