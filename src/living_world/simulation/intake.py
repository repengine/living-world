"""Personal intake and time left to act. A known route is no promise of stock."""

from ..domain import lots, rations
from ..domain.presence import at_service, can_work, present
from ..domain.state import DAY, H, Invalid, Stop, World, timestamp
from . import attendance, dining, directions, exchange, itineraries, needs, parties, sources, timing


def remaining(w: World, n: str) -> tuple[int, int]:
    """Intended rations may differ from what a person needs for the day."""
    return (
        max(0, rations.requirement(w, n) - w.economy.eaten.get(n, 0)),
        int(not w.economy.drink_credit.get(n)),
    )


def freshness(w: World, n: str) -> list[str]:
    """Only the batches still in this person's hands, excluding reserved inputs."""
    return [
        f"Use {qty} {item} before {timestamp(due * DAY)}."
        for item, dates in sorted(w.economy.dates.get(n, {}).items())
        for due, qty in sorted(lots.quantities(dates).items())
    ]


def report(w: World, n: str) -> str:
    e = w.economy
    ate = e.eaten.get(n, 0)
    drank = e.drink_credit.get(n, 0)
    lines = [
        f"You have eaten {ate} of today's {rations.requirement(w, n)} portions.",
        "You have had water today." if drank else "You have yet to drink today.",
    ]
    last = e.exposures.get(n)
    if last:
        drink = "had water" if last.drank else "went without water"
        unit = "portion" if last.eaten == 1 else "portions"
        lines.append(f"Yesterday you ate {last.eaten} {unit} and {drink}.")
        if last.harm:
            lines.append(f"That shortage cost you {last.harm} health.")
    if lost := e.impairment.get(n):
        lines.append(f"You still need to recover {lost} health from shortages.")
    return " ".join(lines)


def _errand(w: World, n: str, service: str, follow: int) -> int:
    """Include the time to use a purchase. Return zero when no complete trip is known."""
    left = DAY - w.at % DAY
    if not can_work(w, n) or left < H + follow:
        return 0
    if at_service(w, n, service):
        return H + follow
    try:
        trip = itineraries.estimate(
            w, n, [timing.labor(service, 1)], preview=True, due=(w.day + 1) * DAY - follow
        )
    except Invalid:
        return 0
    return trip.duration + follow


def remedies(w: World, n: str) -> list[str]:
    """Only known or locally visible possibilities. Supply can change before arrival."""
    p = w.people[n]
    if n in w.tasks or n in w.civic.imprisoned or not present(w, n, p.town):
        return []
    left = DAY - w.at % DAY
    food, drink = remaining(w, n)
    eating = timing.MINUTES["eat"] * 60
    drinking = timing.MINUTES["drink"] * 60
    advice = []
    if drink:
        if sources.stored(w, n):
            if left >= drinking:
                advice.append("Use ‘drink’ now. Allow one minute.")
        elif visit := _errand(w, n, "water", 0):
            local = at_service(w, n, "water")
            if not local or sources.available(w, p.town):
                serve = "fetch water" if local else "travel for fetch water"
                advice.append(
                    f"Try ‘{serve}’ to drink there. Allow {(visit + 59) // 60} minutes if water is available."
                )
            duration = visit + drinking
            if left >= duration and (not local or not sources.restriction(w, n, n, False, 1, 0)):
                request = "carry water" if local else "travel for carry water"
                advice.append(
                    f"Try ‘{request}’ and then ‘drink’. Allow {(duration + 59) // 60} minutes if water is available."
                )
    if food and left >= eating and needs.assisted(w, n):
        advice.append(
            "You need someone to help with a meal. Allow fifteen minutes and authorize meals and water to accept help."
        )
    elif food and left >= eating:
        held = min(dining.available_meal(w, n), food)
        if held:
            advice.append(
                f"Use ‘eat {held}’ with the food available here. Allow {eating // 60} minutes."
            )
        elif p.coins and (duration := _errand(w, n, "market", eating)):
            local = at_service(w, n, "market")
            units = exchange.quote(w, n, "food", food, True).amount if local else food
            if units:
                request = ("buy" if local else "travel for buy") + f" {units} food"
                advice.append(
                    f"Try ‘{request}’ and eat what you receive. Allow {(duration + 59) // 60} minutes if you can buy it."
                )
        if missing := rations.need(w, n) - dining.entitlement(w, n):
            advice.extend(table(w, n, missing))
    return advice


def escort(w: World, n: str, ward: str) -> str:
    if not parties.can_accompany(w, n, ward) or at_service(w, n, "market"):
        return ""
    by = (w.day + 1) * DAY - attendance.HANDOFF - dining.DURATION
    if by <= w.at:
        return ""
    try:
        trip = itineraries.estimate(
            w, n, [Stop(destination="market")], preview=True, due=by, companions=(ward,)
        )
    except Invalid:
        return ""
    return f"accompany {ward} to {trip.site}"


def table(w: World, n: str, missing: int) -> list[str]:
    """A local stock observation can rule out a visit. A distant one is uncertain."""
    local = at_service(w, n, "market")
    if missing <= 0 or local and not w.economy.stock[w.people[n].town + " market"].get("food"):
        return []
    duration = attendance.HANDOFF + dining.DURATION
    if duration > DAY - w.at % DAY:
        return []
    if not local:
        try:
            duration += itineraries.estimate(
                w, n, [Stop(destination="market")], preview=True, due=(w.day + 1) * DAY - duration
            ).duration
        except Invalid:
            return []
    request = ("" if local else "travel for ") + f"claim {missing} food"
    return [
        f"Ask for relief with ‘{request}’. If approved, allow {(duration + 59) // 60} minutes to reach the stalls, collect and eat it."
    ]


def reminder(w: World, n: str) -> str:
    food, drink = remaining(w, n)
    if not (food or drink):
        return ""
    text = []
    if food:
        text.append(f"{food} more portion" + ("s" if food != 1 else ""))
    if drink:
        text.append("water")
    warning = "Before midnight you still need " + " and ".join(text) + "."
    if (food and w.people[n].hunger) or (drink and w.people[n].thirst):
        warning += " Going without again risks serious harm or death."
    options = remedies(w, n)
    if options:
        return " ".join([warning, *options])
    if n in w.tasks:
        return warning + " Check your supplies when free or interrupt your activity."
    return warning + " You may need help. A delivery only helps if you have time to receive and use it."


def warn(w: World, n: str) -> None:
    """One private opportunity to interrupt a long wait. New evidence stays in the notebook."""
    if w.warned_intake == w.day:
        return
    earliest = timing.MEALS[0] if not w.manages_needs(n) else timing.MEALS[-2]
    if w.at % DAY < earliest * H or not any(remaining(w, n)):
        return
    if w.manages_needs(n) and not rations.need(w, n) and w.economy.drink_credit.get(n):
        return
    if t := w.tasks.get(n):
        if t.verb in {"fetch", "drink", "eat", "claim", "buy", "provision", "redeem", "swap", "carry"}:
            return
    directions.learn(w, n)
    w.emit(n, "intake warning", reminder(w, n), audience=[n], urgent=True, until=(w.day + 1) * DAY)
    w.warned_intake = w.day
