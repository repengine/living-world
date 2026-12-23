"""Named counterparties, accepted local trades, credit and contracts."""

from __future__ import annotations

from ..domain import development
from ..domain.accounts import available, cash, increase, transfer
from ..domain.resources import AccountLine, Lease
from ..domain.state import DAY, Invalid, Task, World, timestamp
from .production import TASKS, can_work, learn, plan, produce
from .social import react

PARTIES = {"give", "barter", "hire", "teach", "lend", "repay"}


def pay_experience(w: World, n: str, payer: str, source: int, paid: int, due: int) -> None:
    p = w.people[n]
    if n == w.player:
        return
    if paid < due or "pay from " + payer in p.development.outlook:
        development.interpret(
            p,
            source,
            w.at,
            "pay from " + payer,
            1 if paid >= due else -1,
            "relieved"
            if paid >= due
            else "uneasy"
            if p.traits.get("loyalty", 50) > 65
            else "resentful",
            f"{payer} paid {paid} of {due} coins.",
            lasting=paid < due,
        )
    if paid:
        development.progress(
            w,
            n,
            "savings",
            "purse",
            source,
            p.coins,
            "Earnings brought my savings to the amount I wanted.",
        )


def claim(w: World, payer: str, n: str, owed: int) -> int:
    """A wage is earned for work done. A creditor retains the shortfall."""
    e = w.economy
    ledger = e.arrears.setdefault(payer, {})
    total = owed + ledger.get(n, 0)
    paid = min(cash(w, payer), total)
    if paid:
        transfer(w, payer, n, "coins", paid)
    if total > paid:
        if n not in ledger:
            w.emit(
                n, "arrears", f"{payer} cannot meet {n}'s pay in full.", changes={"owed": total - paid}
            )
        ledger[n] = total - paid
    else:
        if n in ledger:
            receipt = w.emit(
                n, "paid arrears", f"{payer} has paid what it owed {n}.", changes={"coins": paid}
            )
            pay_experience(w, n, payer, receipt, paid, total)
            person = w.people[n]
            if n != w.player:
                person.development.trigger = receipt
                person.development.due = w.day + 1
            del ledger[n]
    w.people[n].arrears += owed - paid
    increase(e.payroll, payer, paid)
    return paid


def pay_old_claims(w: World) -> None:
    for account, ledger in w.economy.arrears.items():
        for name in sorted(ledger):
            if w.people[name].alive:
                claim(w, account, name, 0)


