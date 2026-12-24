"""A person can have good reason for an incorrect identification."""

from ..domain.claims import Evidence, Lead, Unknown, learn, withdraw
from ..domain.knowledge import remember
from ..domain.presence import witness
from ..domain.state import Person, World


def _plausible(p: Person, lead: Lead, minute: int) -> int:
    """Proximity fades. A previous grievance can bias an ambiguous impression."""
    age = minute - lead.minute
    presence = max(0, 36 - age)
    if not presence:
        return 0
    relation = p.bonds.get(lead.name)
    trust = relation.trust - relation.resentment if relation else 0
    regard = p.reputation.get(lead.name, 0) + trust
    return min(65, max(0, presence + 8 * int(lead.shared) - max(-20, min(20, regard // 3))))


def _infer(w: World, p: Person, case: Unknown) -> None:
    occasion = case.occasion
    leads = {x.name: _plausible(p, x, occasion.minute) for x in case.leads}
    candidates = sorted((score, name) for name, score in leads.items() if score > 0)
    caution = 30 + p.customs.get("fairness", 50) // 4 - p.traits.get("risk", 50) // 5
    choice = ""
    confidence = 0
    if candidates:
        confidence, first = candidates[-1]
        rival = candidates[-2][0] if len(candidates) > 1 else 0
        if confidence > caution and confidence - rival > 5:
            choice = first
    prior = p.accounts(occasion)
    if any(e.supports and not e.tentative and e.confidence >= confidence for e in prior):
        choice = ""
    statement = (
        f"I suspect {choice} because we were near one another. I could not identify who did it."
        if choice
        else "I could not tell who it was."
    )
    text = case.text + " " + statement
    case.subject = choice
    case.interpretation = w.emit(
        p.name,
        "interpretation",
        text,
        causes=[case.seen, *(x.source for x in case.leads), *(e.event for e in prior)],
        changes={"caution": caution, **leads},
        audience=[],
        channel="inference",
        choice=choice or "unidentified",
    )
    if not choice:
        return
    learn(
        p,
        choice,
        occasion.action,
        Evidence(
            event=case.interpretation,
            origin=case.interpretation,
            at=w.at,
            basis=case.seen,
            via="inference",
            author=p.name,
            statement=text,
            confidence=confidence,
            transferable=True,
            tentative=True,
            occasion=occasion,
        ),
    )
    remember(
        w,
        p.name,
        case.interpretation,
        "suspicion",
        text,
        choice,
        source=p.name,
        weight=4,
    )


def _reconsider(w: World, p: Person, case: Unknown) -> None:
    prior = p.reports[case.interpretation]
    accounts = p.accounts(case.occasion, history=True)
    if not any(max(e.withdrawn, e.event) > max(case.interpretation, case.review) for e in accounts):
        return
    opposition: dict[str, int] = {}
    support: dict[str, int] = {}
    for e in accounts:
        if e is prior or e.withdrawn:
            continue
        if e.subject != case.subject and not e.supports:
            continue
        side = support if e.subject == case.subject and e.supports else opposition
        side[e.claimant] = max(side.get(e.claimant, 0), e.confidence)
    cost = prior.confidence + p.traits.get("pride", 50) // 4 + sum(support.values())
    contrary = sum(opposition.values())
    change = contrary > cost
    text = (
        f"I withdraw my suspicion about {case.subject}. Other accounts outweigh my impression."
        if change
        else f"I am still unsure who was responsible. My suspicion about {case.subject} is unproven."
    )
    event = w.emit(
        p.name,
        "identification reviewed",
        text,
        choice="withdraw" if change else "uncertain",
        changes={"prior and support": cost, "contradiction": contrary},
        audience=[],
        channel="inference",
        causes=[
            case.seen,
            case.interpretation,
            case.review,
            *(e.withdrawn or e.event for e in accounts),
        ],
    )
    case.review = event
    if change:
        withdraw(p, prior, event, [])
        case.revised = event
    remember(w, p.name, event, "reconsideration", text, case.subject, source=p.name, weight=5)


def review(w: World) -> None:
    """Revisit incomplete observations in quiet moments without consulting the incident log."""
    for n in w.living():
        p = w.people[n]
        if n == w.player or not p.unknown or n in w.suspended or n in w.tasks or not witness(w, n):
            continue
        for case in p.unknown.values():
            if not case.interpretation:
                _infer(w, p, case)
            elif case.subject and not case.revised:
                _reconsider(w, p, case)
