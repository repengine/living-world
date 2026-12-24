"""Public offers and private work decisions, at actual times of day."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain import DAY, Invalid
from ..domain.accounts import consume, increase, spring_water, transfer
from ..domain.presence import at_service, can_work, tool_here
from ..domain.resources import Batch, Field
from ..domain.state import H, Stop, Task, World
from . import (
    agenda,
    ambitions,
    cargo,
    carriage,
    drinking,
    geography,
    itineraries,
    mandates,
    production,
    provision,
    sources,
    timing,
    visits,
    water,
)
from .decisions import Ask, Question, decide, disabled, personal
from .mandates import at_desk, authority, authorized, signer
from .proposals import Submit
from .shifts import offer

HOURS = (6, 12, 17)


@dataclass(frozen=True)
class Opening:
    """Information on a posted shift. It never grants access to a worker's private state."""

    skill: str
    reason: str
    urgency: int


def perform_shift(w: World, t: Task) -> None:
    """One delivery path identifies who receives the goods and who owes pay."""
    t.require_completion(w)
    b = t.batch
    if not b:
        raise Invalid("This shift has no agreed method.")
    if b.payer:
        hours = provision.output(w, t.actor, t.item, batch=b, charged=t.charged, routine=t.routine)
    else:
        hours = production.produce(
            w, t.actor, t.item, b.account, batch=b, charged=t.charged, routine=t.routine
        )
        if hours and b.account != t.actor:
            increase(w.economy.markets[b.town].fallback, "second shift", 1)
            w.emit(
                t.actor,
                "contribution",
                f"{t.actor} contributed {b.detail} to {b.account} without pay.",
                causes=[w.people[t.actor].routine.outcome, t.agreement],
                changes=b.outputs,
            )
    if not hours:
        raise Invalid("The shift could not be completed.")
    if b.container:
        cargo.finish(w, b, w.people[t.actor].routine.outcome)


@dataclass
class Outlook:
    """Public kitchen commitments. Tentative outputs are never available to spend."""

    stock: dict[str, int]
    water: int
    spring: int

    def accept(self, b: Batch) -> None:
        if b.account == b.town + " market":
            for item, qty in b.outputs.items():
                self.stock[item] = self.stock.get(item, 0) + qty
            for item, qty in b.supplies().get(b.account, {}).items():
                self.stock[item] = self.stock.get(item, 0) - qty
        self.water -= b.raw.get("water", 0)
        if b.skill not in {"hearth", "bake"}:
            self.spring -= b.raw.get("water", 0)


def forecast(w: World, town: str) -> Outlook:
    need = sources.claims(w, town) if sources.priority(w, town) else 0
    view = Outlook(
        w.economy.stock[town + " market"].copy(),
        water.available(w, town) - need,
        spring_water(w, town),
    )
    for t in w.tasks.values():
        if t.town == town and t.batch and not t.batch.container and t.batch.account == town + " market":
            # Reserved inputs have already left the trading floor.
            for k, v in t.batch.outputs.items():
                view.stock[k] = view.stock.get(k, 0) + v
    return view


