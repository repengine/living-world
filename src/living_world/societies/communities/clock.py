"""Move to the first physical, social or personal boundary, independent of wall time."""

from __future__ import annotations

from . import appeals, economy, kin, plans, politics, social
from .decisions import Ask, disabled
from .state import DAY, H, Invalid, Task, World, draw


def travel(w: World, n: str, town: str) -> None:
    p = w.people[n]
    if n in w.travel or town not in w.towns or town == p.town or w.blocked.get("road", 0) > w.day:
        raise Invalid("Choose a reachable destination across the pass.")
    if not p.alive or p.away or n in w.civic.imprisoned:
        raise Invalid("You cannot travel now.")
    hours = 6 + int(w.weather[p.town] in {"rain", "storm", "frost"}) * 2
    w.travel[n] = w.at + hours * H
    w.destinations[n] = town
    w.emit(n, "journey", f"{n} leaves for {town}. The road will take {hours} hours.", until=w.travel[n])


def deliver(w: World, t: Task) -> None:
    n = t.actor
    p = w.people[n]
    if not p.alive or n in w.travel or (p.away and t.verb != "return"):
        raise Invalid("This action cannot be completed here.")
    if n in w.civic.imprisoned and t.verb not in {"resist", "yield", "petition"}:
        raise Invalid("You are still in custody.")
    if t.verb == "move":
        p.site = t.item
        w.emit(n, "arrived", f"{n} reaches the {t.item}.")
    elif t.verb == "rest":
        before = p.health
        p.health = min(100, p.health + min(t.units, 3))
        w.emit(n, "rest", f"{n} rests for {t.units} hours.", changes={"health": p.health - before})
    elif t.verb == "record":
        p.record = (p.record + [t.item])[-40:]
        w.emit(n, "written", f"{n} wrote “{t.item}” in a personal notebook.")
    else:
        for fn in (appeals.act, politics.perform, economy.perform, social.perform):
            if fn(w, n, t.verb, t.item, t.target, t.units):
                return
        raise Invalid("That method needs clarification.")


def _arrival(w: World, n: str) -> None:
    p = w.people[n]
    del w.travel[n]
    dest = w.destinations.pop(n)
    if w.blocked.get("road", 0) > w.day:
        w.emit(n, "delay", f"The road to {dest} is blocked. {n} returns to {p.town}.", urgent=True)
        return
    p.town = dest
    p.site = "Square"
    w.emit(n, "arrived", f"{n} reaches {dest}.", public=True)


def _execute(w: World, t: Task) -> None:
    w.cause = t.cause
    try:
        deliver(w, t)
    except Invalid as exc:
        w.emit(t.actor, "blocked", f"{t.verb} could not go ahead. {exc}", urgent=True)
    finally:
        w.cause = 0


def _situation(w: World) -> None:
    """Notice developing local problems, without exposing household stores or private motives."""
    if not w.player:
        return
    n = w.player
    p = w.people[n]
    if not p.alive or p.away or n in w.travel:
        return
    t = p.town
    stores = w.economy.stock[t + " market"]
    topics = {
        "water": w.economy.land[t].resources["water"].stock
        < w.economy.land[t].resources["water"].limit // 4,
        "food": stores.get("food", 0) < 15,
        "road": w.blocked.get("road", 0) > w.day,
        "parts": stores.get("parts", 0) < 1,
        "fuel": stores.get("fuel", 0) < 2,
    }
    for item, scarce in topics.items():
        k = "notice:" + t + ":" + item
        if not scarce:
            w.signatures.pop(k, None)
        elif k not in w.signatures:
            w.signatures[k] = str(w.day)
            text = (
                "Carters turn back from the road to the pass."
                if item == "road"
                else f"The market stall for {item} is almost bare. The next delivery could take days."
            )
            if item == "water":
                text = "The spring is below a quarter. Workshops and fields compete with households for drinking water."
            w.emit(n, "shortage", text, until=w.at + DAY, urgent=item == "water")


