"""Deciding whether and with whom to discuss a consequential observation."""

from dataclasses import dataclass

from ..domain import Invalid
from ..domain.claims import Evidence
from ..domain.presence import can_address, can_work, free_listener
from ..domain.state import DAY, Person, Task, World
from . import letterwriting, postage, statements, testimony
from .decisions import Ask, weigh
from .proposals import Submit


@dataclass(frozen=True)
class Disclosure:
    account: Evidence
    listener: str
    reason: str
    value: int
    support: int
    address: str

    def action(self) -> str:
        purpose = "correct my account" if self.account.withdrawn else "give my account"
        route = f" by post to {self.address}" if self.address else " in person"
        return f"{purpose} to {self.listener}{route}"


def _interest(w: World, p: Person, account: Evidence, k: str) -> Disclosure | None:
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
    address = ""
    if not free_listener(w, p.name, k):
        # A known correspondent can be reached even when nobody knows
        # where they are right now. Only the delivery round checks that.
        if can_address(w, p.name, k) or k in p.losses or p.coins < postage.fee():
            return None
        try:
            address = postage.address(w, p.name, k)
        except Invalid:
            return None
        cost = postage.fee()
        value -= 100 * cost // max(1, p.coins)
        reason += f" A letter to {address} takes an hour and costs {cost} of my {p.coins} coins."
    else:
        reason += " Speaking will take five minutes."
    return Disclosure(
        account, k, reason, value + regard // 2, relation.last if relation else 0, address
    )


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
            if k and (proposed := _interest(w, p, e, k)):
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
        # Consider the most pressing issue, then whom to approach about it.
        rank = sorted(proposals, key=lambda option: -option.value)
        a = rank[0].account
        candidates = {o.action(): o for o in [x for x in rank if x.account is a][:23]}
        reason = " ".join([a.statement, *[c.reason for c in candidates.values()]])
        silence = 25 + p.hunger * 10 + (100 - p.traits.get("risk", 50)) // 6
        evidence = [
            src for c in candidates.values() for src in (c.support, a.passed.get(c.listener, 0))
        ]
        choice, cause = weigh(
            w,
            n,
            reason,
            {"keep quiet": silence, **{label: o.value for label, o in candidates.items()}},
            ask,
            kind="disclosure considered",
            causes=(a.event, a.withdrawn, *evidence),
        )
        if choice == "keep quiet":
            continue
        chosen = candidates[choice]
        k = chosen.listener
        try:
            if chosen.address:
                note = statements.letter(w, n, k, a, decision=cause)
                letterwriting.consider(w, note, chosen.value, chosen.reason, submit=submit, ask=ask)
                continue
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
