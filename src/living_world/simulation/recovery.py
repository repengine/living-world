"""Physical recovery during actual time asleep and the choice to make time for it."""

from __future__ import annotations

from ..domain import rations
from ..domain.accounts import increase
from ..domain.recovery import Recovery, SleepSearch
from ..domain.state import DAY, H, Invalid, Task, World
from . import accommodation, attendance, refuge, shelter, sources, timing
from .proposals import Submit


def hazards(w: World, n: str) -> tuple[bool, bool]:
    p = w.people[n]
    sky = w.weather[p.town]
    exposed = sky in {"storm", "rain", "frost"} and not shelter.protected(w, n)
    cold = sky == "frost" and not p.clothing.condition
    return exposed, cold


def elapse(w: World, seconds: int) -> None:
    """Use conditions during the interval, before arrivals, weather or a repair can change them."""
    claims: dict[str, list[str]] = {}
    for n, p in w.people.items():
        if p.away or not p.alive:
            continue
        r = p.recovery
        r.observed += seconds
        sky = w.weather[p.town]
        if n in w.travel or sky == "storm" or p.age < 3:
            r.rough += seconds
        exposed, cold = hazards(w, n)
        if exposed:
            r.outdoors += seconds
            if (home := accommodation.here(w, n)) and (roof := w.economy.assets.get(home + " roof")):
                r.roof = roof.source
        if cold:
            r.freezing += seconds
            r.garment = p.clothing.warning
        if sky in {"rain", "storm", "frost"}:
            r.dry = not exposed
        elif (w.at + seconds) % DAY == 0:
            r.dry = shelter.protected(w, n)
        else:
            r.dry = None
        task = w.tasks.get(n)
        if not task or not task.rest:
            continue
        before = r.earned()
        r.asleep += seconds
        if n not in w.civic.imprisoned and not accommodation.bed(w, n, claims):
            r.without_bed += seconds
            restless = sky in {"storm", "rain", "frost"}
        else:
            restless = False
        if exposed or cold or restless:
            r.disturbed += seconds
        elif p.sick_until > w.day or p.danger_since >= 0:
            r.sick += seconds
        # A rest cannot erase a deprivation injury or replace treatment.
        gain = min(r.earned() - before, max(0, 100 - w.economy.impairment.get(n, 0) - p.health))
        p.health += gain
        r.restored += gain
        task.rest.healing += gain
        task.rest.seconds += seconds


def complete(w: World, t: Task) -> None:
    t.require_completion(w)
    n = t.actor
    if not t.rest:
        raise Invalid("Rest needs a recorded interval.")
    unit = "hour" if t.units == 1 else "hours"
    w.emit(
        n,
        "rest",
        f"{n} finished {t.units} {unit} of rest.",
        changes=t.rest.record(),
        audience=[n],
    )