def _day(w: World, ask: Ask) -> None:
    for t in w.towns:
        roll = draw(w, "weather:" + t, 100)
        weather = "fair"
        if roll <= 7:
            weather = "storm"
        elif roll <= 45:
            weather = {"spring": "rain", "summer": "dry", "autumn": "rain", "winter": "frost"}[w.season]
        w.weather[t] = weather
        if weather == "storm" and draw(w, "washout:" + t, 15) == 1 and len(w.towns) > 1:
            w.blocked["road"] = max(w.day + 2, w.blocked.get("road", 0))
            w.emit(
                "",
                "washout",
                "Water has carried part of the road away at the ford.",
                town=t,
                public=True,
                until=(w.day + 2) * DAY,
            )
    for p in w.people.values():
        if p.alive:
            p.labor = 0 if p.name in w.civic.imprisoned else 8
    kin.daily(w)
    for order in list(w.orders):
        if order.due <= w.at:
            w.orders.remove(order)
            if w.player and w.people[w.player].alive:
                _execute(w, order)
    economy.daily(w)
    plans.market_review(w, ask)
    social.daily(w)
    appeals.request_help(w)
    politics.daily(w)
    for n in w.living():
        p = w.people[n]
        if (
            p.focus is None
            or p.focus.next_review <= w.day
            or w.edition == "E2"
            and p.hunger >= 5
            and w.day > p.focus.reviewed + 1
            or p.arrears >= 15
            and p.focus.reviewed + 7 < w.day
        ):
            plans.review(w, n, ask)
    _situation(w)
    if w.player:
        for agreement in w.society.offers:
            if (
                agreement.accepted
                and agreement.due == w.day
                and w.player in (agreement.actor, agreement.target)
                and w.player not in agreement.contributions
                and (agreement.kind == "project" or agreement.actor == w.player)
            ):
                w.emit(
                    w.player,
                    "due",
                    f"Today is the last day to keep your {agreement.kind} agreement with {agreement.target if w.player == agreement.actor else agreement.actor}.",
                    urgent=True,
                    until=(w.day + 1) * DAY,
                    causes=[agreement.accepted],
                )


def advance(w: World, until: int, ask: Ask = disabled) -> None:
    if until <= w.at:
        raise Invalid("Time must advance.")
    if w.ended or w.player and not w.people[w.player].alive:
        raise Invalid("Choose how this story continues.")
    while w.at < until and not w.stopping:
        midnight = (w.day + 1) * DAY
        c = w.civic
        at = min(
            [
                until,
                midnight,
                *w.travel.values(),
                *(a.due for a in w.tasks.values()),
                *(o.due for o in c.orders),
                *(a.due for a in w.appeals.values()),
                *(o.due for o in w.orders),
                *([c.army.due] if c.army else []),
            ]
        )
        if at <= w.at:
            raise Invalid("Event did not advance the clock.")
        w.at = at
        for n in sorted(w.travel.copy()):
            if w.travel[n] == at:
                _arrival(w, n)
        for n in sorted(w.tasks.copy()):
            if w.tasks[n].due == at:
                _execute(w, w.tasks.pop(n))
        for o in list(w.orders):
            if o.due == at:
                w.orders.remove(o)
                _execute(w, o)
        for a in list(w.appeals.values()):
            if a.due == at:
                appeals.settle(w, a)
        for case in list(c.orders):
            if case.due == at:
                politics.hearing(w, case)
        if c.army and c.army.due == at:
            politics.combat(w, c.army)
        if at == midnight:
            _day(w, ask)
        if w.player and not w.people[w.player].alive:
            break
    if w.stopping and until > w.at:
        w.waiting = until


def block(w: World, what: str, days: int) -> None:
    if what not in {"outside", "road", "parts", "flour", "harvest", "fuel"} or days <= 0:
        raise Invalid("Choose a route, commodity or harvest and a positive duration.")
    w.blocked[what] = w.day + days
    w.emit("", "control", f"The {what} interruption will last {days} days.", audience=[])
