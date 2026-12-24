"""An available meal needs the diner's time and particular, reachable portions."""

from ..domain.accounts import available, consume, increase
from ..domain.presence import present
from ..domain.state import DAY, Invalid, Task, World
from . import access, attendance, households, needs, timing
from .proposals import Submit


def ready(w: World, n: str, *, before: int = 0) -> bool:
    return (
        w.manages_needs(n)
        and attendance.free_until(w, n, (w.day + 1) * DAY) >= w.at + before + timing.MINUTES["eat"] * 60
        and n not in w.tasks
        and n not in w.suspended
        and n not in w.journeys
        and n not in w.civic.imprisoned
        and present(w, n, w.people[n].town)
        and needs.remaining(w, n) > 0
    )


def shares(w: World, names: list[str]) -> dict[str, int]:
    # A partial seating order cannot preempt the rest of the table.
    labels = {households.table(w, n) for n in names}
    labels.discard("")
    offered = households.meal_shares(
        w, {n: needs.need(w, n) for n, p in w.people.items() if p.home in labels and ready(w, n)}
    )
    selected = set(names)
    return {k: qty for k, qty in offered.items() if k in selected}


def entitlement(w: World, n: str) -> int:
    """A single order competes on the same terms as a sitting with others."""
    label = households.table(w, n)
    if not label:
        return 0
    requests = {k: needs.need(w, k) for k in households.members(w, label) if k == n or ready(w, k)}
    return households.meal_shares(w, requests).get(n, 0)


def available_meal(w: World, n: str) -> int:
    """A diner can budget for a share without seeing anyone else's inventory."""
    return available(w, n, "food") + households.prospect(w, n)


def bind(w: World, t: Task) -> None:
    n = t.actor
    if t.holds or t.proof:
        raise Invalid("Select a meal here, without a prior reservation.")
    owned = min(available(w, n, "food"), t.units)
    t.holds = {n: {"food": owned}} if owned else {}
    if rest := t.units - owned:
        if rest > entitlement(w, n):
            raise Invalid("You do not have that much food available here.")
        t.proof = households.account(w, n)
        t.holds[t.proof] = {"food": rest}
    validate(w, t)


def validate(w: World, t: Task) -> None:
    n = t.actor
    if (
        t.item not in {"", "food"}
        or t.target
        or t.units <= 0
        or w.economy.eaten.get(n, 0) + t.units > 4
    ):
        raise Invalid("Choose one to four portions of food in a day.")
    if t.routine and (not w.manages_needs(n) or needs.remaining(w, n) < t.units):
        raise Invalid("That meal is no longer requested.")
    if not t.valid_serving():
        raise Invalid("That serving does not match the requested meal.")
    if t.proof and (
        t.proof != households.account(w, n)
        or (w.suspended.get(n) is t and t.holds[t.proof]["food"] > entitlement(w, n))
    ):
        raise Invalid("The same share is no longer available at this table.")
    if any(available(w, k, "food") < goods["food"] for k, goods in t.holds.items()):
        raise Invalid("The portions reserved for this meal are unavailable.")


def eat(w: World, t: Task) -> None:
    t.require_completion(w)
    n = t.actor
    b = access.book(w, n)
    for owner, goods in t.holds.items():
        consume(w, owner, "food", goods["food"])
    shared = t.holds.get(t.proof, {}).get("food", 0)
    if shared:
        b.pantry += shared
        w.economy.homes[w.people[n].home].served = w.people[n].claim_order
    increase(w.economy.eaten, n, t.units)
    event = w.emit(
        n,
        "meal",
        f"{n} ate {t.units} " + ("portion." if t.units == 1 else "portions."),
        changes={"food": -t.units, "pantry": shared},
        causes=list(b.requests),
    )
    b.requests.append(event)


def seat(w: World, names: list[str], *, submit: Submit) -> None:
    """A late arrival still needs the full eating interval before the cutoff."""
    if DAY - w.at % DAY < timing.MINUTES["eat"] * 60:
        return
    offered = shares(w, names)
    # The last serving in a partial round determines who is first next time.
    for n in [*offered, *(k for k in names if k not in offered)]:
        if not ready(w, n):
            continue
        qty = min(needs.remaining(w, n), available(w, n, "food") + offered.get(n, 0))
        if qty:
            submit(w, Task(actor=n, verb="eat", item="food", units=qty, routine=True))
