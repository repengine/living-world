"""Public offers and private work decisions, at actual times of day."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain import DAY, Invalid
from ..domain.accounts import consume, increase, spring_water
from ..domain.deliberation import Alternative, Comparison
from ..domain.impressions import Influence
from ..domain.presence import at_service, can_work, tool_here
from ..domain.resources import Batch, Field
from ..domain.state import H, Stop, Task, World
from . import (
    agenda,
    ambitions,
    cargo,
    drinking,
    geography,
    mandates,
    methods,
    production,
    prospects,
    provision,
    sources,
    timing,
    visits,
    water,
)
from .decisions import Ask, Question, decide, disabled, personal
from .mandates import at_desk, authority, authorized, signer
from .proposals import Submit
from .work_options import Proposals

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
        hours = provision.output(
            w, t.actor, t.item, batch=b, charged=t.charged, routine=t.routine, expectation=t.expectation
        )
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
        cargo.finish(w, b, w.people[t.actor].routine.outcome, expectation=t.expectation)
    elif b.account == t.actor:
        prospects.personal_output(w, t, w.people[t.actor].routine.outcome)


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

    def sufficient(self, b: Batch) -> bool:
        needed = b.raw.get("water", 0)
        return not needed or (
            needed <= self.water and (b.skill in {"bake", "hearth"} or needed <= self.spring)
        )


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


def regular_offer(w: World, n: str, role: str, view: Outlook) -> str:
    """Public terms at the board. A payroll mandate can outlast a particular call for labor."""
    town = w.people[n].town
    if not at_service(w, n, "market"):
        raise Invalid("Check the demand for work at the market.")
    if not authorized(w, n, role):
        return "This work requires an appointment."
    payer, _ = mandates.wage(w, n, role)
    if not authority(w, town, payer == town):
        return "There is no signed payroll for this shift."
    if not regular(w, town, role, view):
        return f"No regular shift in {role} is requested now."
    return ""


def postings(w: World, n: str) -> list[str]:
    """Model and ordinary visitors can inspect the public part of the same demand."""
    if not at_service(w, n, "market"):
        return []
    p = w.people[n]
    view = forecast(w, p.town)
    count = sum(w.people[k].town == p.town and k not in w.travel for k in w.living())
    lines = [f"{post.skill} · {post.reason}." for post in notice(w, p.town, count, view)]
    if (role := production.intention(p)) != "home":
        reason = regular_offer(w, n, role, view)
        lines.insert(0, reason or f"The market is seeking regular {role} work.")
    return lines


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
    t.effort = timing.LEASE_HOURS
    t.holds = {t.town + " market": {"wood": 3}}
    return t.effort * H


def tenancy(w: World, t: Task) -> None:
    h = authority(w, t.town)
    if (
        not h
        or h.author != t.proof
        or h.signed != t.agreement
        or t.effort != timing.LEASE_HOURS
        or t.holds != {t.town + " market": {"wood": 3}}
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
    w.people[n].labor -= t.effort
    w.emit(
        n,
        "tenancy",
        f"{n} fenced {room} more strips for cultivation.",
        changes={"strips": room, "wood": -3},
    )


def arrange_repair(w: World, n: str, *, submit: Submit) -> bool:
    """If the equipment is here, compare available supplies before spending anything."""
    from . import toolcare

    key = w.economy.tools.get(n, "")
    tool = w.economy.assets.get(key)
    if not tool or tool.condition or not tool_here(w, n, tool):
        return False
    if job := toolcare.consider(w, n, key):
        submit(w, job)
        return True
    return False


def alternatives(
    w: World,
    n: str,
    board: list[Opening],
    view: Outlook,
    *,
    influences: dict[str, list[Influence]] | None = None,
    screened: dict[str, Alternative] | None = None,
) -> dict[str, tuple[int, str]]:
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
        excluded: dict[str, Alternative] = {}
        for lead in methods.explore(w, n, excluded=excluded):
            b = lead.batch
            if not (amount := b.outputs.get("food", 0)):
                continue
            name = "own " + b.skill
            food = 20 + income + min(35, p.arrears)
            results[name] = (
                food + min(3, amount) * 2 - 2 * b.hours,
                f"secure up to {amount} portions in {b.hours} hours before risking an unpaid shift",
            )
            if screened is not None:
                screened[name] = Alternative(reason=results[name][1], basis=list(lead.evidence))
        if screened is not None:
            screened.update({"own " + k: a for k, a in excluded.items()})
    if role != "home":
        obstacle = regular_offer(w, n, role, view)
        if (
            not obstacle
            and (job_post := mandates.position(w, p.town, role))
            and job_post.scope == "office"
            and w.economy.owed(mandates.wage(w, n, role)[0], n) > 10
            and p.inventory.get("food", 0) < 4
        ):
            obstacle = "I need food and have unpaid wages."
        if not obstacle:
            results[role] = (23 + duty + skill * 4 + income, "my usual work")
        elif screened is not None:
            screened[role] = Alternative(
                reason="my usual work",
                excluded=obstacle,
                basis=[p.preference_source]
                if p.preference_source and p.preferred_trade == role
                else [],
            )
    if n == w.player:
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
    ambitions.preferences(w, p, results, role, influences=influences)
    return results


def choose(w: World, n: str, board: list[Opening], ask: Ask, view: Outlook, *, submit: Submit) -> None:

    p = w.people[n]
    r = p.routine
    from . import journeys

    calendar = agenda.Agenda(w, n)
    if not at_service(w, n, "market"):
        raise Invalid("Work offers can only be inspected at the market.")
    influences: dict[str, list[Influence]] = {}
    proposals = Proposals()
    offered = alternatives(w, n, board, view, influences=influences, screened=proposals.options)
    role = production.intention(p)
    for job in board:
        if job.skill not in offered and job.skill not in proposals.options:
            proposals.options[job.skill] = Alternative(
                reason=job.reason,
                excluded="This work requires an appointment."
                if not authorized(w, n, job.skill)
                else "Outside the standing instruction.",
            )
    for option, (value, explanation) in offered.items():
        proposals.assess(w, n, calendar, view.sufficient, option, value, explanation)
    proposals.read_terms(w, n)
    r.conflicts = proposals.conflicts
    choices = proposals.shifts
    scores = {k: (a.score, a.reason) for k, a in proposals.options.items() if a.score is not None}
    ranked = sorted(scores, key=lambda k: -scores[k][0])
    # Local deliberation is for a consequential conflict, never an automatic response to a shortage.
    crisis = p.arrears >= 15 and (p.hunger or p.coins < 3)
    situation = str((ranked, p.arrears // 10, min(3, p.hunger), p.coins < 3, p.town, role))
    preferred = ""
    presented: list[str] = []
    if w.local and n != w.player and crisis and len(ranked) > 1 and r.deliberated != situation:
        # Preserve a way to refuse or live by one's own work even in a busy market.
        independent = next((k for k in ranked if k.startswith("own ")), "")
        options = list(dict.fromkeys([*ranked[:3], *(k for k in (independent, "rest") if k)]))
        q = Question(
            role="judgment",
            actor=n,
            facts=personal(w, n) + [f"I am owed {p.arrears} coins."],
            goal=p.goal,
            options=[f"{k}. {scores[k][1]}" for k in options],
            seed=w.seed,
        )
        presented = options
        preferred = options[decide(w, ask, q).choice - 1]
        r.deliberated = situation
        ranked.remove(preferred)
        ranked.insert(0, preferred)
    choice = ranked[0]
    if choice.removeprefix("own ") == role and arrange_repair(w, n, submit=submit):
        r.blocked = "repairing equipment"
        return
    shift = None
    steps: list[Stop] = []
    if choice in choices:
        shift, steps = choices[choice]
    reason = scores[choice][1]
    author = shift.employer if shift else ""
    # Repeating a choice after a new review starts a separate opportunity.
    reviewed = Comparison(
        expectation=prospects.anticipate(w, shift),
        options=proposals.options,
        choice=choice,
        routine=role if role in scores else "",
        presented=presented,
        judgment="local" if preferred else "policy",
    )
    if reviewed.expectation and reviewed.outcome == "preferred routine":
        reviewed.expectation.alternative = next(
            (k for k in (presented or ranked) if k != choice and k in choices), ""
        )
    r.source = w.emit(
        n,
        "work decision",
        f"{n} chose {choice}. {reason.capitalize()}.",
        choice=choice,
        audience=[],
        causes=[p.development.source],
        influences={k: influences[k] for k in ranked if k in influences},
        changes={k: scores[k][0] for k in ranked},
        comparison=reviewed,
        channel="inference",
    )
    r.unavailable = [k for k, a in proposals.options.items() if a.excluded]
    r.eligible = ranked.copy()
    r.disposition = "chose" if len(ranked) > 1 else "no alternative"
    r.chosen_by = "local" if choice == preferred else "policy"
    r.day = w.day
    r.choice = choice
    r.considered = presented or ranked
    r.reason = reason
    r.authority = author
    r.blocked = ""
    if shift and steps:
        for at in steps:
            if at.task and at.task.verb == "work":
                at.task.decision = r.source
                at.task.expectation = reviewed.expectation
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
            Task(
                actor=n,
                verb="work",
                item=shift.skill,
                batch=shift,
                routine=True,
                decision=r.source,
                expectation=reviewed.expectation,
            ),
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
