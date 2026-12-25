"""Settle specific performances. A new shift cannot absorb earlier pay."""

from ..domain import development
from ..domain.accounts import cash, increase, transfer
from ..domain.expectations import Expectation, compare
from ..domain.resources import Batch, Payable, Settlement
from ..domain.state import Invalid, WorkOrder, World


def _parties(w: World, *names: str) -> list[str]:
    return [name for name in names if name in w.people]


def pay_experience(w: World, source: int, expectation: Expectation | None = None) -> None:
    """Compare a new wage with its own terms. Recovering old claims is a different experience."""
    e = w.current_event(source)
    if not e or e.at != w.at or not e.settlements:
        raise Invalid("Pay needs a current settlement.")
    n = e.actor
    if n == w.player:
        return
    p = w.people[n]
    payer = e.settlements[0].payer
    if any(s.payer != payer or s.recipient != n for s in e.settlements):
        raise Invalid("A pay receipt must identify one employer and one recipient.")
    paid = sum(s.coins for s in e.settlements)
    goods = sum(s.redeemed for s in e.settlements)
    if goods or e.kind == "paid arrears":
        form = "goods" if goods else "coins"
        remains = w.economy.owed(payer, n)
        development.interpret(
            w,
            n,
            source,
            "settlement by " + payer,
            1,
            "relieved" if not remains else "encouraged",
            f"I recovered {paid + goods} from {payer} in {form}. {remains} remain due.",
        )
        p.development.trigger = source
        p.development.due = min(p.development.due, w.day + 1)
    else:
        due = paid + sum(s.balance for s in e.settlements)
        if e.kind not in {"wage", "service", "public payment"} or due <= 0:
            raise Invalid("Only a wage or public payment establishes punctuality.")
        result = compare(w, expectation, e.settlements[0].performance, source) if expectation else None
        issue = "pay from " + payer
        met = paid == due
        prior = p.development.outlook.get(issue)
        expected = met and (not result.surprise if result else not prior or prior.direction > 0)
        feeling = (
            ("satisfied" if expected else "relieved")
            if met
            else ("uneasy" if p.traits.get("loyalty", 50) > 65 else "resentful")
        )
        development.interpret(
            w,
            n,
            source,
            issue,
            1 if met else -1,
            feeling,
            f"{payer} paid {paid} of {due} coins.",
            lasting=not met,
            expected=expected,
            result=result,
        )
    if paid:
        development.progress(
            w,
            n,
            "savings",
            "purse",
            source,
            paid,
            "Earnings brought my savings to the amount I wanted.",
        )


def allocate(w: World, payer: str, n: str, value: int, *, paying: bool = False) -> dict[int, int]:
    """Quote oldest first, respecting any prior arrangement to collect in goods."""
    bills = w.economy.payables.get(payer, {}).get(n, {})
    pending = w.tasks.get(n)
    protected = (
        pending.parcel.claims
        if paying and pending and pending.parcel and payer == pending.town + " market"
        else {}
    )
    result: dict[int, int] = {}
    for source in sorted(bills):
        amount = min(bills[source].amount - protected.get(source, 0), value)
        if amount > 0:
            result[source] = amount
            value -= amount
        if not value:
            break
    return result


def check(w: World, payer: str, n: str, claims: dict[int, int], amount: int) -> None:
    bills = w.economy.payables.get(payer, {}).get(n, {})
    if sum(claims.values()) != amount or any(
        source not in bills or not 0 < value <= bills[source].amount for source, value in claims.items()
    ):
        raise Invalid("The unpaid wage or issuing office has changed.")


def _pay(w: World, payer: str, n: str, coins: int, earned: int) -> None:
    if coins:
        transfer(w, payer, n, "coins", coins)
        increase(w.economy.payroll, payer, coins)
        if earned:
            increase(w.economy.wages, n, earned)


def settle(
    w: World, payer: str, n: str, claims: dict[int, int], *, in_kind: bool = False
) -> list[Settlement]:
    """Retire only the allocated parts. Goods themselves move at the handoff."""
    total = sum(claims.values())
    if not total:
        return []
    check(w, payer, n, claims, total)
    bills = w.economy.payables[payer][n]
    if not in_kind:
        earned = sum(value for src, value in claims.items() if bills[src].worker == n)
        _pay(w, payer, n, total, earned)
    rows: list[Settlement] = []
    for source, value in claims.items():
        bills[source].amount -= value
        rows.append(
            Settlement(
                performance=source,
                payer=payer,
                recipient=n,
                stage="redemption" if in_kind else "cash",
                coins=0 if in_kind else value,
                redeemed=value if in_kind else 0,
                balance=bills[source].amount,
            )
        )
        if not bills[source].amount:
            del bills[source]
    if not bills:
        del w.economy.payables[payer][n]
    w.people[n].arrears -= total
    return rows


def collect(w: World, payer: str, n: str) -> int:
    if n not in w.economy.payables.get(payer, {}):
        return 0
    offered = allocate(w, payer, n, cash(w, payer), paying=True)
    paid = sum(offered.values())
    if paid:
        changes = settle(w, payer, n, offered)
        remains = w.economy.owed(payer, n)
        receipt = w.emit(
            n,
            "paid arrears",
            f"{payer} paid {paid} toward earlier claims of {n}. {remains} remain due.",
            changes={"coins": paid, "owed": remains},
            settlements=changes,
            causes=list(offered),
            audience=_parties(w, n, payer),
        )
        pay_experience(w, receipt)
    return paid


