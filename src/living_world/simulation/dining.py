"""An available meal needs the diner's time and particular, reachable portions."""

from ..domain import rations
from ..domain.accounts import available, consume, increase
from ..domain.presence import can_address, present
from ..domain.state import DAY, Invalid, Task, World
from . import access, attendance, households, needs, relationships, support, timing
from .proposals import Submit

MEALS = {"eat", "feed"}
DURATION = timing.MINUTES["eat"] * 60


def ready(w: World, n: str, *, before: int = 0) -> bool:
    return (
        w.manages_needs(n)
        and attendance.free_until(w, n, (w.day + 1) * DAY) >= w.at + before + DURATION
        and n not in w.tasks
        and n not in w.suspended
        and n not in w.journeys
        and n not in w.civic.imprisoned
        and present(w, n, w.people[n].town)
        and rations.remaining(w, n) > 0
    )


def shares(w: World, names: list[str]) -> dict[str, int]:
    # A partial seating order cannot preempt the rest of the table.
    labels = {households.table(w, n) for n in names}
    labels.discard("")
    offered = households.meal_shares(
        w, {n: rations.need(w, n) for n, p in w.people.items() if p.home in labels and ready(w, n)}
    )
    selected = set(names)
    return {k: qty for k, qty in offered.items() if k in selected}


def entitlement(w: World, n: str) -> int:
    """A single order competes on the same terms as a sitting with others."""
    label = households.table(w, n)
    if not label:
        return 0
    requests = {k: rations.need(w, k) for k in households.members(w, label) if k == n or ready(w, k)}
    return households.meal_shares(w, requests).get(n, 0)


def available_meal(w: World, n: str) -> int:
    """A diner can budget for a share without seeing anyone else's inventory."""
    return available(w, n, "food") + households.prospect(w, n)


def bind(w: World, t: Task) -> None:
    n = t.diner
    if not n or n not in w.people or t.holds or t.proof:
        raise Invalid("Select a meal here, without a prior reservation.")
    if t.verb == "feed":
        t.assist()
        verify_help(w, t)
    owned = min(available(w, n, "food"), t.units)
    t.holds = {n: {"food": owned}} if owned else {}
    left = t.units - owned
    if left and (share := min(left, entitlement(w, n))):
        t.proof = households.account(w, n)
        t.holds[t.proof] = {"food": share}
        left -= share
    if left:
        if n == t.actor or available(w, t.actor, "food") < left:
            raise Invalid("You do not have that much food available here.")
        t.holds[t.actor] = {"food": left}
    validate(w, t)


def verify_help(w: World, t: Task) -> None:
    n, k = t.actor, t.target
    if (
        not can_address(w, n, k)
        or not needs.assisted(w, k)
        or not w.manages_needs(k)
        or w.people[n].age < 12
        or needs.assisted(w, n)
        or not support.supervisor(w, n, k)
        and n not in support.household(w, k)
    ):
        raise Invalid("Only a present, able carer can help a person who needs feeding.")
    if t.routine and n == w.player:
        raise Invalid("Choose whether to help with this meal.")


def validate(w: World, t: Task) -> None:
    n = t.diner
    if (
        n not in w.people
        or t.item not in {"", "food"}
        or t.units <= 0
        or w.economy.eaten.get(n, 0) + t.units > 4
    ):
        raise Invalid("Choose one to four portions of food in a day.")
    if t.verb == "feed":
        verify_help(w, t)
    elif needs.assisted(w, n):
        raise Invalid("You need someone to help you eat.")
    if (t.routine or t.verb == "feed") and (
        not w.manages_needs(n) or rations.remaining(w, n) < t.units
    ):
        raise Invalid("That meal is no longer requested.")
    if not t.valid_serving():
        raise Invalid("That serving does not match the requested meal.")
    if t.proof and (
        t.proof != households.account(w, n)
        or (t.paused(w) and t.holds[t.proof]["food"] > entitlement(w, n))
    ):
        raise Invalid("The same share is no longer available at this table.")
    if any(available(w, k, "food") < goods["food"] for k, goods in t.holds.items()):
        raise Invalid("The portions reserved for this meal are unavailable.")