def settle(w: World) -> None:
    """Carry unpaid sleep into the next day. Resting longer can reduce an earlier deficit."""
    for n, p in w.people.items():
        if not p.alive:
            continue
        history = p.recovery
        debt = history.short()
        penalty = min(p.labor, 4, debt // (2 * H))
        previous = w.economy.exposures.get(n)
        if previous and previous.day == w.day and previous.rest:
            previous.sleep_loss = penalty
        source = history.source
        if penalty:
            p.labor -= penalty
            increase(w.economy.work_lost, n, penalty)
        if penalty != history.loss:
            if penalty:
                unit = "hour" if penalty == 1 else "hours"
                text = f"{n} lost {penalty} working {unit} to lack of sleep."
            elif debt:
                text = f"{n} still needs more sleep."
            else:
                text = f"{n} is rested again."
            source = w.emit(
                n,
                "fatigue",
                text,
                audience=[n],
                causes=[history.source],
                changes={"sleep": history.asleep, "disturbed": history.disturbed, "hours": -penalty},
            )
        p.recovery = Recovery(debt=debt, loss=penalty, source=source)


def describe(w: World, n: str) -> str:
    r = w.people[n].recovery
    left = DAY - w.at % DAY
    still = r.short(left)
    hours = (still + H - 1) // H
    lines = [f"You slept {r.asleep // 60} minutes today."]
    if r.loss:
        unit = "hour" if r.loss == 1 else "hours"
        lines.append(f"Lack of sleep cost you {r.loss} working {unit}.")
    if hours:
        unit = "hour" if hours == 1 else "hours"
        lines.append(f"You need about {hours} {unit} of sound sleep. Try ‘rest {min(24, hours)}’.")
        if any(hazards(w, n)):
            lines.append("Exposure here will disturb your sleep.")
        elif (
            w.weather[w.people[n].town] in {"storm", "rain", "frost"}
            and n not in w.civic.imprisoned
            and not accommodation.bed(w, n)
        ):
            lines.append("You can stay dry here, but without a bed your sleep will be disturbed.")
    lines.extend(attendance.announced(w, n))
    return " ".join(lines)


def deadline(w: World, n: str) -> int:
    """Protect a known errand, engagement or collection before taking time off."""
    hours = w.at % DAY // H
    before = (w.day + 1) * DAY
    if hours < timing.DRINKS[0]:
        before = w.day * DAY + timing.DRINKS[0] * H
    before = attendance.free_until(w, n, before)
    if rations.remaining(w, n):
        # A packed meal leaves a choice of sittings. A missing one may still need
        # several attempts to acquire. Keep the next opportunity for that case.
        for serving in (
            timing.sittings(attendance.HANDOFF) if rations.need(w, n) else [timing.LAST_MEAL]
        ):
            if serving > w.at % DAY:
                before = min(before, w.day * DAY + serving)
                break
    if not w.economy.drink_credit.get(n):
        for hour in timing.DRINKS:
            if hour > hours:
                before = min(before, w.day * DAY + hour * H)
                break
    return before


def consider(w: World, *, submit: Submit) -> None:
    """Choose a period of sleep around known engagements and collection times."""
    remaining = DAY - w.at % DAY
    morning = w.at % DAY < timing.DRINKS[0] * H
    for n in w.living():
        if (
            n == w.player
            and not w.routines
            or n in w.tasks
            or n in w.travel
            or n in w.suspended
            or n in w.journeys
        ):
            continue
        p = w.people[n]
        r = p.recovery
        short = r.debt - r.effective() if morning else r.short(remaining)
        if short < H:
            continue
        before = deadline(w, n)
        hours = min((short + H - 1) // H, max(0, (before - w.at) // H))
        if not hours:
            continue
        recovering = p.health < 100 or p.sick_until > w.day
        weary = p.labor <= 2
        # If the whole evening were free it might be sensible to stay up.
        # Count time to collect water and seek a meal from personal stocks,
        # never infer a successful purchase or an open shop.
        fetching = not w.economy.drink_credit.get(n) and not sources.stored(w, n)
        busy = int(fetching) + int(bool(rations.need(w, n)))
        if not morning:
            # The next chance to stop may come too late after a long shift.
            pressure = int(weary) + int(recovering)
            if remaining > short + (busy + pressure) * H:
                continue
            if hours == 1 and short > 2 * H and remaining > H and not pressure:
                continue
        reason = (
            "after a short night"
            if morning
            else "to recover"
            if recovering
            else "after exertion"
            if weary
            else "between duties"
            if busy
            else "before the next day"
        )
        choose(
            w,
            n,
            SleepSearch(started=w.at, before=before, hours=hours, reason=reason, needed=short),
            r.source,
            submit=submit,
        )


def choose(w: World, n: str, search: SleepSearch, source: int, *, submit: Submit) -> None:
    """Recompute the remaining window after each approach or an unsuccessful handoff."""
    if (
        n in w.tasks
        or n in w.journeys
        or n in w.suspended
        or n in w.travel
        or n == w.player
        and not w.routines
    ):
        return
    before = min(search.before, deadline(w, n))
    hours = min(search.hours, (before - w.at) // H)
    if hours <= 0:
        w.emit(n, "sleep deferred", f"{n} had no time left to sleep.", audience=[n], causes=[source])
        return
    search.before = before
    review = refuge.seek(w, n, search, source, submit=submit)
    if review is None:
        return
    p = w.people[n]
    unit = "hour" if hours == 1 else "hours"
    fetching = not w.economy.drink_credit.get(n) and not sources.stored(w, n)
    busy = int(fetching) + int(bool(rations.need(w, n)))
    choice = w.emit(
        n,
        "rest decision",
        f"{n} made time to sleep for {hours} {unit} {search.reason}.",
        choice="sleep",
        changes={
            "hours": hours,
            "sleep needed": search.needed,
            "work left": p.labor,
            "errands": busy,
        },
        audience=[],
        causes=[source, review],
    )
    submit(w, Task(actor=n, verb="rest", units=hours, decision=choice, routine=True))
