"""Proof of progress survives a change of frame without consulting today's skill or wallet."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid, Record
from .accounts import owned_coins

if TYPE_CHECKING:
    from .intentions import Ambition
    from .state import Event, World


class Performance(Record):
    """One result in a continuing pursuit. The original event remains in the journal."""

    event: int
    person: str
    at: int
    kind: str
    subject: str
    amount: int
    prior: int
    answer: int = 0

    def total(self, a: Ambition) -> int:
        return self.amount if a.interest == "mastery" else self.prior + self.amount

    def verify(self, w: World, n: str, a: Ambition, *, new: bool = False) -> None:
        if not (
            a.origin < self.event <= w.serial
            and 0 <= self.at <= w.at
            and self.person == n
            and self.subject == a.subject
            and self.amount > 0
            and self.prior >= 0
        ):
            raise Invalid("Personal progress needs a dated result in the intended pursuit.")
        e = w.current_event(self.event)
        if new and (not e or e.at != w.at):
            raise Invalid("Use a current performance record.")
        if e:
            if n not in e.audience or (self.kind, self.at) != (e.kind, e.at):
                raise Invalid("No evidence of personal performance.")
            self._match(n, a, e)
        if not new:
            return
        # These values may change after the event. Check them only when crediting it.
        p = w.people[n]
        if a.interest == "independence" and (
            not (work := p.practice.get(self.subject)) or work.latest != self.event
        ):
            raise Invalid("Independent work needs a completed shift.")
        if a.interest == "mastery" and p.skills.get(self.subject) != self.amount:
            raise Invalid("Mastery needs a new skill level.")
        if a.interest == "savings" and owned_coins(w, n) < self.total(a):
            raise Invalid("Savings require received income.")

    def _match(self, n: str, a: Ambition, e: Event) -> None:
        subject = self.subject
        if a.interest == "mastery":
            if (
                e.kind != "learned"
                or e.actor != n
                or e.skill != subject
                or e.changes.get("proficiency") != self.amount
            ):
                raise Invalid("Mastery needs a new skill level.")
        elif a.interest == "solvency":
            if (
                e.kind != "repayment"
                or e.actor != n
                or e.counterparty != subject
                or not {n, subject}.issubset(e.met)
                or e.changes.get("debt") != -self.amount
                or e.changes.get("coins") != -self.amount
            ):
                raise Invalid("Only repayment reduces a personal debt.")
        elif a.interest == "independence":
            if (
                e.kind != "work"
                or e.actor != n
                or e.beneficiary != n
                or e.skill != subject
                or self.amount != 1
                or e.changes.get("hours", 0) >= 0
                or not any(q > 0 for q in e.changes.values())
            ):
                raise Invalid("Independent work needs a completed shift.")
        elif a.interest == "savings":
            paid = e.changes.get("coins", 0)
            if (
                e.kind not in {"wage", "service", "paid arrears", "sale", "public payment"}
                or e.actor != n
                or not 0 < paid == self.amount
                or e.kind != "sale"
                and sum(s.coins for s in e.settlements if s.recipient == n) != paid
            ):
                raise Invalid("Savings require received income.")
        else:
            exchange = (
                e.kind == "letter received"
                and e.actor == n
                and e.counterparty == subject
                and self.answer in a.attempt_sources
                and self.answer in e.causes
            )
            meeting = e.kind in {"visit", "gather"} and {n, subject}.issubset(e.met)
            if self.amount != 1 or not (exchange or meeting):
                raise Invalid("The aim needs shared attendance or a reply to my letter.")


def credit(w: World, n: str, a: Ambition, event: int, amount: int) -> bool:
    e = w.current_event(event)
    if not e:
        raise Invalid("Use a current performance record.")
    answer = 0
    if a.interest == "companionship" and (letter := w.people[n].received(a.subject, event)):
        answer = letter.answers
        if answer and answer not in a.attempt_sources:
            return False
    step = Performance(
        event=event,
        person=n,
        at=e.at,
        kind=e.kind,
        subject=a.subject,
        amount=amount,
        prior=a.kept if a.interest == "savings" else a.progress,
        answer=answer,
    )
    step.verify(w, n, a, new=True)
    if a.interest == "savings":
        a.kept = step.total(a)
    a.performance = [*a.performance, step][-16:]
    a.obstacle = ""
    return True