def spot(
    w: World, n: str, item: str, units: int, buy: bool, *, payer: str = "", routine: bool = False
) -> int:
    """Posted quotes settle in affordable whole units, independent of donor or payer."""
    e = w.economy
    town = w.people[n].town
    m = e.markets[town]
    shop = town + " market"
    if item not in m.prices or units <= 0:
        raise Invalid("No posted price for that order")
    price = m.prices[item] if buy else m.bids[item]
    payer = (payer or n) if buy else shop
    seller, buyer = (shop, n) if buy else (n, shop)
    affordable = min(units, cash(w, payer) // price)
    qty = min(affordable, available(w, seller, item))
    if qty:
        transfer(w, payer, seller, "coins", price * qty)
        transfer(w, seller, buyer, item, qty)
        increase(m.traded, item, qty)
        if not routine:
            from .freight import authorized

            delegate = authorized(w, town)
            line = f"{seller} sold {buyer} {qty} of {units} {item} at {price} each."
            source = w.emit(
                n,
                "purchase" if buy else "sale",
                line,
                audience=[n, delegate] if delegate else [n],
                changes={
                    "coins": (-1 if buy else 1) * qty * price,
                    item: qty if buy else -qty,
                    "price": price,
                    "unfilled": units - qty,
                },
            )
            m.receipts = [*m.receipts, AccountLine(event=source, at=w.at, text=line)][-32:]
            if not buy:
                development.progress(
                    w,
                    n,
                    "savings",
                    "purse",
                    source,
                    w.people[n].coins,
                    "I reached my savings target through a sale.",
                )
    elif not routine:
        raise Invalid("No available stock or purchasing power")
    if buy and qty < affordable:
        increase(m.unfilled, item, affordable - qty)
    return qty


def books(w: World, n: str) -> None:
    from .freight import authorized

    p = w.people[n]
    key = p.town
    market = w.economy.markets[key]
    if n != authorized(w, key) or not can_work(w, n):
        raise Invalid("Only the local market delegate can consult these books.")
    rows = [r for r in market.receipts if r.event > p.last_book.get(key, 0)]
    if not rows:
        w.emit(
            n, "accounts read", f"There are no new individual sales slips at {key}.", channel="account"
        )
        return
    # Slips are a rolling business record. The reader learns of the transaction now.
    for row in rows:
        text = f"Recorded at {timestamp(row.at)} in the {key} books. {row.text}"
        w.emit(n, "accounts read", text, causes=[row.event], channel="account")
    p.last_book[key] = rows[-1].event
    p.readings[key + " receipts"] = " ".join(
        f"{timestamp(r.at)} · {r.text}" for r in market.receipts[-4:]
    )


def repayment(w: World, n: str, target: str, units: int) -> None:
    p = w.people[n]
    if not 0 < units <= p.debts.get(target, 0):
        raise Invalid("Payment exceeds the outstanding debt")
    transfer(w, n, target, "coins", units)
    p.debts[target] -= units
    if p.debts[target] == 0:
        del p.debts[target]
        w.economy.loan_due.get(n, {}).pop(target, None)
        w.economy.defaulted.get(n, {}).pop(target, None)
    event = w.emit(
        n,
        "repayment",
        f"{n} repaid {target} {units} coins.",
        audience=[n, target],
        changes={"coins": -units, "debt": -units},
    )
    react(w, target, n, "repayment", event)
    development.progress(w, n, "solvency", target, event, units, "The creditor received the balance.")


def defaults(w: World) -> None:
    e = w.economy
    for n, debts in e.loan_due.items():
        p = w.people[n]
        if not p.alive or p.away:
            continue
        for other, due in sorted(debts.items()):
            if due > w.day or not p.debts.get(other) or not w.people[other].alive:
                continue
            peer = w.people[other]
            if p.town != peer.town or peer.away or n in w.travel or other in w.travel:
                continue
            if n != w.player and p.coins > 4 and p.traits.get("honesty", 50) >= 40:
                repayment(w, n, other, min(p.coins - 4, p.debts[other]))
            if p.debts.get(other) and other not in e.defaulted.get(n, {}):
                event = w.emit(
                    n,
                    "default",
                    f"{n} missed the due date on {other}'s loan.",
                    audience=[n, other],
                    changes={"unpaid": p.debts[other]},
                )
                e.defaulted.setdefault(n, {})[other] = event
                react(w, other, n, "betrayal", event)


def counterpart(w: World, n: str, verb: str, item: str, target: str, units: int) -> None:
    p = w.people[n]
    q = w.people.get(target)
    if (
        not q
        or n == target
        or not q.alive
        or q.away
        or q.town != p.town
        or target in w.travel
        or target == w.player
        and verb != "repay"
    ):
        raise Invalid("No available counterparty")
    b = q.bonds.get(n)
    from .reflection import reserve

    trust = ((b.trust - b.resentment) if b else 0) - reserve(w, target, n)
    if verb not in {"give", "repay"} and (trust < -10 or q.age < 12 or target in w.civic.imprisoned):
        raise Invalid("The other party refuses those terms")
    if verb == "repay":
        repayment(w, n, target, units)
    elif verb == "teach":
        master = p.skills.get(item, 0)
        skill = q.skills.get(item, 0)
        if (
            item not in TASKS
            or not can_work(w, target)
            or master <= skill
            or units != 1
            or q.apprentice
            and q.apprentice != n
            and trust < 15
        ):
            raise Invalid("No willing learner with time for that lesson")
        source = w.emit(
            n,
            "lesson",
            f"{n} demonstrated {item} to {target} for an hour.",
            audience=[n, target],
            changes={"teacher hours": -1, "learner hours": -1, "level": master},
        )
        q.labor -= 1
        learn(w, target, item, f"instruction from {n} at level {master}", master, master, source)
        if (
            item in w.economy.methods.get(n, [])
            and skill >= 2
            and item not in w.economy.methods.get(target, [])
        ):
            w.economy.methods.setdefault(target, []).append(item)
            w.emit(target, "method", f"{target} learned {n}'s improvement to {item}.", causes=[source])
        react(w, target, n, "teaching", source)
    elif verb == "hire":
        if (
            item not in TASKS - {"home", "service", "trade", "guard", "haul"}
            or units > p.coins
            or units < max(2, 2 + q.skills.get(item, 0) - trust // 25)
            or q.age < 18
            or not can_work(w, target)
            or any(c.worker == target for c in w.economy.contracts)
        ):
            raise Invalid("The worker cannot accept that offer")
        event = w.emit(
            n,
            "contract",
            f"{n} hired {target} for {item} tomorrow for {units} coins.",
            audience=[n, target],
            changes={"wage": units, "day": w.day + 1},
        )
        w.economy.contracts.append(
            Lease(employer=n, worker=target, task=item, wage=units, due=w.day + 1, source=event)
        )
    elif verb == "lend":
        if (
            q.age < 18
            or q.coins >= 12
            or units > 12
            or q.debts.get(n)
            or w.economy.defaulted.get(target, {}).get(n)
        ):
            raise Invalid("Borrower will not accept the loan")
        transfer(w, n, target, "coins", units)
        q.debts[n] = units
        w.economy.loan_due.setdefault(target, {})[n] = w.day + 7
        event = w.emit(
            n,
            "loan",
            f"{target} borrowed {units} from {n}, due in seven days.",
            audience=[n, target],
            until=w.at + 7 * DAY,
            changes={"principal": units},
        )
        react(w, target, n, "aid", event)
    elif verb == "barter":
        offer, _, want = item.partition(":")
        prices = w.economy.markets[p.town].prices
        if offer not in prices or want not in prices or offer == want:
            raise Invalid("Choose two different quoted goods")
        received = units * prices[offer] // prices[want]
        remainder = q.inventory.get(want, 0) - received
        if (
            received < 1
            or remainder < (3 if want == "food" else 0)
            or p.inventory.get(offer, 0) < units
        ):
            raise Invalid("The proposed barter would exceed available stores")
        transfer(w, n, target, offer, units)
        transfer(w, target, n, want, received)
        event = w.emit(
            n,
            "barter",
            f"{n} traded {units} {offer} for {target}'s {received} {want}.",
            audience=[n, target],
            changes={offer: -units, want: received},
        )
        react(w, target, n, "kept", event)
    else:
        transfer(w, n, target, item, units)
        event = w.emit(
            n,
            "gift",
            f"{n} gave {target} {units} {item}.",
            movement=w.assistance(n, target, item, units),
            audience=[n, target],
            changes={item: -units},
        )
        react(w, target, n, "aid", event)
    p.labor -= 1


def lapse(w: World, n: str, employer: str, skill: str, source: int, reason: str) -> None:
    w.emit(
        n,
        "lapsed contract",
        f"{skill} for {employer} could not go ahead. {reason}",
        audience=[employer, n],
        causes=[source],
        urgent=w.player in {employer, n},
    )


def contracts(w: World) -> None:
    """Call in yesterday's accepted shifts before today's open offers."""
    from .clock import begin

    pending = []
    for c in w.economy.contracts:
        if c.due > w.day:
            pending.append(c)
            continue
        worker = w.people[c.worker]
        boss = w.people[c.employer]
        if (
            c.due != w.day
            or not boss.alive
            or boss.away
            or boss.town != worker.town
            or c.employer in w.travel
            or c.employer in w.civic.imprisoned
        ):
            lapse(w, c.worker, c.employer, c.task, c.source, "The employer was unavailable.")
            continue
        if c.worker == w.player:
            # A resident taking control still chooses whether to keep the appointment.
            w.emit(
                c.worker,
                "shift due",
                f"Your shift with {c.employer} is due today. Work {c.task} for {c.wage} coins.",
                causes=[c.source],
                urgent=True,
            )
            pending.append(c)
            continue
        b = plan(w, c.worker, c.task, c.employer)
        if not b:
            lapse(
                w,
                c.worker,
                c.employer,
                c.task,
                c.source,
                "The worker, time or supplies were unavailable.",
            )
            continue
        b.payer = b.employer = c.employer
        b.wage, b.authority = c.wage, c.source
        begin(
            w,
            Task(
                actor=c.worker,
                verb="employment",
                item=c.task,
                target=c.employer,
                cause=c.source,
                agreement=c.source,
                batch=b,
            ),
        )
    w.economy.contracts = pending


def finish(w: World, t: Task) -> None:
    b = t.batch
    if not b or not b.employer or b.employer != t.target or t.agreement != b.authority:
        raise Invalid("No matching shift.")
    boss = w.people[b.employer]
    if (
        not boss.alive
        or boss.away
        or boss.town != b.town
        or boss.name in w.travel
        or boss.name in w.civic.imprisoned
    ):
        raise Invalid("The employer is no longer available.")
    hours = produce(w, t.actor, t.item, b.employer, batch=b, charged=t.charged)
    if not hours:
        raise Invalid("The work or its inputs are unavailable.")
    paid = claim(w, b.employer, t.actor, b.wage)
    event = w.emit(
        t.actor,
        "service",
        f"{t.actor} completed {t.item} and received {paid} of {b.wage}.",
        audience=[t.actor, b.employer],
        causes=[b.authority, w.people[t.actor].routine.outcome],
        changes={"hours": -hours, "coins": paid, "earned": b.wage},
    )
    w.economy.days_worked[t.actor] = w.day
    increase(w.economy.wages, t.actor, paid)
    increase(w.economy.task_log.setdefault(t.actor, {}), t.item, 1)
    react(w, b.employer, t.actor, "kept", event)
    pay_experience(w, t.actor, b.employer, event, paid, b.wage)
