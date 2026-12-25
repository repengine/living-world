"""The creditor's legal deadline and a debtor's own chance to respond."""

from collections.abc import Iterator

from ..domain.deliberation import Alternative, remind
from ..domain.presence import together
from ..domain.state import H, Task, World, timestamp
from . import approaches
from .proposals import Opportunity
from .relationships import react


def due(w: World, n: str, k: str) -> int:
    """Opening terms are known. Later advice can be missing or out of date."""
    entry = w.people[n].balances.get(k)
    return entry.due if entry else w.economy.loan_due.get(n, {}).get(k, 0)


def _warnings(w: World) -> Iterator[tuple[str, str, int]]:
    parties = set(w.economy.loan_due)
    # A release or change of creditor can still be in the post.
    parties.update(m.recipient for m in w.society.notices if m.statement)
    for n in sorted(parties):
        p = w.people[n]
        for k in sorted(p.known_debts):
            if p.alive and (when := due(w, n, k)):
                yield n, k, when - H


def boundaries(w: World) -> list[int]:
    times = [at for debts in w.economy.loan_due.values() for at in debts.values() if at > w.at]
    times.extend(at for _, _, at in _warnings(w) if at > w.at)
    return times


def review(w: World) -> None:
    """Reminding someone gives them a reason to think, even if they are busy."""
    for n, k, at in _warnings(w):
        if w.at == at:
            p = w.people[n]
            source = w.emit(
                n,
                "payment due",
                f"I have an hour until the payment to {k} falls due.",
                channel="inference",
                audience=[n] if n == w.player else [],
                causes=[p.debt_receipt(k)],
                urgent=n == w.player,
            )
            if n != w.player:
                remind(w, n, source)
    e = w.economy
    for n, debts in e.loan_due.items():
        p = w.people[n]
        for k, when in sorted(debts.items()):
            owed = p.debts.get(k, 0)
            if (
                when > w.at
                or not owed
                or not p.alive
                or not w.people[k].alive
                or k in e.defaulted.get(n, {})
            ):
                continue
            aware = k in p.known_debts and due(w, n, k) == when
            here = aware and together(w, n, k)
            event = w.emit(
                "",
                "default",
                f"{n} missed the due date on {k}'s loan.",
                town=p.town,
                site=p.site,
                audience=[n, k] if here else [n] if aware else [],
                changes={"unpaid": owed} if aware and p.known_debts[k] == owed else {},
                causes=[e.loan_source.get(n, {}).get(k, 0)],
            )
            e.defaulted.setdefault(n, {})[k] = event
            if here and k in w.events[-1].audience:
                react(w, k, n, "betrayal", event)
            if n != w.player and n in w.events[-1].audience:
                remind(w, n, event)


def options(w: World, n: str) -> dict[str, Opportunity]:
    """Compare the known amount, claim on the purse and cost of each encounter."""
    p = w.people[n]
    result = {}
    known = p.known_debts
    for k, owed in known.items():
        when = due(w, n, k)
        soon = 0 < when - w.at <= H
        reserve = 4 + min(6, p.hunger) if soon else 5
        amount = max(0, min(owed, p.coins - reserve))
        goal = p.development.active("solvency")
        value = p.traits.get("honesty", 50) + p.coins // 3 + 14 * int(bool(goal and goal.subject == k))
        reason = f"I owe {k} {owed} coins."
        if when:
            reason += f" Payment is due at {timestamp(when)}."
            if soon:
                bond = p.bonds.get(k)
                value += bond.trust - bond.resentment if bond else 0
        label = "repay a creditor" if len(known) == 1 else f"repay {k}"
        receipt = p.debt_receipt(k)
        task = Task(actor=n, verb="repay", target=k, units=amount)
        if amount <= 0 or k in p.losses:
            issue = "no funds to spare" if amount <= 0 else "creditor deceased"
            result[label] = Opportunity(
                task,
                Alternative(
                    action=task.verb,
                    reason=reason,
                    contact=k,
                    basis=[receipt] if receipt else [],
                    excluded=issue,
                ),
                "",
            )
            continue
        reason += f" I can pay {amount} and keep {p.coins - amount} coins."
        result[label] = approaches.action(
            w, [task], value, reason, [receipt], by=when if w.at < when else 0
        )
    return result
