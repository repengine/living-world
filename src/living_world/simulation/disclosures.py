"""Deciding whether and with whom to discuss a consequential observation."""

from dataclasses import dataclass

from ..domain import Invalid
from ..domain.claims import Evidence
from ..domain.presence import can_work, free_listener
from ..domain.state import DAY, Person, Task, World
from . import testimony
from .decisions import Ask, weigh
from .proposals import Submit


@dataclass(frozen=True)
class Disclosure:
    account: Evidence
    listener: str
    reason: str
    value: int
    support: int


def _interest(p: Person, account: Evidence, k: str) -> Disclosure | None:
    occasion = account.occasion
    if not occasion or k in {p.name, account.subject} or not testimony.eligible(account, k, "gossip"):
        return None
    relation = p.bonds.get(k)
    regard = (relation.trust - relation.resentment if relation else 0) + p.reputation.get(k, 0)
    if account.withdrawn:
        reason = f"I passed this on to {k} and the account has since been withdrawn."
        value = 32 + p.traits.get("honesty", 50) // 2 + p.customs.get("fairness", 50) // 4
    elif k == occasion.affected:
        reason = f"{k} was directly affected."
        value = account.confidence // 2 + p.traits.get("empathy", 50) // 3
    elif relation and regard > 0:
        reason = f"I trust {k} enough to discuss what I saw."
        value = account.confidence // 3 + p.traits.get("sociability", 50) // 3
    else:
        return None
    if account.tentative and not account.withdrawn:
        reason += " I could be wrong about the person."
        value -= p.customs.get("fairness", 50) // 4
    return Disclosure(account, k, reason, value + regard // 2, relation.last if relation else 0)


def options(w: World, p: Person) -> list[Disclosure]:
    choices: list[Disclosure] = []
    for e in p.reports.values():
        if not e.occasion:
            continue
        if e.withdrawn:
            listeners = list(e.passed)
        elif e.author == p.name and not e.passed and w.at - e.at <= 7 * DAY:
            listeners = list(dict.fromkeys([e.occasion.affected, *p.bonds]))
        else:
            continue
        for k in listeners:
            if not k or not free_listener(w, p.name, k):
                continue
            if proposed := _interest(p, e, k):
                choices.append(proposed)
    return choices


def discuss(w: World, ask: Ask, *, submit: Submit) -> None:
    """A missing opportunity cannot stand in for discretion, or a decision for delivery."""
    for n in w.living():
        p = w.people[n]
        if n == w.player or not can_work(w, n) or n in w.suspended or n in w.journeys:
            continue
        proposals = options(w, p)
        if not proposals:
            continue
        best = max(proposals, key=lambda x: x.value)
        a, k = best.account, best.listener
        act = f"correct my account to {k}" if a.withdrawn else f"tell {k} what I think"
        reason = f"{a.statement} {best.reason} Speaking will take five minutes."
        silence = 25 + p.hunger * 10 + (100 - p.traits.get("risk", 50)) // 6
        choice, cause = weigh(
            w,
            n,
            reason,
            {"keep quiet": silence, act: best.value},
            ask,
            kind="disclosure considered",
            causes=(a.event, a.withdrawn, best.support, a.passed.get(k, 0)),
        )
        if choice != act:
            continue
        try:
            submit(
                w,
                Task(
                    actor=n,
                    verb="gossip",
                    target=k,
                    item=a.subject,
                    agreement=a.reference,
                    decision=cause,
                ),
            )
        except Invalid as exc:
            w.emit(n, "blocked", f"I could not tell {k}. {exc}", causes=[cause], audience=[n])
