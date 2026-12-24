"""A balance someone can act on, distinct from the claim held against them."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid, Record
from .calendar import timestamp

if TYPE_CHECKING:
    from .state import World


class Advice(Record):
    """One dated change, so a late statement cannot undo a subsequent payment."""

    debtor: str
    creditor: str
    issued: int
    at: int
    claim: int
    due: int
    change: int

    def words(self) -> str:
        if not self.change:
            return f"{self.debtor} no longer owes {self.creditor}."
        when = f" Due {timestamp(self.due)}." if self.due else ""
        unit = "coin" if self.change == 1 else "coins"
        return f"Charge to {self.debtor} payable to {self.creditor}, {self.change} {unit}. Entered {timestamp(self.at)}.{when}"

    def valid(self, w: World) -> bool:
        record = w.current_event(self.issued)
        return (
            self.debtor in w.people
            and self.creditor in w.people
            and self.debtor != self.creditor
            and 0 <= self.claim <= self.issued <= w.serial
            and 0 <= self.at <= w.at
            and (not record or record.at == self.at)
            and self.issued > 0
            and self.due >= 0
            and (
                not record
                or (
                    record.kind == "inheritance"
                    or record.kind == "rent"
                    and record.changes.get("unpaid") == self.change > 0
                    or record.kind == "loan"
                    and record.actor == self.creditor
                    and record.counterparty == self.debtor
                    and record.changes.get("principal") == self.change
                    or record.kind == "repayment"
                    and record.actor == self.debtor
                    and record.counterparty == self.creditor
                    and record.changes.get("debt") == self.change
                )
            )
        )


class Balance(Record):
    """The last information to reach a debtor, including an acknowledged release."""

    amount: int = 0
    receipt: int = 0
    due: int = 0
    released: int = 0

    def apply(self, notice: Advice, receipt: int) -> None:
        if notice.issued <= self.released:
            return
        if not notice.change:
            self.released = notice.issued
            self.amount = 0
        else:
            self.amount += notice.change
        self.due = notice.due if self.amount else 0
        self.receipt = receipt

    def check(self, w: World, person: str) -> None:
        event = w.current_event(self.receipt)
        if (
            self.amount < 0
            or self.due < 0
            or not 0 <= self.released <= self.receipt <= w.serial
            or event
            and (
                person not in event.audience
                or event.kind not in {"account statement", "rent", "repayment", "loan", "inheritance"}
            )
        ):
            raise Invalid("A personal balance needs the debtor's own receipt.")


def reconcile(w: World) -> None:
    """Every live debtor's account must reconcile after the outstanding entries reach them."""
    pending: dict[tuple[str, str], Balance] = {}
    for message in sorted((m for m in w.society.notices if m.statement), key=lambda m: m.source):
        item = message.statement
        if not item or item.debtor not in w.people:
            raise Invalid("Missing debtor.")
        p = w.people[item.debtor]
        if p.alive:
            if item.creditor not in p.balances:
                raise Invalid("An unseen charge needs a prior balance.")
            entry = pending.setdefault(
                (item.debtor, item.creditor), p.balances[item.creditor].model_copy()
            )
            entry.apply(item, item.issued)
    for n, p in w.people.items():
        if (
            not (p.debts.keys() | p.balances.keys()) <= w.people.keys()
            or n in p.debts
            or n in p.balances
            or any(q <= 0 for q in p.debts.values())
        ):
            raise Invalid("A debt requires two different people and a positive amount.")
        for k, balance in p.balances.items():
            balance.check(w, n)
            if pending.get((n, k), balance).amount != p.debts.get(k, 0):
                raise Invalid("Personal balances and undelivered statements must reconcile.")