def notice(w: World, town: str, count: int, view: Outlook) -> list[Opening]:
    """A public shortage creates a bid for work. No resident has yet seen or accepted it."""
    e = w.economy
    stock = view.stock
    board: list[Opening] = []

    def post(skill: str, reason: str, urgency: int) -> None:
        board.append(Opening(skill, reason, urgency))

    food = stock["food"]
    demand = e.markets[town].needs["food"]
    pressure = 35 if food < 3 * count else 16 if food < demand else 0
    if stock["wood"] < 6 or stock["fuel"] < 12:
        post("chop", "wood or fuel is running short", 28)
    if view.water > 0 and (stock["flour"] < 28 or (pressure and stock["flour"] + stock["fish"] < 22)):
        post("grind", "the kitchen needs flour", pressure or 12)
    if pressure:
        if view.water < max(1, count // 4):
            if stock["fish"]:
                post("roast", "the spring is low and fish can be roasted", pressure + 8)
            else:
                post("fish", "the kitchen can roast fresh fish without water", pressure + 4)
        if view.water > 0 and stock["flour"] + stock["fish"]:
            post("bake", "there are fewer prepared meals than usual", pressure)
        if view.water > 0:
            post("hearth", "the public kitchen needs meals", pressure - 4)
        post("gather", "gather food for the market", pressure - 8)
    if stock["parts"] < e.markets[town].needs["parts"] // 2:
        if stock["ore"] < 2 and stock["scrap"] < 2:
            post("mine", "the forge needs ore", 19)
        post("forge", "spare parts are scarce", 21)
        post("repair", "recover parts from scrap", 22 if stock["parts"] < 3 else 17)
    if stock["fish"] < 5 and stock["flour"] < 40:
        post("fish", "few fresh provisions", 17)
    if stock["wool"] >= 4 and stock["cloth"] < 8:
        post("weave", "cloth is in demand", 13)
    if any(f.town == town and f.tended_day != w.day for f in e.fields.values()):
        post("till", "help is wanted on the land", 14)
    return board


def regular(w: World, town: str, role: str, view: Outlook) -> bool:
    e = w.economy
    stock = view.stock
    return not (
        role == "home"
        or role == "fish"
        and stock["fish"] > 36
        or role == "grind"
        and stock["flour"] > 115
        or role == "bake"
        and stock["food"] > e.markets[town].needs["food"]
        or role == "graze"
        and stock["food"] > 2 * e.markets[town].needs["food"]
        or role in {"forge", "repair"}
        and stock["parts"]
        + sum(
            lot.units
            for lot in e.freight
            if lot.item == "parts" and lot.buyer == town + " market" and lot.due <= w.at + 3 * DAY
        )
        >= e.markets[town].needs["parts"]
        or role == "chop"
        and stock["wood"] > 80
        and stock["fuel"] > 30
        or role == "weave"
        and stock["cloth"] >= 24
        or role == "build"
        and (stock["boards"] >= 48 or stock["wood"] < 12)
    )


def lease_room(w: World, n: str) -> int:
    p = w.people[n]
    e = w.economy
    town = p.town
    if not (
        w.season == "spring"
        and w.day % 365 < 72
        and w.day % 12 == 1
        and e.cultivate.get(n)
        and p.age >= 18
        and p.labor >= 4
        and authority(w, town)
    ):
        return 0
    if any(f.owner == n for f in e.fields.values()):
        return 0
    held = sum(f.strips for f in e.fields.values() if f.town == town)
    held += sum(task.units for task in w.tasks.values() if task.verb == "lease" and task.town == town)
    stock = e.stock[town + " market"]
    target = 4 * w.population()[town] // 5 + 4 * int(stock["grain"] < 1800)
    return (
        max(0, min(3, target - held, e.land[town].farmland - held, stock["grain"] // 3))
        if stock["wood"] >= 3
        else 0
    )


def claim_land(w: World, t: Task) -> int:
    h = authority(w, t.town)
    room = lease_room(w, t.actor)
    if not h or not room:
        raise Invalid("No authorized strips are open.")
    t.units = room
    t.proof = h.author
    t.agreement = h.signed
    t.effort = 1
    t.holds = {t.town + " market": {"wood": 3}}
    return H


def tenancy(w: World, t: Task) -> None:
    h = authority(w, t.town)
    if (
        not h
        or h.author != t.proof
        or h.signed != t.agreement
        or not 0 < t.units <= lease_room(w, t.actor)
    ):
        raise Invalid("The grant, land or fencing is no longer available.")


def lease(w: World, t: Task) -> None:
    tenancy(w, t)
    n, room = t.actor, t.units
    town = w.people[n].town
    key = f"{n} lease {w.day}"
    consume(w, town + " market", "wood", 3)
    w.economy.fields[key] = Field(
        town=town, site=w.services[town].get("allotments", w.people[n].site), owner=n, strips=room
    )
    w.people[n].labor -= 1
    w.emit(
        n,
        "tenancy",
        f"{n} fenced {room} more strips for cultivation.",
        changes={"strips": room, "wood": -3},
    )


def maintenance(w: World, n: str, t: Task) -> None:
    if not t.batch or t.batch != production.workshop_plan(w, t):
        raise Invalid("Equipment repair terms changed.")
    production.mend(w, n, t.item, t.batch.account, batch=t.batch, charged=t.charged)
    transfer(w, n, t.batch.account, "coins", t.limit)


def arrange_repair(w: World, n: str, *, submit: Submit) -> bool:

    p = w.people[n]
    key = w.economy.tools.get(n, "")
    tool = w.economy.assets.get(key)
    if not tool or not tool_here(w, n, tool) or tool.condition:
        return False
    t = Task(actor=n, verb="repair", item=key, routine=True)
    try:
        t.batch = production.workshop_plan(w, t, starting=True)
        if t.limit > p.coins or (p.hunger and p.coins - t.limit < 3):
            return False
        submit(w, t)
    except Invalid:
        return False
    return True


def alternatives(w: World, n: str, board: list[Opening], view: Outlook) -> dict[str, tuple[int, str]]:
    """Only a worker's own means, household and the public notice affect their ranking."""
    p = w.people[n]
    role = production.intention(p)
    t = p.traits
    skill = p.skills.get(role, 0)
    income = 12 * int(p.coins < 9) + min(24, 4 * p.hunger)
    wear = max(0, 60 - p.health) + max(0, p.arrears // 2)
    duty = t.get("diligence", 50) // 5 + t.get("loyalty", 50) // 9
    rest = 12 + wear + (100 - t.get("diligence", 50)) // 6 + int(p.age >= 65) * 28
    results = {"rest": (rest, "keep time for myself")}
    if p.hunger or p.coins < 3:
        results["own gather"] = (
            20 + income + min(35, p.arrears),
            "secure a meal before risking another unpaid shift",
        )
    public_role = mandates.wage(w, n, role)[0] == p.town
    if (
        authorized(w, n, role)
        and authority(w, p.town, public_role)
        and regular(w, p.town, role, view)
        and (role != "guard" or p.arrears <= 10 or p.inventory.get("food", 0) >= 4)
    ):
        results[role] = (23 + duty + skill * 4 + income, "my usual work")
    if n == w.player:
        return results
    if not authority(w, p.town):
        ambitions.preferences(p, w.day, results, role, p.town + " market")
        return results
    if at_service(w, n, "market") and lease_room(w, n):
        results["lease"] = (
            22 + t.get("independence", 50) // 3 + p.skills.get("till", 0) * 4,
            "secure land to work on",
        )
    for job in board:
        k = job.skill
        if k in results or not authorized(w, n, k):
            continue
        ability = p.skills.get(k, 0) * 6 + p.aptitude.get(k, 50) // 10
        affinity = t.get("empathy", 50) // 6 + t.get("curiosity", 50) // 8
        results[k] = (job.urgency + ability + affinity + income, job.reason)
    if p.age >= 18 and role not in {"guard", "home"}:
        results.setdefault("service", (13 + duty + income, "earn a wage for local service"))
    ambitions.preferences(p, w.day, results, role, p.town + " market")
    return results


def choose(w: World, n: str, board: list[Opening], ask: Ask, view: Outlook, *, submit: Submit) -> None:

    p = w.people[n]
    r = p.routine
    from . import journeys

    calendar = agenda.Agenda(w, n)
    r.conflicts = {}
    offered = alternatives(w, n, board, view)
    evidence: set[int] = set()
    scores: dict[str, tuple[int, str]] = {}
    choices: dict[str, tuple[Batch, list[Stop]]] = {}
    unavailable = []
    role = production.intention(p)
    for option, (value, explanation) in offered.items():
        if option in {"rest", "lease"}:
            scores[option] = (value, explanation)
            continue
        private = option.startswith("own ")
        skill = option.removeprefix("own ")
        account = n if private else p.town + " market"
        b = production.plan(w, n, skill, account, anticipate=True, evidence=evidence)
        if not b or (private and skill in production.EMPLOYED) or (not private and not offer(w, b)):
            unavailable.append(option)
            continue
        steps: list[Stop] = []
        here = geography.at_workplace(w, b)
        if here:
            needed = b.raw.get("water", 0)
            if needed and (
                needed > view.water or skill not in {"bake", "hearth"} and needed > view.spring
            ):
                unavailable.append(option)
                continue
        try:
            if here:
                proposed = [timing.labor("site:" + p.site, b.hours), itineraries.home(w, n)]
            else:
                steps = carriage.route(w, b, routine=True)
                steps.append(itineraries.home(w, n))
                proposed = steps
            trip = itineraries.estimate(w, n, proposed, due=calendar.due)
        except Invalid:
            unavailable.append(option)
            continue
        evidence.update(trip.sources)
        if trip.walking:
            value -= trip.cost
            explanation += f" with {trip.walking // 60} minutes of walking"
        loss = calendar.displaced(trip)
        if loss.forgone:
            r.conflicts[option] = list(loss.forgone)
            explanation += " at the risk of missing " + " and ".join(loss.forgone)
            value -= loss.value
        choices[option] = (b, steps)
        scores[option] = (value, explanation)
    ranked = sorted(scores, key=lambda k: -scores[k][0])
    # Local deliberation is for a consequential conflict, never an automatic response to a shortage.
    crisis = p.arrears >= 15 and (p.hunger or p.coins < 3)
    situation = str((ranked, p.arrears // 10, min(3, p.hunger), p.coins < 3, p.town, role))
    preferred = ""
    if w.local and n != w.player and crisis and len(ranked) > 1 and r.deliberated != situation:
        # Preserve a way to refuse or live by one's own work even in a busy market.
        options = list(
            dict.fromkeys([*ranked[:3], *(k for k in ("own gather", "rest") if k in scores)])
        )
        q = Question(
            role="judgment",
            actor=n,
            facts=personal(w, n) + [f"I am owed {p.arrears} coins."],
            goal=p.goal,
            options=[f"{k}. {scores[k][1]}" for k in options],
            seed=w.seed,
        )
        preferred = options[decide(w, ask, q).choice - 1]
        r.deliberated = situation
        ranked.remove(preferred)
        ranked.insert(0, preferred)
    choice = ranked[0]
    if choice.removeprefix("own ") == role and arrange_repair(w, n, submit=submit):
        r.blocked = "repairing equipment"
        return
    shift = None
    steps = []
    if choice in choices:
        shift, steps = choices[choice]
    reason = scores[choice][1]
    author = shift.employer if shift else ""
    # Repeating a choice after a new review starts a separate opportunity.
    r.source = w.emit(
        n,
        "work decision",
        f"{n} chose {choice}. {reason.capitalize()}.",
        choice=choice,
        audience=[],
        causes=[
            shift.authority if shift else 0,
            *sorted(evidence),
            p.development.source,
            *[m.event for m in p.development.feeling(w.day)[:2]],
        ],
        changes={k: scores[k][0] for k in ranked},
    )
    r.unavailable = unavailable
    r.eligible = ranked.copy()
    r.disposition = "chose" if len(ranked) > 1 else "no alternative"
    r.chosen_by = "local" if choice == preferred else "policy"
    r.day = w.day
    r.choice = choice
    r.considered = ranked
    r.reason = reason
    r.authority = author
    r.blocked = ""
    if shift and steps:
        for at in steps:
            if at.task and at.task.verb == "work":
                at.task.decision = r.source
        journeys.embark(
            w,
            n,
            f"work on {shift.skill}",
            steps,
            due=(w.day + 1) * DAY,
            decision=r.source,
            ask=ask,
            submit=submit,
        )
    elif shift:
        journeys.with_return(
            w,
            Task(actor=n, verb="work", item=shift.skill, batch=shift, routine=True, decision=r.source),
            f"work on {shift.skill}",
            ask=ask,
            submit=submit,
        )
        view.accept(shift)
    elif choice == "lease":
        submit(w, Task(actor=n, verb="lease", routine=True, decision=r.source))


def workday(w: World, town: str, residents: list[str], ask: Ask = disabled, *, submit: Submit) -> None:
    """Open a work period. An available person can take, decline or defer a shift."""

    e = w.economy
    for public in (False, True):
        h = e.hiring.get(town if public else town + " market")
        author = signer(w, town, public)
        if (
            (not h or h.expires <= w.day or h.author != author)
            and author != w.player
            and at_desk(w, town, author, public)
        ):
            submit(
                w, Task(actor=author, verb="reserve", item="staff" if public else "payroll", units=30)
            )
    view = forecast(w, town)
    for n in residents:
        p = w.people[n]
        if n == w.player and not w.routines or n in w.suspended or not can_work(w, n):
            continue
        if n in e.loads:
            visits.return_load(w, n, submit=submit)
            continue
        if e.days_worked.get(n) == w.day or p.routine.day == w.day:
            if (
                n != w.player
                and w.at % DAY == 17 * H
                and view.stock["food"] < 3 * len(residents)
                and e.extra_shift.get(n)
                and at_service(w, n, "market")
                and p.labor >= 2
                and authority(w, town)
            ):
                # Decide on an actual attainable second shift. No labor is drawn
                # from someone who has declined or cannot reach the ingredients.
                kind = "hearth" if view.water > 0 else "roast"
                batch = production.plan(w, n, kind, town + " market")
                if (
                    batch
                    and geography.at_workplace(w, batch)
                    and batch.raw.get("water", 0) <= view.water
                ):
                    view.accept(batch)
                    source = w.emit(
                        n,
                        "extra shift",
                        f"{n} offers to cook another batch while food is short.",
                        causes=[p.routine.outcome],
                    )
                    submit(
                        w,
                        Task(
                            actor=n,
                            verb="work",
                            item=kind,
                            work_for="voluntary",
                            batch=batch,
                            routine=True,
                            decision=source,
                        ),
                    )
            continue
        if p.age < 18 and production.trade(p.work) == "home":
            continue
        if not at_service(w, n, "market"):
            from .visits import employment

            employment(w, n, ask, submit=submit)
            continue
        choose(w, n, notice(w, town, len(residents), view), ask, view, submit=submit)


def day(w: World, ask: Ask, *, submit: Submit) -> None:
    by_town: dict[str, list[str]] = {t: [] for t in w.towns}
    for n in w.living():
        if n not in w.travel:
            by_town[w.people[n].town].append(n)
    for town, names in by_town.items():
        if names:
            names.sort(key=lambda n: w.people[n].claim_order)
            start = w.day % len(names)
            drinking.before_work(w, town, names, submit=submit)
            workday(w, town, names[start:] + names[:start], ask, submit=submit)
