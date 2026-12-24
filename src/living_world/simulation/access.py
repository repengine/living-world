"""Observed access to food and the outcomes of care, independent of purchasing policy."""

from ..domain import rations
from ..domain.presence import ADULT, at_service, can_address, can_work, together
from ..domain.resources import Access, MarketVisit
from ..domain.state import DAY, CarePlan, Invalid, MealReport, World


def observe_stall(w: World, n: str, record: Access) -> None:
    if (
        record.market is None
        and n not in w.tasks
        and n not in w.civic.imprisoned
        and at_service(w, n, "market")
    ):
        p = w.people[n]
        e = w.economy
        record.market = MarketVisit(
            town=p.town,
            site=p.site,
            at=w.at,
            price=e.markets[p.town].prices["food"],
            stock=e.stock[p.town + " market"]["food"],
            funds=p.coins,
            private=p.inventory.get("food", 0),
            consumed=e.eaten.get(n, 0),
        )


def ledger(w: World, n: str) -> Access:
    return Access(
        funds=w.people[n].coins,
        willing=w.manages_needs(n),
        able=can_work(w, n),
    )


def book(w: World, n: str) -> Access:
    access = w.economy.access
    if n not in access:
        access[n] = ledger(w, n)
    observe_stall(w, n, access[n])
    return access[n]


def active(w: World, ward: str, *, closing: bool = False) -> CarePlan | None:
    """Only the relevant day can authorize, credit or settle work.

    At midnight the clock finishes deliveries before closing the previous day.
    A ward can also spend that whole boundary away, with no observed result.
    """
    c = w.care_plans.get(ward)
    ending = closing or (w.at > 0 and w.at % DAY == 0 and w.economy.last_day < w.day)
    if c and not c.settled and c.day == w.day - int(ending):
        return c
    return None


def duty(w: World, n: str, ward: str) -> bool:
    """A guardian can still owe care while absent or occupied."""
    q = w.people.get(ward)
    return bool(q and n in w.people and q.age < ADULT and n == q.guardian)


def responsible(w: World, n: str, ward: str) -> bool:
    return (
        duty(w, n, ward)
        and together(w, n, ward)
        and n not in w.civic.imprisoned
        and ward not in w.civic.imprisoned
    )


def require_care(w: World, n: str, ward: str, agreement: int) -> None:
    """Check the authority for a proposal or handoff at the actual meeting."""
    if not responsible(w, n, ward):
        raise Invalid("Choose a dependent in your care here.")
    if agreement:
        c = active(w, ward)
        if not c or c.carer != n or c.decision != agreement:
            raise Invalid("That care arrangement has ended.")


def contact(w: World, c: CarePlan) -> bool:
    return responsible(w, c.carer, c.ward) and can_address(w, c.ward, c.carer)


def report(w: World, c: CarePlan, source: int) -> None:
    """Keep a snapshot. Later changes to the ward's stores cannot rewrite it."""
    c.report = MealReport(
        source=source,
        at=w.at,
        hunger=w.people[c.ward].hunger,
        missing=c.missed if c.settled else rations.need(w, c.ward),
        received=c.delivered,
        consumed=c.eaten if c.settled else w.economy.eaten.get(c.ward, 0),
    )


def check_in(w: World, c: CarePlan, *, cause: int = 0) -> int:
    """A fresh conversation can supersede an errand or reveal only partial help."""
    if active(w, c.ward) is not c or not contact(w, c):
        return 0
    n = c.ward
    short = rations.need(w, n)
    consumed = w.economy.eaten.get(n, 0)
    old = c.report
    if old and (old.missing, old.received, old.consumed) == (short, c.delivered, consumed):
        return old.source
    src = w.emit(
        n,
        "meal update",
        f"{n} has eaten {consumed} portions and still needs to obtain {short}.",
        audience=[n, c.carer],
        channel="report",
        causes=[cause, c.source, c.delivery, old.source if old else 0, *book(w, n).requests],
        changes={"eaten": consumed, "missing": short},
        urgent=c.carer == w.player and short > 0,
    )
    report(w, c, src)
    return src


def donated(w: World, giver: str, ward: str, units: int) -> None:
    """Record who spent their own stores, whether offered or served directly."""
    b = book(w, ward)
    if responsible(w, giver, ward):
        b.guardian += units
    else:
        b.given += units


def credit(w: World, ward: str, units: int, source: int, donor: str) -> None:
    if c := active(w, ward):
        c.delivery = source
        c.delivered += units
        if donor == c.carer and contact(w, c):
            c.obstacle = ""
            report(w, c, source)
        w.economy.aid_source[ward] = source


def settle(w: World, ward: str, consumed: int, missed: int, book: Access) -> None:
    c = active(w, ward, closing=True)
    if not c:
        return
    c.eaten, c.missed = consumed, missed
    hears = contact(w, c)
    c.settled = w.emit(
        ward,
        "dependent meal",
        f"{ward} ate {consumed} portions and missed {missed}.",
        causes=[c.source, c.decision, c.delivery, *book.requests],
        audience=[ward, c.carer] if hears else [ward],
        changes={"eaten": consumed, "missed": missed, "delivered": c.delivered},
    )
    book.requests.append(c.settled)
    if hears:
        report(w, c, c.settled)
        p = w.people[c.carer]
        if missed and p.focus:
            p.focus.next_review = w.day