def eat(w: World, t: Task) -> None:
    t.require_completion(w)
    if not t.meal_time():
        raise Invalid("Allow the full meal interval.")
    n = t.diner
    b = access.book(w, n)
    portions = [consume(w, owner, "food", goods["food"]) for owner, goods in t.holds.items()]
    used = {source for flow in portions if flow for row in flow.dates.values() for source in row}
    shared = t.holds.get(t.proof, {}).get("food", 0)
    if shared:
        b.pantry += shared
        w.economy.homes[w.people[n].home].served = w.people[n].claim_order
    increase(w.economy.eaten, n, t.units)
    helped = n != t.actor
    gift = t.holds.get(t.actor, {}).get("food", 0) if helped else 0
    text = f"{n} ate {t.units} " + ("portion" if t.units == 1 else "portions")
    if helped:
        text += f" with help from {t.actor}"
    event = w.emit(
        t.actor,
        "meal",
        text + ".",
        beneficiary=n,
        audience=[t.actor, n],
        counterparty=n if helped else "",
        changes={"food": -t.units, "pantry": shared, "from helper": gift},
        movement=w.assistance(t.actor, n, "food", gift) if gift else None,
        causes=[receipt for receipt in b.requests if receipt in used],
        stock=portions,
    )
    if gift:
        access.donated(w, t.actor, n, gift)
    if helped:
        relationships.react(w, n, t.actor, "care", event)
        w.economy.aid_source[n] = event
    if helped and (c := access.active(w, n)) and c.carer == t.actor:
        access.report(w, c, event)
    b.requests.append(event)
    needs.intake(w, n, "food", t.actor, event)


def assist(w: World, n: str, meal: int, *, submit: Submit) -> None:
    """An offer of time, possibly including portions from the helper's own stores."""
    b = access.book(w, n)
    p = w.people[n]
    urgent = bool(p.hunger or p.danger_since >= 0)
    if not urgent and any(x.item == "food" for x in attendance.expected(w, n).values()):
        return
    needed = rations.remaining(w, n)
    for k in support.household(w, n):
        if not support.available(w, k, n, DURATION):
            continue
        extra = min(needed - meal, available(w, k, "food"))
        if not meal + extra:
            continue
        decision = support.decide(
            w,
            k,
            n,
            "meal assistance",
            "help with a meal",
            seconds=DURATION,
            food=extra,
            urgent=urgent,
            needed=needed,
            causes=(p.care_root, p.danger_event, *b.requests),
        )
        if decision:
            submit(
                w,
                Task(
                    actor=k,
                    verb="feed",
                    item="food",
                    units=meal + extra,
                    target=n,
                    cause=decision,
                    decision=decision,
                    routine=True,
                ),
            )
            if k in w.tasks:
                return
    nearby = support.household(w, n)
    if "no feeding help" not in b.limits:
        b.limits.append("no feeding help")
        w.emit(
            n,
            "feeding needed",
            f"{n} needs someone to help with a meal.",
            until=(w.day + 1) * DAY,
            audience=[n, *nearby],
            urgent=w.player in nearby,
        )


def seat(w: World, names: list[str], *, submit: Submit) -> None:
    """Serve those needing assistance before carers commit to their own meals."""
    if DAY - w.at % DAY < DURATION:
        return
    offered = shares(w, names)
    queue = [*offered, *(k for k in names if k not in offered)]
    for n in sorted(queue, key=lambda k: not needs.assisted(w, k)):
        if not ready(w, n):
            continue
        qty = min(rations.remaining(w, n), available(w, n, "food") + offered.get(n, 0))
        if needs.assisted(w, n):
            assist(w, n, qty, submit=submit)
            continue
        if qty:
            submit(w, Task(actor=n, verb="eat", item="food", units=qty, routine=True))
