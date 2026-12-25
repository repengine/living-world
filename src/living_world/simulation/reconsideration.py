"""Revisit options made relevant by personal evidence after simultaneous work settles."""

from ..domain.deliberation import remind
from ..domain.perception import demand
from ..domain.presence import free_listener
from ..domain.state import Event, World
from . import ambitions, methods, plans, reflection
from .decisions import Ask
from .proposals import Submit
from .workshop import trial_material


def _example(w: World, person: str, example: Event, products: tuple[str, ...] = ()) -> None:
    p = w.people[person]
    d = p.development
    if person == w.player or not p.alive or p.age < 18:
        return
    skill = example.skill
    seen = p.examples.get(example.actor, {}).get(skill)
    if not seen or seen.event != example.number:
        return
    if (
        seen.occurrence == "sighting"
        and ambitions.wants_independence(p)
        and (reasons := demand(w, person, products))
        and methods.familiar(w, person).get(skill) == seen.event
    ):
        remind(w, person, *reasons, example.number, aims=True)
    target = d.active("mastery")
    if (target and target.subject == skill) or d.openings_to_learn(skill, p.skills.get(skill, 0), w.at):
        remind(w, person, example.number)


def _material(w: World, e: Event) -> None:
    if e.movement:
        recipient = e.movement.recipient
    elif e.kind == "purchase":
        recipient = e.actor
    elif e.kind == "work":
        recipient = e.beneficiary
    else:
        return
    if recipient == w.player or recipient not in w.people or recipient not in e.audience:
        return
    p = w.people[recipient]
    gains = {e.movement.item: e.movement.amount} if e.movement else e.changes
    if p.age >= 18 and ambitions.wants_independence(p) and methods.enabled(w, recipient, gains):
        remind(w, recipient, e.number, aims=True)
    # An unchosen but considered alternative can deserve a fresh comparison.
    # A settled goal may just need time set aside for the next attempt.
    if (review := p.development.review) and any(
        a.supplied(p.inventory, gains) for a in review.alternatives
    ):
        remind(w, recipient, e.number, aims=True)
        remind(w, recipient, e.number)
    elif purpose := p.development.active("mastery"):
        needed = trial_material(w, recipient, purpose.subject)
        if (gain := gains.get(needed, 0)) > 0 and p.inventory.get(needed, 0) == gain:
            remind(w, recipient, e.number)


def _changed(w: World, event: Event) -> None:
    _material(w, event)
    if event.kind == "work":
        for part in event.observations:
            for n in part.viewers:
                _example(w, n, event, part.products)
    elif event.kind == "reply" and event.skill and event.counterparty:
        _example(w, event.counterparty, event)
    elif event.kind == "learned" and event.actor != w.player:
        p = w.people[event.actor]
        if any(
            lead.current(w.at)
            and lead.offer.skill == event.skill
            and lead.offer.minimum == p.skills.get(event.skill, 0)
            for lead in p.development.discoveries.values()
        ):
            remind(w, event.actor, event.number)


def after(w: World, first: int, ask: Ask, *, submit: Submit) -> None:
    """A busy person keeps the reason. Review once free, never by polling future opportunities."""
    for e in w.events[first:]:
        _changed(w, e)
    _contacts(w, ask, submit=submit)
    ready(w, ask, submit=submit)


def _contacts(w: World, ask: Ask, *, submit: Submit) -> None:
    """Only what is visible now. The other person's schedule and reasons stay private."""
    for n, p in w.people.items():
        if p.concerns:
            reflection.follow_up(w, n, ask, submit=submit)
        focus = p.focus
        if not focus or not focus.awaiting or n == w.player or n in w.tasks:
            continue
        for label, k in list(focus.awaiting.items()):
            if k in p.losses:
                del focus.awaiting[label]
            elif free_listener(w, n, k):
                del focus.awaiting[label]
                source = w.emit(
                    n,
                    "opportunity",
                    f"I have a chance to speak to {k} here.",
                    causes=[focus.source],
                    audience=[n],
                )
                remind(w, n, source)


def due(w: World, n: str) -> None:
    """Reopen a delayed step once. Occupation delays the review, not its evidence."""
    if n == w.player:
        return
    causes = [source for a in w.people[n].development.aims.values() if (source := a.due(w.day))]
    if causes:
        remind(w, n, *causes, aims=True)
        remind(w, n, *causes)


def ready(w: World, ask: Ask, *, submit: Submit) -> None:
    """Include observations made between clock advances, such as a newly posted opening."""
    for n in sorted(w.reconsider, key=lambda k: w.people[k].claim_order):
        p = w.people[n]
        if n == w.player or not p.alive or p.away or p.age < 18:
            del w.reconsider[n]
            continue
        if (
            n in w.tasks
            or n in w.travel
            or n in w.suspended
            or n in w.journeys
            or n in w.civic.imprisoned
        ):
            continue
        pending = w.reconsider[n]
        if pending.aims:
            ambitions.assess(w, n, ask)
        if pending.activities:
            plans.review(w, n, ask, submit=submit)
