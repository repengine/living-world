"""Public offers and private work decisions, at actual times of day."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain import DAY, Invalid
from ..domain.accounts import consume, increase, spring_water, transfer
from ..domain.presence import at_service
from ..domain.resources import Batch, Field, Hiring
from ..domain.state import H, Stop, Task, World
from . import ambitions, carriage, freight, geography, production, provision, water
from .decisions import Ask, Question, decide, disabled, personal

HOURS = (6, 12, 17)


@dataclass(frozen=True)
class Opening:
    """Information on a posted shift. It never grants access to a worker's private state."""

    skill: str
    reason: str
    urgency: int


def signer(w: World, town: str, public: bool) -> str:
    return w.civic.leaders.get(town, "") if public else w.economy.markets[town].delegate


def term(w: World, town: str, n: str, days: int) -> Hiring:
    budget = days * 5 * sum(p.town == town and p.alive and not p.away for p in w.people.values())
    return Hiring(author=n, expires=w.day + days, limit=budget)


def founding_terms(w: World, town: str, n: str, public: bool = False) -> None:
    """Pre-existing posts have the same finite terms as a new authorization."""
    payer = town if public else town + " market"
    w.economy.hiring[payer] = term(w, town, n, 30)


def at_desk(w: World, town: str, n: str, public: bool) -> bool:
    return (
        signer(w, town, public) == n
        and freight.present(w, town, n)
        and n not in w.tasks
        and at_service(w, n, "council" if public else "market")
    )


def mandate(w: World, town: str, n: str, public: bool) -> str:
    if not at_desk(w, town, n, public):
        raise Invalid("Only the present officeholder can sign for this account.")
    return town if public else town + " market"


def renew(w: World, town: str, n: str, days: int = 30, *, public: bool = False) -> None:
    """Contracted pay is separate from trade, procurement and public relief."""
    payer = mandate(w, town, n, public)
    if not 1 <= days <= 30:
        raise Invalid("Choose between one and thirty days of paid shifts.")
    h = term(w, town, n, days)
    h.signed = w.emit(
        n,
        "payroll terms",
        f"{n} posts {days} days of shifts for {payer}, up to {h.limit} coins.",
        town=town,
        public=True,
        changes={"limit": h.limit, "expires": h.expires},
    )
    w.economy.hiring[payer] = h


def revoke(w: World, town: str, n: str, public: bool = False) -> None:
    payer = mandate(w, town, n, public)
    h = w.economy.hiring.get(payer)
    if not h or h.revoked or h.expires <= w.day:
        raise Invalid("There is no open hiring authority.")
    h.revoked = True
    w.emit(
        n,
        "payroll terms",
        f"{n} closes new shifts for {payer}. Existing wages still stand.",
        town=town,
        public=True,
        causes=[h.signed],
    )


def authority(w: World, town: str, public: bool = False) -> Hiring | None:
    h = w.economy.hiring.get(town if public else town + " market")
    if (
        not h
        or h.revoked
        or h.author != signer(w, town, public)
        or h.expires <= w.day
        or h.committed >= h.limit
    ):
        return None
    return h


def offer(w: World, b: Batch) -> bool:
    """A quote carries the actual payer and signer until this shift ends."""
    from .staffing import authorized

    paused = w.suspended.get(b.worker)
    if (
        not authorized(w, b.worker, b.skill)
        or not (at_service(w, b.worker, "market") or carriage.attached(w, b))
        or (paused and paused.verb == "work" and paused.batch and paused.batch.payer)
        or w.economy.days_worked.get(b.worker) == w.day
        or b.account != b.town + " market"
    ):
        return False
    payer, wage = provision.wage(w, b.worker, b.skill)
    b.privilege, b.premium, b.period, b.entitlement = "", 0, -1, 0
    for key, grant in w.civic.concessions.items():
        period = w.day // grant.period
        if (
            grant.town == b.town
            and grant.skill == b.skill
            and w.civic.custody.get(key) == b.worker
            and period > grant.last_period
        ):
            b.privilege, b.premium, b.period, b.entitlement = key, grant.share, period, grant.authority
            wage += grant.share
            break
    willing = authority(w, b.town, payer == b.town)
    if not willing or willing.committed + wage > willing.limit:
        return False
    b.payer, b.wage, b.employer, b.authority = payer, wage, willing.author, willing.signed
    return True


