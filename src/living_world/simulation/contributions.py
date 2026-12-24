"""A member decides what to set aside after inspecting the actual household stores."""

from ..domain import rations
from ..domain.accounts import available
from ..domain.presence import ADULT, at_home, at_service, can_work
from ..domain.state import DAY, Invalid, Revisit, Stop, Task, World
from . import agenda, households, itineraries, journeys, timing, visits
from .proposals import Submit


def _offers(w: World, n: str) -> dict[str, tuple[Task, int]]:
    p = w.people[n]
    choices: dict[str, tuple[Task, int]] = {}
    grain = available(w, n, "grain")
    if grain > 40 and at_service(w, n, "market"):
        sell = Task(actor=n, verb="sell", item="grain", units=min(14, grain - 40), routine=True)
        choices["sell grain"] = sell, 40 + min(24, grain - 40)
    label = at_home(w, n)
    if not label or p.age < ADULT:
        return choices
    h = w.economy.homes[label]
    purse = households.account(w, n) or households.rent_fund(w, n)
    if not purse:
        return choices
    balance = available(w, purse, "coins")
    promised = households.pending(w, purse, "coins")
    due = h.rent if h.rent_fund == purse and h.next_rent <= w.day + 1 else 0
    short = max(0, due - balance - promised)
    count = len(households.members(w, label))
    willing = (p.traits.get("empathy", 50) + p.traits.get("loyalty", 50)) // 2
    if not w.economy.pledge.get(n):
        willing -= 20
    if h.pooled:
        supplies = available(w, purse, "food") + households.pending(w, purse, "food")
        # One meal per member in addition to the protected pantry reserve.
        gap = max(0, h.reserve + count - supplies)
        surplus = available(w, n, "food") - rations.requirement(w, n) * 2
        qty = min(surplus, gap, households.free_space(w, label))
        if qty > 0:
            choices["share food"] = (
                Task(actor=n, verb="store", item="food", units=qty, routine=True),
                willing + gap,
            )
        if not (short and n == h.tenant):
            short = max(0, due + count - balance - promised)
    # Current hunger, outstanding debts and keeping a personal reserve matter
    # even if another resident would like this member to pay.
    qty = min(short, max(0, p.coins - rations.need(w, n) - sum(p.known_debts.values())))
    if qty:
        rent = due > balance + promised and n == h.tenant
        value = p.traits.get("honesty", 50) + due if rent else willing
        choices["cover rent" if rent else "share coins"] = (
            Task(actor=n, verb="store", item="coins", units=qty, routine=True),
            value,
        )
    return choices


def _await_delivery(w: World, n: str) -> None:
    pool = households.account(w, n)
    if not pool or any(q.person == n and q.topic == "household" for q in w.revisit):
        return
    pending = [
        t
        for t in w.tasks.values()
        if t.verb == "store"
        and t.proof == pool
        and t.actor != n
        and households.account(w, t.actor) == pool
        and t.due + timing.MINUTES["store"] * 60 <= (w.day + 1) * DAY
    ]
    if not pending:
        return
    due = max(t.due for t in pending)
    event = w.emit(
        n,
        "expected contribution",
        f"{n} will look again when the deposits are due.",
        causes=[t.cause for t in pending],
        audience=[n],
        until=due,
    )
    w.revisit.append(Revisit(topic="household", person=n, actor=n, due=due, source=event))


def consider(w: World, n: str, *, arrival: int = 0, submit: Submit) -> None:
    """Make a fresh decision after travel. It can still be reasonable to keep the goods."""
    if n == w.player or not can_work(w, n) or n in w.suspended:
        return
    p = w.people[n]
    options = _offers(w, n)
    if p.age >= ADULT:
        _await_delivery(w, n)
    if not options:
        if arrival:
            w.emit(
                n,
                "household review",
                f"{n} found no contribution to make here.",
                audience=[n],
                causes=[arrival],
            )
        return
    keep = p.traits.get("independence", 50) // 2 + 8 * p.hunger + 6 * p.thirst
    scores = {"keep supplies": keep}
    calendar = agenda.Agenda(w, n)
    reasons = []
    sources: set[int] = set()
    for key, (t, value) in options.items():
        stop = Stop(destination="site:" + p.site, seconds=timing.MINUTES[t.verb] * 60, effort=1)
        try:
            future = itineraries.estimate(w, n, [stop], due=(w.day + 1) * DAY)
        except Invalid:
            continue
        loss = calendar.displaced(future)
        sources.update(loss.sources)
        if t.item == "coins":
            value -= max(0, rations.requirement(w, n) * 2 + t.units - p.coins) * 8
        scores[key] = value - loss.value
        if loss.forgone:
            reasons.append(f"To {key} might mean missing {' and '.join(loss.forgone)}.")
    if len(scores) == 1:
        w.emit(
            n,
            "household review",
            f"{n} lacked time for a contribution.",
            audience=[n],
            causes=[arrival],
        )
        return
    choice = max(scores, key=scores.__getitem__)
    source = w.emit(
        n,
        "household plan",
        " ".join([f"{n} chose to {choice}.", *reasons]),
        audience=[],
        causes=[arrival, *sorted(sources)],
        choice=choice,
        changes=scores,
    )
    if choice in options:
        task = options[choice][0]
        task.cause = task.decision = source
        try:
            submit(w, task)
        except Invalid as exc:
            w.emit(n, "obstacle", str(exc), audience=[n], causes=[source])


def weekly(w: World, *, submit: Submit) -> None:
    """A known obligation can motivate going home without revealing the balance there."""
    for n in w.living():
        p = w.people[n]
        if n == w.player or n in w.suspended or n in w.civic.imprisoned:
            continue
        if not can_work(w, n):
            if n in w.tasks and at_home(w, n) and p.age >= ADULT:
                visits.defer(w, n, "household")
            continue
        home = w.economy.homes.get(p.home)
        if home and not at_home(w, n) and home.tenant == n and home.next_rent <= w.day + 1 and p.coins:
            stop = Stop(
                destination="home:" + p.home,
                review="household",
                seconds=timing.MINUTES["store"] * 60,
                effort=1,
            )
            why = journeys.consider(
                w,
                n,
                "check the rent deposit",
                [stop],
                value=p.traits.get("honesty", 50) + home.rent,
                alternatives=8 * p.hunger + 6 * p.thirst,
                reason=f"Rent is due on {p.home}.",
                due=(w.day + 1) * DAY,
                submit=submit,
            )
            if not why:
                continue
        consider(w, n, submit=submit)
