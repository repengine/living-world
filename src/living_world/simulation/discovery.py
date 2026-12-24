"""Take in currently public offers without looking through other people's eyes."""

from ..domain.deliberation import Discovery, Prospect
from ..domain.presence import at_service
from ..domain.state import World
from . import staffing


def _read(w: World, n: str, offer: Prospect) -> Discovery:
    source = w.emit(n, "notice read", offer.terms, causes=[offer.authority], until=offer.until)
    return Discovery(offer=offer, source=source, at=w.at)


def inspect(w: World, n: str) -> list[Discovery]:
    """A return to the posting place, or its advertised expiry, can discredit an old lead."""
    p = w.people[n]
    known = p.development.discoveries
    visible = {post.key(): post for post in staffing.notices(w, n)}
    changed = 0
    for key, previous in known.items():
        offer = previous.offer
        if (
            previous.withdrawn
            or key in visible
            or offer.town != p.town
            or not at_service(w, n, offer.service)
        ):
            continue
        changed = previous.withdrawn = w.emit(
            n,
            "notice removed",
            f"I no longer see the notice about {offer.subject}.",
            causes=[previous.source],
        )
    for key, actual in visible.items():
        prior = known.get(key)
        if not prior or prior.offer != actual or not prior.current(w.at):
            learned = known[key] = _read(w, n, actual)
            changed = learned.source
    if changed and p.focus:
        p.focus.next_review = w.day
    return [known[key] for key in visible]
