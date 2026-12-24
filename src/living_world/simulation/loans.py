"""Record personal liabilities where they arise. Inform each debtor through an actual channel."""

from dataclasses import dataclass, field

from ..domain import DAY, Invalid, development
from ..domain.accounts import transfer
from ..domain.credit import Advice, Balance
from ..domain.deliberation import remind
from ..domain.presence import witness
from ..domain.state import World
from ..domain.ties import Notice
from . import custody


def _learn(w: World, notice: Advice, receipt: int) -> None:
    n, k = notice.debtor, notice.creditor
    p = w.people[n]
    event = w.current_event(receipt)
    if not event or n not in event.audience or not notice.valid(w):
        raise Invalid("A change of balance requires the debtor's own receipt.")
    entry = p.balances[k]
    entry.apply(notice, receipt)
    if not entry.amount and k not in p.debts and not entry.released:
        del p.balances[k]
    if n != w.player and event.kind == "account statement" and entry.receipt == receipt:
        if (
            notice.change > 0
            and entry.amount
            and (revision := development.revise_settlement(w, n, k, notice.issued, receipt))
        ):
            remind(w, n, revision, aims=True)
        remind(w, n, receipt, aims=True)
        remind(w, n, receipt)


def inspect(w: World, n: str, arrival: int) -> None:
    """A return to the office can bring news before the next round."""
    if not w.people[n].balances:
        return
    for m in list(w.society.notices):
        if m.statement and m.recipient == n and witness(w, n, m.town, m.collection):
            w.society.notices.remove(m)
            receive(w, m.statement, arrival=arrival)


def receive(w: World, notice: Advice, *, arrival: int | None = None) -> None:
    event = w.emit(
        notice.debtor,
        "account statement",
        notice.words(),
        channel="letter" if arrival is None else "observation",
        causes=[notice.issued, arrival or 0],
        urgent=True,
    )
    _learn(w, notice, event)


def post(w: World, n: str, k: str, change: int, source: int, *, due: int = 0, default: int = 0) -> None:
    """One entry on the ledger, one direct receipt or sealed advice. Zero releases a claim."""
    record = w.current_event(source)
    if not record or record.at != w.at:
        raise Invalid("A change of debt needs a current entry.")
    p = w.people[n]
    e = w.economy
    prior = p.debts.get(k, 0)
    p.balances.setdefault(k, Balance(amount=prior, due=e.loan_due.get(n, {}).get(k, 0)))
    amount = prior + change if change else 0
    if amount < 0:
        raise Invalid("Payment exceeds the outstanding debt")
    if amount:
        p.debts[k] = amount
        if not prior:
            e.loan_source.setdefault(n, {})[k] = source
        if due:
            schedule = e.loan_due.setdefault(n, {})
            schedule[k] = min(due, schedule.get(k, due))
        if default:
            e.defaulted.setdefault(n, {}).setdefault(k, default)
    else:
        p.debts.pop(k, None)
        for ledger in (e.loan_source, e.loan_due, e.defaulted):
            ledger.get(n, {}).pop(k, None)
    notice = Advice(
        debtor=n,
        creditor=k,
        change=change,
        issued=source,
        at=record.at,
        due=e.loan_due.get(n, {}).get(k, 0),
        claim=e.loan_source.get(n, {}).get(k, 0),
    )
    if not notice.valid(w):
        raise Invalid("The account change does not match the entry.")
    if n in record.audience:
        _learn(w, notice, source)
    else:
        w.society.notices.append(
            Notice(
                town=record.town,
                collection=record.site,
                recipient=n,
                subject=k,
                kind="statement",
                source=source,
                posted=w.at,
                due=w.at + DAY,
                statement=notice,
                text=notice.words(),
            )
        )


def payment(w: World, n: str, creditor: str, units: int) -> None:
    """Knowing what I owe cannot waive the actual limit, or the converse."""
    p = w.people[n]
    if not 0 < units <= min(p.known_debts.get(creditor, 0), p.debts.get(creditor, 0)):
        raise Invalid("Payment exceeds the outstanding debt")


@dataclass(frozen=True)
class Reassignment:
    debtor: str
    creditor: str
    amount: int
    due: int
    default: int


@dataclass
class Settlement:
    paid: int = 0
    debt: int = 0
    entries: list[Reassignment] = field(default_factory=list)

    def publish(self, w: World, source: int) -> None:
        for move in self.entries:
            post(w, move.debtor, move.creditor, move.amount, source, due=move.due, default=move.default)


def settle(w: World, n: str, heir: str, source: int, site: str) -> Settlement:
    """Dispose of balances at death. Preserve the deadline but give the new parties new receipts."""
    p = w.people[n]
    e = w.economy
    settlement = Settlement()

    def move(debtor: str, creditor: str, amount: int) -> None:
        due = e.loan_due.get(debtor, {}).get(creditor, 0)
        default = e.defaulted.get(debtor, {}).get(creditor, 0)
        if creditor == n:
            settlement.entries.append(Reassignment(debtor, n, 0, 0, 0))
        left = heir if debtor == n else debtor
        right = heir if creditor == n else creditor
        if amount and heir and left != right:
            settlement.entries.append(Reassignment(left, right, amount, due, default))
            if debtor == n:
                settlement.debt += amount

    for creditor, amount in sorted(p.debts.items()):
        paid = min(p.coins, amount)
        if paid:
            transfer(w, n, custody.deposit(w, p.town, creditor, source, site), "coins", paid)
            settlement.paid += paid
        move(n, creditor, amount - paid)
    for who, other in w.people.items():
        if value := other.debts.get(n):
            move(who, n, value)
    for ledger in (e.loan_source, e.loan_due, e.defaulted):
        ledger.pop(n, None)
    p.debts.clear()
    p.balances.clear()
    return settlement
