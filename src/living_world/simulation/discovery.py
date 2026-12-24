"""Take in currently public offers without looking through other people's eyes."""

from ..domain.deliberation import Alternative, Discovery, Prospect, remind
from ..domain.presence import at_service, witness
from ..domain.state import DAY, Event, Invalid, Person, Stop, Task, World
from . import itineraries, staffing, timing
from .attendance import free_until
from .proposals import Opportunity

ATTENTION = 200


def _read(w: World, n: str, offer: Prospect) -> Discovery:
    source = w.emit(n, "notice read", offer.terms, causes=[offer.authority], until=offer.until)
    return Discovery(offer=offer, source=source, at=w.at)


def inspect(w: World, n: str, *, alert: bool = False) -> list[Discovery]:
    return _compare(w, n, staffing.notices(w, n), alert=alert)


def _compare(w: World, n: str, notices: list[Prospect], *, alert: bool) -> list[Discovery]:
    """A return to the posting place, or its advertised expiry, can discredit an old lead."""
    p = w.people[n]
    known = p.development.discoveries
    visible = {post.key(): post for post in notices}
    significant: list[int] = []
    for key, previous in known.items():
        offer = previous.offer
        if (
            previous.withdrawn
            or key in visible
            or offer.town != p.town
            or not (at_service(w, n, offer.service) or witness(w, n, offer.town, offer.site))
        ):
            continue
        previous.withdrawn = w.emit(
            n,
            "notice removed",
            f"I no longer see the notice about {offer.subject}.",
            causes=[previous.source],
        )
        if previous.interested and not staffing.incumbent(w, n, offer):
            significant.append(previous.withdrawn)
    for key, actual in visible.items():
        prior = known.get(key)
        was_interested = bool(prior and prior.current(w.at) and prior.interested)
        fresh = not prior or prior.offer != actual or not prior.current(w.at)
        if fresh:
            known[key] = _read(w, n, actual)
        record = known[key]
        record.interested = relevance(p, actual)[0] >= ATTENTION
        if (
            fresh and (record.interested or was_interested) or record.interested and not was_interested
        ) and not staffing.incumbent(w, n, actual):
            significant.append(record.source)
    if significant and n not in w.civic.applications:
        if alert:
            remind(w, n, *significant)
        if p.focus:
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


def basis(w: World, n: str, subject: str) -> str:
    """Only a change known to the applicant can reopen a declined offer."""
    p = w.people[n]
    for lead in p.development.discoveries.values():
        offer = lead.offer
        if offer.town == p.town and offer.subject == subject and lead.current(w.at):
            return repr((lead.source, p.arrears // 5, p.skills.get(offer.skill), p.coins < 8))
    return ""


def visits(w: World, n: str) -> dict[str, Opportunity]:
    """A remembered offer can justify a visit. Only the terms found on arrival justify filing."""
    p = w.people[n]
    result: dict[str, Opportunity] = {}
    for lead in p.development.discoveries.values():
        post = lead.offer
        if post.town != p.town or not lead.current(w.at) or at_service(w, n, post.service):
            continue
        label = f"check the {post.service} about {post.subject}"
        app = Task(actor=n, verb=post.method, item=post.subject)
        option = assess(w, n, post)
        visit = Stop(
            destination=post.service, review="personal", seconds=60 * timing.MINUTES[post.method]
        )
        deadline = free_until(w, n, post.until - 1)
        grounds = basis(w, n, post.subject)
        if option.score is not None:
            try:
                quote = itineraries.estimate(w, n, [visit], due=deadline, preview=True)
                option.reason += (
                    f" Last seen at {post.site}. The walk would take {quote.walking // 60} minutes."
                )
                option.score -= quote.cost
                option.basis = sorted(set(option.basis).union(quote.sources))
                grounds = repr((grounds, quote.path, quote.cost))
                if p.considered.get(label) == grounds:
                    option.score = None
                    option.excluded = "already reviewed"
            except Invalid as exc:
                option.reason += " " + str(exc)
                option.excluded = "unreachable"
                option.score = None
        result[label] = Opportunity(app, option, grounds, visit, deadline)
    return result


def applications(w: World, n: str) -> dict[str, Alternative]:
    result = {}
    for post in staffing.notices(w, n):
        rating = assess(w, n, post)
        if rating.score is not None:
            by = free_until(w, n, post.until - 1)
            if w.at + timing.MINUTES[post.method] * 60 > by:
                rating.excluded = "insufficient time"
                rating.score = None
        result["apply for " + post.subject] = rating
    return result


type Board = dict[str, Prospect]


def advertised(w: World) -> Board:
    """Compare the public terms themselves. Changes of funding can matter as much as resignations."""
    return {offer.key(): offer for town in w.towns for offer in staffing.vacancies(w, town)}


def _visitors(events: list[Event]) -> set[str]:
    return {e.actor for e in events if e.kind in {"arrived", "returned", "turned back", "rest"}}


def publish(w: World, before: Board, events: list[Event]) -> Board:
    """Publish changes where they can be seen, including at the end of a walk or sleep."""
    now = advertised(w)
    affected = {
        (o.town, o.site)
        for offers in (before, now)
        for k, o in offers.items()
        if before.get(k) != now.get(k)
    }
    visitors = _visitors(events)
    if not affected and not visitors and w.at % DAY:
        return now
    for n, p in w.people.items():
        if n == w.player or not p.alive or p.away or p.age < 18:
            continue
        if w.at % DAY == 0:
            for known in p.development.discoveries.values():
                if known.interested and not known.withdrawn and known.offer.until == w.at and w.at:
                    remind(w, n, known.source)
        if (n not in visitors and (p.town, p.site) not in affected) or not witness(w, n):
            continue
        visible = staffing.notices(w, n, now.values())
        _compare(w, n, visible, alert=True)
    return now
