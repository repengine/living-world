"""Named counterparties, accepted local trades, credit and contracts."""

from __future__ import annotations

from ..domain import development
from ..domain.accounts import available, cash, increase, transfer
from ..domain.presence import at_service, together
from ..domain.resources import AccountLine, Batch, Lease, Quote
from ..domain.state import DAY, H, Invalid, Task, World, timestamp
from .production import TASKS, can_work, plan, produce
from .social import react

PARTIES = {"give", "aid", "barter", "hire", "teach", "lend", "repay"}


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
    pending = w.tasks.get(n)
    reserved = (
        pending.parcel.earned * pending.parcel.price
        if pending and pending.parcel and payer == pending.town + " market"
        else 0
    )
    paid = min(cash(w, payer), max(0, total - reserved))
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


def quote(w: World, n: str, item: str, units: int, buy: bool, *, payer: str = "") -> Quote:
    town = w.people[n].town
    m = w.economy.markets[town]
    shop = town + " market"
    if not at_service(w, n, "market"):
        raise Invalid(f"Visit the stalls at {w.services[town]['market']} first.")
    if item not in m.prices or units <= 0:
        raise Invalid("No posted price for that order")
    price = m.prices[item] if buy else m.bids[item]
    payer = (payer or n) if buy else shop
    seller, buyer = (shop, n) if buy else (n, shop)
    affordable = min(units, cash(w, payer) // price)
    qty = min(affordable, available(w, seller, item))
    return Quote(
        town=town,
        item=item,
        requested=units,
        affordable=affordable,
        amount=qty,
        price=price,
        seller=seller,
        buyer=buyer,
        payer=payer,
        issuer=m.delegate,
    )


def check_quote(w: World, q: Quote, n: str) -> None:
    m = w.economy.markets[q.town]
    if (
        q.town != w.people[n].town
        or not at_service(w, n, "market")
        or n in w.civic.imprisoned
        or m.delegate != q.issuer
        or cash(w, q.payer) < q.amount * q.price
        or available(w, q.seller, q.item) < q.amount
    ):
        raise Invalid("The quoted transaction is no longer available.")


def spot(
    w: World,
    n: str,
    item: str,
    units: int,
    buy: bool,
    *,
    payer: str = "",
    routine: bool = False,
    order: Quote | None = None,
) -> int:
    """Settle a bound quote. Never expand it just because other stock arrived."""
    q = order or quote(w, n, item, units, buy, payer=payer)
    check_quote(w, q, n)
    if q.item != item or q.requested != units or (q.buyer if buy else q.seller) != n:
        raise Invalid("The quote belongs to a different transaction.")
    town = q.town
    m = w.economy.markets[town]
    affordable, qty, price, payer, seller, buyer = (
        q.affordable,
        q.amount,
        q.price,
        q.payer,
        q.seller,
        q.buyer,
    )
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


def trade(w: World, n: str, item: str, units: int, buy: bool, order: Quote | None = None) -> None:
    if not can_work(w, n):
        raise Invalid("No available trading time")
    spot(w, n, item, units, buy, order=order)
    w.people[n].labor -= 1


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
    if not together(w, n, target) or target in w.civic.imprisoned:
        raise Invalid("The creditor is out of reach.")
    if not 0 < units <= p.debts.get(target, 0):
        raise Invalid("Payment exceeds the outstanding debt")
    transfer(w, n, target, "coins", units)
    p.debts[target] -= units
    evidence = w.economy.loan_source.get(n, {}).get(target, 0)
    if p.debts[target] == 0:
        w.economy.loan_source.get(n, {}).pop(target, None)
        del p.debts[target]
        w.economy.loan_due.get(n, {}).pop(target, None)
        w.economy.defaulted.get(n, {}).pop(target, None)
    event = w.emit(
        n,
        "repayment",
        f"{n} repaid {target} {units} coins.",
        audience=[n, target],
        changes={"coins": -units, "debt": -units},
        causes=[evidence],
    )
    react(w, target, n, "repayment", event)
    development.progress(w, n, "solvency", target, event, units, "The creditor received the balance.")


def due_events(w: World) -> list[int]:
    return [
        at
        for debts in w.economy.loan_due.values()
        for due in debts.values()
        for at in (due - H, due)
        if at > w.at
    ]


def defaults(w: World) -> None:
    """One last opportunity before maturity. The deadline stands even during absence."""
    from .clock import begin

    e = w.economy
    for n, debts in e.loan_due.items():
        p = w.people[n]
        for other, due in sorted(debts.items()):
            owed = p.debts.get(other, 0)
            if not owed or not p.alive or not w.people[other].alive or due > w.at + H:
                continue
            evidence = e.loan_source.get(n, {}).get(other, 0)
            if due > w.at:
                if due != w.at + H or n == w.player:
                    continue
                reserve = 4 + min(6, p.hunger)
                amount = min(p.coins - reserve, owed)
                b = p.bonds.get(other)
                willing = p.traits.get("honesty", 50) + (b.trust - b.resentment if b else 0) >= 40
                if n in w.tasks or not together(w, n, other) or p.away:
                    continue
                pay = willing and amount > 0
                options = {"keep a reserve": int(not pay)}
                if amount > 0:
                    options["repay a creditor"] = int(pay)
                source = w.emit(
                    n,
                    "decision",
                    f"{n} considered a payment before the loan fell due.",
                    changes=options,
                    choice="repay a creditor" if pay else "keep a reserve",
                    causes=[evidence],
                    audience=[],
                )
                if pay:
                    try:
                        begin(
                            w,
                            Task(
                                actor=n,
                                verb="repay",
                                target=other,
                                units=amount,
                                decision=source,
                                cause=source,
                            ),
                        )
                    except Invalid as exc:
                        w.emit(n, "obstacle", str(exc), causes=[source])
                continue
            if other in e.defaulted.get(n, {}):
                continue
            event = w.emit(
                n,
                "default",
                f"{n} missed the due date on {other}'s loan.",
                audience=[n, other],
                changes={"unpaid": owed},
                causes=[evidence],
            )
            e.defaulted.setdefault(n, {})[other] = event
            if together(w, n, other):
                react(w, other, n, "betrayal", event)
            if p.focus:
                p.focus.next_review = w.day


def terms(w: World, t: Task, *, starting: bool = False) -> None:
    """Ask both sides before reserving anyone's goods, then bind the exact exchange."""
    n, target, item, units, verb = t.actor, t.target, t.item, t.units, t.verb
    if target in w.tasks or target in w.civic.imprisoned or units < 1:
        raise Invalid("The other participant is unavailable.")
    p = w.people[n]
    q = w.people.get(target)
    if (
        not q
        or n == target
        or not q.alive
        or q.away
        or not together(w, n, target)
        or target in w.travel
        or target == w.player
        and starting
        and verb not in {"give", "aid", "repay"}
    ):
        raise Invalid("No available counterparty")
    b = q.bonds.get(n)
    from .reflection import reserve

    trust = ((b.trust - b.resentment) if b else 0) - reserve(w, target, n)
    if verb not in {"aid", "give", "repay"} and (
        trust < -10 or q.age < 12 or target in w.civic.imprisoned
    ):
        raise Invalid("The other party refuses those terms")
    holds: dict[str, dict[str, int]] = {}
    if verb == "repay":
        if not 0 < units <= p.debts.get(target, 0):
            raise Invalid("Payment exceeds the outstanding debt")
        link = w.economy.loan_source.get(n, {}).get(target, 0)
        if not starting and t.agreement != link:
            raise Invalid("The original loan is no longer outstanding.")
        t.agreement = link
        holds[n] = {"coins": units}
    elif verb == "teach":
        raise Invalid("Arrange a shared hour of instruction first.")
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
        holds[n] = {"coins": units}
    elif verb == "lend":
        if (
            q.age < 18
            or q.coins >= 12
            or units > 12
            or q.debts.get(n)
            or w.economy.defaulted.get(target, {}).get(n)
        ):
            raise Invalid("Borrower will not accept the loan")
        holds[n] = {"coins": units}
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
        holds[n] = {offer: units}
        holds[target] = {want: received}
    elif verb in {"aid", "give"}:
        t.item = item or "food"
        holds[n] = {t.item: units}
    else:
        raise Invalid("No terms for this exchange.")
    if starting:
        t.holds = holds
        if verb in {"give", "aid", "repay"}:
            t.receive(target, "obligation" if verb == "repay" else "offer")
        else:
            t.involve(target, working=False)
    elif t.holds != holds or t.participants != [target]:
        raise Invalid("The exact terms of the exchange have changed.")


def counterpart(w: World, n: str, verb: str, item: str, target: str, units: int) -> None:
    t = Task(actor=n, target=target, verb=verb, item=item, units=units)
    from . import attendance

    terms(w, t, starting=True)
    attendance.available(w, t, inviting=True)
    complete(w, t)


def complete(w: World, t: Task) -> None:
    n, target, verb, item, units = t.actor, t.target, t.verb, t.item, t.units
    p, q = w.people[n], w.people[target]
    if verb == "repay":
        repayment(w, n, target, units)
    elif verb == "hire":
        event = w.emit(
            n,
            "contract",
            f"{n} hired {target} for {item} tomorrow for {units} coins.",
            audience=[n, target],
            changes={"wage": units, "day": w.day + 1},
        )
        w.economy.contracts.append(
            Lease(
                employer=n,
                worker=target,
                task=item,
                town=p.town,
                site=p.site,
                wage=units,
                due=w.day + 1,
                source=event,
            )
        )
    elif verb == "lend":
        transfer(w, n, target, "coins", units)
        q.debts[n] = units
        w.economy.loan_due.setdefault(target, {})[n] = w.at + 7 * DAY
        event = w.emit(
            n,
            "loan",
            f"{target} borrowed {units} from {n}, due in seven days.",
            audience=[n, target],
            until=w.at + 7 * DAY,
            changes={"principal": units},
        )
        w.economy.loan_source.setdefault(target, {})[n] = event
        react(w, target, n, "aid", event)
    elif verb == "barter":
        offer, _, want = item.partition(":")
        received = t.holds[target][want]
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
        from .social import give

        give(w, n, target, t.item, units)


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
            or not together(w, c.worker, c.employer)
            or worker.town != c.town
            or worker.site != c.site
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
        try:
            begin(
                w,
                Task(
                    actor=c.worker,
                    verb="employment",
                    item=c.task,
                    target=c.employer,
                    cause=c.source,
                    agreement=c.source,
                ),
            )
        except Invalid as exc:
            lapse(w, c.worker, c.employer, c.task, c.source, str(exc))
    w.economy.contracts = pending


def hire_shift(w: World, t: Task) -> Batch | None:
    """Bind the same appointment for a resident taking control or an unattended diary."""
    c = next(
        (
            c
            for c in w.economy.contracts
            if c.worker == t.actor
            and c.task == t.item
            and c.due == w.day
            and (t.verb == "work" or (c.source == t.agreement and c.employer == t.target))
        ),
        None,
    )
    if not c:
        if t.verb == "work":
            return None
        raise Invalid("No current appointment for that shift.")
    if c.town != t.town or c.site != t.origin:
        raise Invalid("The appointment is elsewhere.")
    b = plan(w, t.actor, c.task, c.employer)
    if not b:
        raise Invalid("The worker, time or supplies were unavailable.")
    b.employer = b.payer = c.employer
    b.wage, b.authority = c.wage, c.source
    if t.batch and t.batch != b:
        raise Invalid("The proposed shift differs from the appointment.")
    t.batch = b
    t.target = c.employer
    t.verb = "employment"
    t.agreement = c.source
    appointment(w, t)
    return b


def appointment(w: World, t: Task) -> None:
    b = t.batch
    if not b or not b.employer or b.employer != t.target or t.agreement != b.authority:
        raise Invalid("No matching shift.")
    boss = w.people[b.employer]
    if (
        not boss.alive
        or boss.away
        or not together(w, t.actor, b.employer)
        or boss.town != b.town
        or boss.name in w.travel
        or boss.name in w.civic.imprisoned
    ):
        raise Invalid("The employer is no longer available.")
    if b.account != b.employer or b.worker != t.actor or t.item != b.skill:
        raise Invalid("This is not the agreed work or beneficiary.")


def finish(w: World, t: Task) -> None:
    appointment(w, t)
    b = t.batch
    if not b:
        raise Invalid("Missing paid work.")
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