def pay_old_claims(w: World) -> None:
    for account, ledger in w.economy.payables.items():
        for name in sorted(ledger):
            if w.people[name].alive:
                collect(w, account, name)


def _record(w: World, payer: str, n: str, performance: int, value: int, worker: str) -> None:
    if value:
        bills = w.economy.payables.setdefault(payer, {}).setdefault(n, {})
        if performance in bills or value < 0 or not 0 < performance <= w.serial:
            raise Invalid("Invalid outstanding performance.")
        bills[performance] = Payable(worker=worker, amount=value)
        w.people[n].arrears += value


def _credit(
    w: World, payer: str, n: str, amount: int, source: int, *, worker: str = "", defer: bool = False
) -> Settlement:
    """Unsecured promises share a purse. An older claim takes priority."""
    if not defer:
        collect(w, payer, n)
    paid = 0 if defer else min(cash(w, payer), amount)
    _pay(w, payer, n, paid, paid if worker else 0)
    balance = amount - paid
    if balance and not w.economy.owed(payer, n):
        w.emit(
            n,
            "arrears",
            f"{payer} cannot meet {n}'s pay in full.",
            changes={"owed": balance},
            causes=[source],
            audience=_parties(w, n, payer),
        )
    _record(w, payer, n, source, balance, worker)
    return Settlement(
        performance=source,
        payer=payer,
        recipient=n,
        stage="due" if balance else "cash",
        coins=paid,
        balance=balance,
    )


def claim(w: World, payer: str, n: str, owed: int) -> int:
    """Accrue an allowance without attributing it to a shift."""
    if owed <= 0 or payer == n:
        raise Invalid("An allowance needs a payer and a positive entitlement.")
    source = w.emit(
        n, "allowance", f"{payer} owes {n} an allowance of {owed}.", audience=_parties(w, n, payer)
    )
    entry = w.events[-1]
    record = _credit(w, payer, n, owed, source)
    entry.settlements.append(record)
    return record.coins


def wage(
    w: World,
    b: Batch,
    performance: int,
    *,
    entitlement: int = 0,
    expectation: Expectation | None = None,
    service: bool = False,
    hours: int = 0,
    defer: bool = False,
) -> int:
    n, payer = b.worker, b.payer
    bill = _credit(w, payer, n, b.wage, performance, worker=n, defer=defer)
    paid = bill.coins
    event = w.emit(
        n,
        "service" if service else "wage",
        f"{n} completed {b.skill} and received {paid} of {b.wage}."
        if service
        else f"{payer} paid {n} {paid} of {b.wage} for {b.skill}.",
        changes={"earned": b.wage, "coins": paid, **({"hours": -hours} if service else {})},
        causes=[b.authority, b.approval, performance, entitlement],
        settlements=[bill],
        audience=_parties(w, n, b.employer) if service else [n],
        counterparty=b.employer if service else "",
    )
    if not defer:
        pay_experience(w, event, expectation)
    return event


def commission(w: World, n: str, order: WorkOrder, decision: int) -> None:
    """Only this job can draw the coins already reserved in its name."""
    _pay(w, order.payer, n, order.wage, order.wage)
    payment = w.emit(
        n,
        "public payment",
        f"{order.payer} paid {order.wage} coins to {n} and {order.price} for supplies.",
        causes=[order.mandate, decision],
        public=True,
        changes={"wage": order.wage, "coins": order.wage, "supplies": order.price},
    )
    w.events[-1].settlements.append(
        Settlement(
            performance=payment,
            payer=order.payer,
            recipient=n,
            stage="cash",
            coins=order.wage,
            balance=0,
        )
    )
    pay_experience(w, payment)


def inherit(w: World, n: str, heir: str) -> None:
    """Preserve performance through succession, including self-cancellation."""
    e = w.economy
    for payer, creditors in list(e.payables.items()):
        for person in list(creditors):
            if n not in {person, payer}:
                continue
            previous = creditors.pop(person)
            total = sum(debt.amount for debt in previous.values())
            w.people[person].arrears -= total
            recipient = heir if person == n else person
            successor = heir if payer == n else payer
            lapse = not heir or successor == recipient
            rows = []
            for source, debt in previous.items():
                amount = debt.amount
                if lapse:
                    increase(e.lapsed, person, amount)
                else:
                    _record(w, successor, recipient, source, amount, debt.worker)
                rows.append(
                    Settlement(
                        performance=source,
                        payer=payer if lapse else successor,
                        recipient=person if lapse else recipient,
                        stage="lapsed" if lapse else "succession",
                        lapsed=amount if lapse else 0,
                        balance=0 if lapse else amount,
                    )
                )
            w.emit(
                n,
                "pay claim lapsed" if lapse else "pay claim inherited",
                f"The claim of {person} on {payer} lapsed."
                if lapse
                else f"{successor} now owes {recipient} {total}.",
                causes=list(previous),
                settlements=rows,
                audience=_parties(w, person, payer, heir),
            )
    e.payables.pop(n, None)
