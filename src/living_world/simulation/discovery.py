"""Take in currently public offers without looking through other people's eyes."""

from ..domain.deliberation import Alternative, Discovery, Prospect
from ..domain.presence import at_service
from ..domain.state import Person, World
from . import staffing

ATTENTION = 200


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
        known[key].interested = relevance(p, actual)[0] >= ATTENTION
    if changed and p.focus:
        p.focus.next_review = w.day
    return [known[key] for key in visible]


def relevance(p: Person, offer: Prospect) -> tuple[int, bool]:
    """Familiar skills, an existing purpose and unusually valuable terms can all draw attention."""
    t = p.traits
    pursued = {aim.subject for aim in p.development.aims.values()}
    values = set((p.goal + " " + p.development.values).lower().split())
    wanted = offer.skill in pursued or bool({offer.subject, offer.skill} & values)
    familiarity = p.skills.get(offer.skill, 0)
    exposure = p.development.faculties.perception + t.get("curiosity", 50)
    cost = 4 * len(p.development.aims) + p.grief // 2 + 6 * (p.hunger + p.thirst)
    relative = 12 * offer.reward - 2 * min(30, p.coins)
    pressure = min(40, p.arrears)
    # Familiarity can help a person connect a notice to their experience.
    # It does not guarantee attention when the person is preoccupied.
    novelty = exposure + relative + pressure - cost + min(60, 30 * familiarity) + 100 * int(wanted)
    return novelty, wanted or bool(familiarity)


def assess(w: World, n: str, offer: Prospect) -> Alternative:
    p = w.people[n]
    t = p.traits
    known = p.development.discoveries.get(offer.key())
    basis = [known.source] if known and known.offer == offer and known.current(w.at) else []
    if n in w.civic.applications:
        return Alternative(reason="I am waiting for an answer.", excluded="pending", basis=basis)
    if problem := staffing.qualifications(w, n, offer):
        return Alternative(reason=problem, excluded="unavailable", basis=basis)
    attention, relevant = relevance(p, offer)
    if attention < ATTENTION:
        return Alternative(
            reason="The notice did not catch my interest.", excluded="overlooked", basis=basis
        )
    level = p.skills.get(offer.skill, 0)
    best = max(p.skills.values(), default=0)
    security = min(25, p.arrears + max(0, 10 - p.coins))
    standing = p.bonds.get(offer.issuer)
    confidence = standing.trust - standing.resentment if standing else 0
    if standing and standing.last:
        basis.append(standing.last)
    skill = p.practice.get(offer.skill)
    if skill:
        basis.append(skill.latest)
    if learned := p.learned_from.get(offer.skill):
        basis.append(learned)
    score = (
        offer.reward * 4
        + t.get("risk", 50) // 2
        + security
        + confidence
        + 20 * int(relevant)
        - t.get("loyalty", 50) // 3
        - 5 * max(0, best - level)
    )
    reason = f"{offer.terms} My experience in {offer.skill} is at level {level}."
    return Alternative(reason=reason, basis=sorted(set(basis)), score=score)


def applications(w: World, n: str) -> dict[str, Alternative]:
    return {"apply for " + post.subject: assess(w, n, post) for post in staffing.notices(w, n)}