def accept(w: World, b: Batch) -> None:
    # Requote before accepting a caller's proposed terms. A prepared batch
    # cannot increase the wage, invent an employer or borrow another title.
    quoted = b.model_copy()
    if not offer(w, quoted) or quoted != b:
        raise Invalid("The offered shift or compensation changed.")
    h = w.economy.hiring.get(b.payer)
    if (
        not h
        or h.revoked
        or h.signed != b.authority
        or h.author != b.employer
        or h.expires <= w.day
        or h.committed + b.wage > h.limit
    ):
        raise Invalid("The payroll authorization has changed.")
    h.committed += b.wage


def contribution(w: World, n: str, batch: Batch) -> bool:
    """Permission for voluntary processing of market stores, never a second wage."""
    return bool(
        batch.account == batch.town + " market"
        and batch.worker == n
        and batch.outputs
        and not batch.payer
        and (at_service(w, n, "market") or carriage.attached(w, batch))
        and authority(w, batch.town)
    )


def quote_shift(w: World, t: Task, *, planning: bool = False) -> Batch | None:
    """A proposed method or quote cannot specify the yield, time or price."""
    from .economy import work_account

    n = t.actor
    p = w.people[n]
    shop = p.town + " market"
    proposed = t.batch
    t.item = t.item or production.intention(p)
    if t.units != 1:
        raise Invalid("Choose one shift at a time.")
    if t.work_for:
        account = n if t.work_for == "private" else shop
    elif proposed:
        account = proposed.account
    else:
        account = work_account(w, n, t.item)
    if account not in (shop, n):
        raise Invalid("This work needs an agreement with the beneficiary.")
    if n in w.economy.loads and account == shop:
        carried = carriage.unpack(w, t)
        if not carried.payer:
            recheck(w, t.model_copy(update={"batch": carried}))
        return carried
    if account == shop and not at_service(w, n, "market"):
        raise Invalid("Visit the market to check the work order and collect supplies.")
    b = production.plan(w, n, t.item, account, t.target, anticipate=planning)
    if not b:
        t.obstacle = "Not enough time, materials or access for this work."
        return None
    if account == shop:
        if t.work_for == "voluntary":
            if not contribution(w, n, b):
                raise Invalid("The market has not authorized this contribution.")
            grant = authority(w, p.town)
            assert grant
            t.proof = grant.author
            t.agreement = grant.signed
        else:
            bare = b.model_copy()
            if not offer(w, b):
                t.obstacle = "No authorized paid shift is available."
                return None
            if proposed and not proposed.payer and proposed == bare:
                proposed = None
            if b.privilege:
                t.locks.append(f"share {b.privilege} {b.period}")
    elif t.item in production.EMPLOYED:
        raise Invalid("This work needs an employer.")
    if b.account == n and not planning:
        carriage.prepare_water(w, b)
    if proposed and proposed != b:
        raise Invalid("The proposed work, output or compensation changed.")
    return b


def recheck(w: World, t: Task) -> None:
    from .staffing import authorized

    b = t.batch
    if not b or not authorized(w, t.actor, t.item):
        raise Invalid("This post is no longer held.")
    if b.account == t.actor:
        return
    if not (carriage.attached(w, b) if b.container else at_service(w, t.actor, "market")):
        raise Invalid("The place of work has changed.")
    if b.payer:
        if w.economy.days_worked.get(t.actor) == w.day:
            raise Invalid("The day's paid shift has been taken.")
    else:
        grant = authority(w, b.town)
        if (
            not contribution(w, t.actor, b)
            or not grant
            or grant.author != t.proof
            or grant.signed != t.agreement
        ):
            raise Invalid("Permission for this contribution changed.")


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
        carriage.finish(w, b, w.people[t.actor].routine.outcome)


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
    need = water.claims(w, town) if water.priority(w, town) else 0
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


