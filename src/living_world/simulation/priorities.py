"""Compare the next attainable steps alongside the longer-term reasons to pursue a wish."""

from dataclasses import dataclass
from typing import Literal

from ..domain import DAY
from ..domain.deliberation import Alternative, Comparison
from ..domain.intentions import Ambition
from ..domain.presence import can_work
from ..domain.state import H, Person, World
from . import methods, prices, production, timing, workshop
from .attendance import free_until


@dataclass(frozen=True)
class Preparation:
    action: str = ""
    detail: str = ""
    expense: int = 0
    missing: str = ""


def preparation(w: World, p: Person, a: Ambition) -> Preparation:
    """Assess a possible start. Being keen to learn still makes sense without a sample."""
    n = p.name
    if a.next_step > w.day or not can_work(w, n) or n in w.journeys:
        return Preparation()
    until = free_until(w, n, (w.day + 1) * DAY)
    if a.interest == "mastery":
        material = workshop.trial_material(w, n, a.subject)
        if not material:
            return Preparation()
        if not p.inventory.get(material):
            price = prices.estimate(w, n, material)
            reason = f"I lack {material} for a {a.subject} experiment."
            if price:
                reason += f" The last price I saw was {price}."
            return Preparation(
                detail=reason,
                expense=price + timing.TRADE_HOURS if price else 0,
                missing=material,
            )
        b = workshop.trial_batch(w, n, a.subject)
        if b and w.at + b.hours * H <= until:
            return Preparation(
                "experiment", f"I have {material} and {b.hours} hours for a {a.subject} experiment."
            )
    elif a.interest == "independence":
        b = production.plan(w, n, a.subject, n, anticipate=True)
        if b and b.outputs and w.at + b.hours * H <= until and methods.here(w, b):
            return Preparation(
                "work", f"I could start {a.subject} here and work for myself for {b.hours} hours."
            )
    return Preparation()


def satisfaction(p: Person, receipts: list[int]) -> str:
    return f"I chose {production.intention(p)} over other work and got what I wanted on {len(receipts)} different days."


def comparison(
    steps: dict[str, Preparation],
    p: Person,
    goals: list[Ambition],
    considered: dict[str, Alternative],
    scores: dict[str, int],
    routine: str,
    urgent: bool,
    judgment: Literal["local", "retained", "policy"],
    satisfactory: list[int],
) -> Comparison:
    options = {k: v for k, v in considered.items() if v.excluded}
    for a in goals:
        evidence = [a.origin, a.latest, a.review_event]
        if proposal := considered.get(a.wish):
            evidence.extend(proposal.basis)
        if a.interest in {"mastery", "independence"} and (work := p.practice.get(a.subject)):
            evidence.append(work.latest)
        if a.interest == "solvency":
            evidence.append(p.debt_receipt(a.subject))
        if b := p.bonds.get(a.subject):
            evidence.append(b.last)
        options[a.wish] = Alternative(
            reason=(a.motive + " " + steps[a.interest].detail).rstrip(),
            interest=a.interest,
            action=steps[a.interest].action,
            requires={item: 1} if (item := steps[a.interest].missing) else {},
            method=a.subject if a.interest in {"independence", "mastery"} else "",
            basis=sorted(set(i for i in evidence if i)),
            score=None if urgent else scores.get(a.interest),
            excluded="urgent needs" if urgent else a.obstacle if a.interest not in scores else "",
        )
    options[routine] = Alternative(
        method=production.intention(p) if satisfactory else "",
        basis=satisfactory,
        reason="I need relief."
        if urgent
        else satisfaction(p, satisfactory)
        if satisfactory
        else "Preserve time for my existing routine."
        if goals
        else "No other aim reached consideration.",
        score=scores[""],
    )
    return Comparison(
        satisfactions=satisfactory,
        options=options,
        choice=p.development.choice,
        routine=routine,
        urgent=urgent,
        judgment=judgment,
    )


def evaluate(
    w: World,
    p: Person,
    eligible: list[Ambition],
    satisfactory: list[int],
    steps: dict[str, Preparation],
) -> dict[str, int]:
    """Compare a new wish against current ones before limiting simultaneous pursuit."""
    d = p.development
    scores: dict[str, int] = {}
    for a in eligible:
        if a.paused(w.day):
            continue
        appeal = a.priority + 6 * int(a.interest == d.priority) + min(12, 4 * a.progress)
        if a.interest == "solvency" and p.coins <= 5:
            appeal -= 25
        if a.interest == "companionship":
            appeal += p.grief // 3
        if a.interest == "mastery":
            appeal += d.inclination("skill in " + a.subject, w.day) - 14 * int(bool(a.obstacle))
        if a.interest == "savings":
            appeal += max(0, 8 - p.coins) * 2
        scores[a.interest] = appeal - steps[a.interest].expense
    quiet = 34 + (100 - p.traits.get("ambition", 50)) // 4 + int(p.age > 60) * 9
    if p.health < 65 or p.grief:
        quiet += 12
    scores[""] = quiet + len(satisfactory) * (1 + (100 - p.traits.get("risk", 50)) // 25)
    return scores


def contested(scores: dict[str, int], steps: dict[str, Preparation], winner: str) -> bool:
    """A close rival can still matter if its apparent disadvantage is an estimated price.

    A different source or learning through practice might spare that outlay.
    The opportunity to consider it does not waive the cost at execution.
    """
    return any(
        key != winner and score + steps.get(key, Preparation()).expense >= scores[winner] - 8
        for key, score in scores.items()
    )
