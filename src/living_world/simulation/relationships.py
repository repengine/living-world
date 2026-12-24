"""How an observer interprets contact, trust, harm and repair."""

from ..domain import Invalid, development
from ..domain.claims import HELP, Evidence, learn
from ..domain.knowledge import ACCUSATIONS, Concern, observed
from ..domain.state import Event, World
from ..domain.ties import Offer, bond, bounded, remember


def provided(e: Event, observer: str, other: str) -> bool:
    """The collector or the student may be the actor recorded on the receipt."""
    if m := e.movement:
        return m.sender == other and m.recipient == observer
    if e.beneficiary:
        return e.beneficiary == observer and (
            e.actor == other or e.actor == observer and e.counterparty == other
        )
    if e.counterparty:
        return e.actor == other and e.counterparty == observer
    return e.kind in HELP and e.actor == other and set(e.audience) == {observer, other}


def react(w: World, n: str, other: str, kind: str, event: int) -> None:
    """Only the named observer updates their own view. No shared opinion pool."""
    if not event or event > w.serial or other not in w.people or n == other or n not in w.people:
        raise Invalid("An interpretation needs two people and its evidence")
    if not observed(w, n, event):
        return
    p = w.people[n]
    if (previous := p.bonds.get(other)) and event <= previous.last:
        return
    evidence = w.current_event(event)
    if kind in HELP and (not evidence or not provided(evidence, n, other)):
        raise Invalid("The credited person did not provide this help.")
    b = bond(p, other)
    together = bool(evidence and n in evidence.met and other in evidence.met)
    if together and b.first_day < 0:
        b.first_day = w.day
    if kind == "conversation":
        # Observation already retained the attributed words. Repetition cannot
        # buy friendship or erase the evidence behind an earlier judgment.
        if not together:
            return
        if p.contacts.get(other, -1) < w.day:
            b.familiarity = min(100, b.familiarity + 1)
        p.contacts[other] = w.day
        return
    routine = (
        kind in {"care", "aid", "repayment", "teaching"} and b.kind == kind and w.day - b.last_day < 7
    )
    if together:
        b.familiarity = min(100, b.familiarity + 1)
        b.shared += 1
        p.contacts[other] = w.day
    b.last, b.last_day, b.kind = event, w.day, kind
    if routine:
        # The record still identifies the last contact. Daily feeding by the same
        # parent should not create a new obligation or rumour at each meal.
        return
    if n != w.player:
        development.interaction(w, n, other, event, kind)
    warmth = p.traits.get("empathy", 50) // 20
    loyalty = p.traits.get("loyalty", 50) // 20
    pride = p.traits.get("pride", 50) // 20
    weight = 0
    if kind in HELP:
        weight = 6 + loyalty
        b.gratitude = min(100, b.gratitude + 4 + warmth)
        if kind in {"aid", "care"}:
            b.obligation = min(100, b.obligation + 1)
            b.affection = bounded(b.affection + 3 + warmth)
        if kind == "teaching":
            b.respect = bounded(b.respect + 6)
        b.resentment = max(0, b.resentment - 2 - warmth)
    elif kind == "gift" and b.resentment == 0:
        b.affection = bounded(b.affection + max(1, warmth))
    elif kind == "separation":
        b.affection = bounded(b.affection - 30)
        b.resentment = min(100, b.resentment + 8)
    elif kind in ACCUSATIONS or kind == "refusal":
        weight = -(
            3 + pride if kind == "refusal" else 14 + pride + (loyalty if kind == "betrayal" else 0)
        )
        if kind in {"lie", "betrayal", "theft"}:
            weight -= p.customs.get("fairness", 50) // 25
        b.resentment = min(100, b.resentment - weight)
        b.affection = bounded(b.affection + weight // 2)
        if kind in ACCUSATIONS:
            b.remembered_harm = event
        if b.hostility_since < 0:
            b.hostility_since = w.day
    elif kind == "retraction":
        # Reconsider reliance on unsupported assurances without assuming malice.
        weight = -(1 + loyalty)
    elif kind == "impeded" and not (
        evidence and evidence.actor == n and evidence.kind in {"blocked", "impediment"}
    ):
        # The observer saw an attempt. A disappointed dependent may blame necessity
        # or still hold a grudge. They do not automatically infer a betrayal.
        weight = -max(0, pride - warmth)
        b.resentment = min(100, b.resentment - weight)
    elif kind in {"work", "visit", "gather"}:
        # Mere company cannot erase a betrayal or buy unlimited trust.
        goodwill = 1 + int(p.traits.get("sociability", 50) > 60)
        if b.affection < 45 and b.resentment < 25:
            b.affection += goodwill
        if kind == "work" and b.respect < 40:
            b.respect += 1
        if b.trust < 25 and b.resentment < 10:
            weight = 1
    b.trust = bounded(b.trust + weight)
    if not b.resentment:
        b.hostility_since = -1
    p.appraise(other, weight)
    text = f"I experienced {kind} from {other}."
    if w.events and w.events[-1].number == event and n in w.events[-1].audience:
        text = w.events[-1].text
    remember(w, n, event, kind, text, other, milestone=kind in {"theft", "betrayal", "harm"})
    earlier = p.concerns.get(other)
    if kind in ACCUSATIONS or (
        (kind in {"refusal", "separation"} or kind == "impeded" and weight < 0)
        and (not earlier or earlier.settled or not earlier.alleged_harm)
    ):
        p.concerns[other] = Concern(
            event=event,
            kind=kind,
            day=w.day,
            due=w.day + 7 + int(p.traits.get("pride", 50) < 50) * 7,
            text=text,
        )
    if (
        kind in HELP
        and (concern := p.concerns.get(other))
        and concern.last_review
        and not concern.settled
        and event > concern.last_review
    ):
        concern.reconsider = event
    if kind in HELP or kind in {"theft", "harm", "betrayal"}:
        fact = w.current_event(event)
        learn(
            p,
            other,
            kind,
            Evidence(
                event=event,
                origin=event,
                at=w.at,
                author=n,
                via="observation",
                statement=text,
                confidence=100,
                transferable=True,
                occasion=fact.occasion
                if fact and fact.occasion and fact.occasion.action == kind
                else None,
            ),
        )


def find(w: World, n: str, k: str) -> Offer | None:
    return next((a for a in w.society.offers if {n, k} == {a.actor, a.target}), None)