def arrange_repair(w: World, n: str) -> bool:
    from .clock import begin

    p = w.people[n]
    key = w.economy.tools.get(n, "")
    tool = w.economy.assets.get(key)
    if not tool or tool.condition or not tool.original:
        return False
    t = Task(actor=n, verb="repair", item=key, routine=True)
    try:
        t.batch = production.workshop_plan(w, t, starting=True)
        if t.limit > p.coins or (p.hunger and p.coins - t.limit < 3):
            return False
        begin(w, t)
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
    from .staffing import authorized

    public_role = provision.wage(w, n, role)[0] == p.town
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


def choose(w: World, n: str, board: list[Opening], ask: Ask, view: Outlook) -> None:
    from .clock import begin

    p = w.people[n]
    r = p.routine
    from . import journeys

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
        if geography.at_workplace(w, b):
            needed = b.raw.get("water", 0)
            if needed and (
                needed > view.water or skill not in {"bake", "hearth"} and needed > view.spring
            ):
                unavailable.append(option)
                continue
        else:
            try:
                steps = carriage.route(w, b, routine=True)
                steps.append(journeys.home(w, n))
                trip = journeys.estimate(w, n, steps, due=(w.day + 1) * DAY)
                effort = b.hours + sum(bool(stop.task and stop.task.verb == "carry") for stop in steps)
                if effort + (p.on_foot + trip.walking) // H > p.labor:
                    raise Invalid("The journey and work exceed available time.")
                value -= trip.cost
                explanation += f" with {trip.walking // 60} minutes of walking"
            except Invalid:
                unavailable.append(option)
                continue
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
    if choice.removeprefix("own ") == role and arrange_repair(w, n):
        r.blocked = "repairing equipment"
        return
    shift = None
    steps = []
    if choice in choices:
        shift, steps = choices[choice]
    reason = scores[choice][1]
    author = shift.employer if shift else ""
    if (
        (r.choice, r.reason, r.authority) != (choice, reason, author)
        or crisis
        or w.cause
        and r.reported == w.cause
    ):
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
            w, n, f"work on {shift.skill}", steps, due=(w.day + 1) * DAY, decision=r.source, ask=ask
        )
    elif shift:
        journeys.with_return(
            w,
            Task(actor=n, verb="work", item=shift.skill, batch=shift, routine=True, decision=r.source),
            f"work on {shift.skill}",
            ask=ask,
        )
        view.accept(shift)
    elif choice == "lease":
        begin(w, Task(actor=n, verb="lease", routine=True, decision=r.source))


def workday(w: World, town: str, residents: list[str], ask: Ask = disabled) -> None:
    """Open a work period. An available person can take, decline or defer a shift."""
    from .clock import begin

    e = w.economy
    for public in (False, True):
        h = e.hiring.get(town if public else town + " market")
        author = signer(w, town, public)
        if (
            (not h or h.expires <= w.day or h.author != author)
            and author != w.player
            and at_desk(w, town, author, public)
        ):
            renew(w, town, author, public=public)
    view = forecast(w, town)
    for n in residents:
        p = w.people[n]
        if n == w.player and not w.routines or n in w.suspended or not production.can_work(w, n):
            continue
        if n in e.loads:
            carriage.return_load(w, n)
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
                    begin(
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

            employment(w, n, ask)
            continue
        choose(w, n, notice(w, town, len(residents), view), ask, view)


def day(w: World, ask: Ask) -> None:
    by_town: dict[str, list[str]] = {t: [] for t in w.towns}
    for n in w.living():
        if n not in w.travel:
            by_town[w.people[n].town].append(n)
    for town, names in by_town.items():
        if names:
            names.sort(key=lambda n: w.people[n].claim_order)
            start = w.day % len(names)
            water.before_work(w, town, names)
            workday(w, town, names[start:] + names[:start], ask)
