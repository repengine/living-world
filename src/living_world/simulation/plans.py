"""Goal pursuit uses changed personal evidence. Stable lives may go years without a new plan."""

from __future__ import annotations

from ..domain.deliberation import Alternative, Comparison, Stake, reasons_for_review
from ..domain.knowledge import recall
from ..domain.presence import at_service, can_address, capable_adult, free_listener
from ..domain.recollection import situation
from ..domain.state import DAY, Invalid, Person, Pursuit, Task, World
from . import (
    approaches,
    directions,
    discovery,
    freight,
    instruction,
    journeys,
    mandates,
    offices,
    payments,
    politics,
    prices,
    production,
    remedies,
)
from .decisions import Ask, Question, comparison, decide, reasons, shortlist
from .production import trade
from .proposals import Opportunity, Submit
from .valuation import Valuation
from .workshop import trial_batch, trial_material


def motives(w: World, p: Person) -> dict[str, int]:
    obligations = sum(p.known_debts.values())
    contact = max(p.contacts.values(), default=p.household_since)
    income = p.inventory.get("food", 0)
    return {
        "attachment": min(
            100,
            p.grief
            + max(
                [
                    max(0, w.day - p.contacts.get(k, p.household_since)) // 2
                    for k in [p.known_partner, *p.known_children]
                    if k and k not in p.losses
                ]
                or [0]
            ),
        ),
        "solitude": max(0, (100 - p.traits.get("sociability", 50)) // 2 - max(0, w.day - contact) * 3),
        "esteem": min(
            100, p.traits.get("pride", 50) // 3 + int(p.development.active("mastery") is not None) * 25
        ),
        "survival": min(
            100, p.thirst * 24 + p.hunger * 12 + max(0, 80 - p.health) + max(0, 3 - income) * 10
        ),
        "family": min(
            100,
            p.grief
            + 10 * int(bool(p.known_partner))
            + 15 * sum(w.people[x].age < 16 and x not in p.losses for x in p.known_children),
        ),
        "belonging": min(100, max(0, w.day - contact) * p.traits.get("sociability", 50) // 14),
        "security": min(100, max(0, 15 - p.coins) * 3 + obligations + p.arrears),
        "autonomy": min(100, p.traits.get("ambition", 50) // 2 + p.arrears),
        "curiosity": p.traits.get("curiosity", 50) // 2 + int(p.mentorship is not None) * 15,
    }


def alternatives(
    w: World,
    n: str,
    *,
    observed: dict[str, Alternative] | None = None,
    opportunities: dict[str, Opportunity] | None = None,
) -> dict[str, int]:
    p = w.people[n]
    needs = p.needs
    res = {"keep my present routine": 25}
    visits: dict[str, Opportunity] = {}

    def consider(label: str, value: int, task: Task, reason: str, *basis: int) -> None:
        proposal = approaches.action(w, [task], value, reason, list(basis))
        visits[label] = proposal
        if proposal.assessment.score is not None:
            res[label] = proposal.assessment.score

    trials: dict[str, Alternative] = {}

    def experiment(skill: str, score: int, *, reserve: int = 0) -> bool:
        batch = trial_batch(w, n, skill, reserve=reserve)
        if not batch:
            return False
        label = "try improving " + skill
        material = next(iter(batch.inputs))
        trials[label] = Alternative(
            reason=f"I can use {material} and {batch.hours} hours to test a new {skill} method.",
            method=skill,
            action="experiment",
            stake=Stake(minutes=batch.hours * 60, materials=batch.inputs.copy()),
            score=score,
        )
        return True

    craft = trade(p.work)
    goal = p.development.active("mastery")
    if (
        (not goal or goal.subject != craft or goal.next_step <= w.day)
        and p.traits.get("curiosity", 0) > 60
        and p.hunger == 0
    ):
        experiment(craft, needs["curiosity"] + p.aptitude.get(craft, 0) // 5, reserve=1)
    if (
        goal
        and goal.next_step <= w.day
        and not (p.hunger or p.thirst)
        and (material := trial_material(w, n, goal.subject))
    ):
        price = prices.estimate(w, n, material)
        if (
            not experiment(goal.subject, goal.priority)
            and not p.inventory.get(material, 0)
            and p.labor >= 1
            and price
            and p.coins >= price + max(9, sum(p.known_debts.values()))
            and not p.development.active("savings")
        ):
            board = prices.known(w, n)
            if board and not prices.sold_out(w, n, material):
                consider(
                    "buy a sample of " + material,
                    goal.priority - 5,
                    Task(actor=n, verb="buy", item=material, limit=price),
                    f"I could buy {material} to practise {goal.subject} at the last price of {price}.",
                    board.source,
                )
    for key, grant in w.civic.concessions.items():
        if grant.town != p.town or not p.skills.get(grant.skill, 0):
            continue
        holder = w.civic.custody[key]
        if holder == n and p.age >= 55 and not grant.authority:
            consider(
                "invite a successor for " + key,
                60 + p.age // 3,
                Task(actor=n, verb="nominate", item=key),
                f"I hold the {grant.name} and could propose a successor.",
            )
        elif holder != n and p.age >= 18 and ("crew" in p.goal or not holder):
            consider(
                "seek command under " + key,
                55 + p.traits.get("ambition", 50) // 4,
                Task(actor=n, verb="nominate", item=key, target=n),
                f"I have experience in {grant.skill}. I could seek responsibility for the {grant.name}.",
            )
    visits.update(payments.options(w, n))
    if p.arrears >= 15 and mandates.member(w, n, "guard"):
        res["seek civilian work"] = (
            p.arrears + p.traits.get("independence", 50) - p.traits.get("loyalty", 50) // 2
        )
    if w.edition == "E2":
        if p.hunger >= 5 and not p.inventory.get("food") and p.traits.get("risk", 50) >= 55:
            candidates = [
                k
                for k in p.contacts
                if k in offices.local(w, p.town) and k != n and w.people[k].age >= 18
            ]
            if candidates:
                k = min(candidates, key=lambda k: p.reputation.get(k, 0))
                res["try stealing a meal from " + k] = max(
                    1, needs["survival"] + p.traits.get("risk", 50) // 3 - p.traits.get("honesty", 50)
                )
        for k in w.civic.suspicion.get(n, {}):
            if (
                k != n
                and k in offices.local(w, p.town)
                and k not in w.civic.imprisoned
                and politics.fresh_evidence(w, n, k)
                and not any(
                    o.subject == "complaint" and o.respondent == k and n in o.support + o.opposition
                    for o in w.civic.hearings
                )
                and w.civic.leaders[p.town]
            ):
                res["report " + k + " to the chair"] = p.traits.get("honesty", 50) + max(
                    0, -p.reputation.get(k, 0)
                )
                break
    remedies_seen = remedies.offers(w, n)
    for label, proposal in remedies_seen.items():
        if proposal.assessment.score is not None:
            res[label] = proposal.assessment.score
    if w.blocked.get("road", 0) > w.day and w.civic.leaders[p.town]:
        consider(
            "petition for road repairs",
            p.traits.get("diligence", 40),
            Task(actor=n, verb="petition", item="road", target=w.civic.leaders[p.town]),
            "The road is closed.",
        )
    for key, survey in w.civic.surveys.items():
        if survey.settled or politics.successor(w, survey.prior) != n:
            continue
        if n != survey.prior and not p.estate_source:
            continue
        if key in p.readings:
            if not any(o.person == n for o in w.civic.hearings):
                consider(
                    "file a claim on " + key,
                    70,
                    Task(actor=n, verb="petition", item=key, target=w.civic.leaders[p.town]),
                    "I read the survey and can file my claim.",
                )
        else:
            consider(
                "inspect the survey of " + key,
                70,
                Task(actor=n, verb="inspect", item=key),
                "I need to read the survey before making my claim.",
            )
    if (
        p.age >= 55
        and any(k not in p.losses and can_address(w, n, k) for k in p.known_children)
        and not p.will
    ):
        res["arrange an inheritance"] = 40 + p.age // 2
    if p.age >= 18 and p.coins >= 35 and needs["belonging"] > 50:
        consider(
            "support a common table",
            p.traits.get("empathy", 50),
            _donation(n),
            "I can spare a few coins for a common table.",
        )
    seen = trials | discovery.applications(w, n)
    offers = visits | remedies_seen | instruction.possibilities(w, n) | discovery.visits(w, n)
    if opportunities is not None:
        opportunities.update(offers)
    seen.update((choice, offer.assessment) for choice, offer in offers.items())
    if observed is not None:
        observed.update(seen)
    for option, a in seen.items():
        if a.score is not None:
            res[option] = a.score
    if p.age >= 18 and not p.arrears:
        if skill := strongest(w, n):
            if (
                skill != production.intention(p)
                and p.skills[skill] > p.skills.get(production.intention(p), 0) + 1
            ):
                res["use my strongest trade"] = 40 + needs["autonomy"]
    for option in list(res):
        if (record := evidence(w, n, option)) and p.considered.get(option) == record:
            del res[option]
            if option in seen:
                seen[option].score = None
                seen[option].excluded = "already reviewed"
    return res


def strongest(w: World, n: str) -> str:
    p = w.people[n]
    return max(
        (
            skill
            for skill in p.skills
            if skill in production.TASKS and skill != "home" and mandates.authorized(w, n, skill)
        ),
        key=p.skills.__getitem__,
        default="",
    )


def _donation(n: str) -> Task:
    return Task(actor=n, verb="donate", units=3)


def implement(w: World, n: str, choice: str, *, submit: Submit) -> str:

    p = w.people[n]

    source = w.cause

    def schedule(verb: str, item: str = "", target: str = "", units: int = 1) -> None:
        submit(w, Task(actor=n, verb=verb, item=item, target=target, units=units, decision=source))

    if choice.startswith("buy parts and repair "):
        actions = remedies.supplies(w, n, "repair", choice.split()[-1])
        journeys.sequence(w, n, choice, actions, decision=source, submit=submit)
    elif choice.startswith("try stealing"):
        schedule("steal", "food", choice.removeprefix("try stealing a meal from "))
    elif choice.startswith("report "):
        other = choice[7:].removesuffix(" to the chair")
        journeys.sequence(
            w,
            n,
            choice,
            [
                Task(actor=n, verb="denounce", target=other),
                Task(actor=n, verb="petition", target=other, item="complaint"),
            ],
            decision=source,
            submit=submit,
        )
    elif choice.startswith("try improving "):
        skill = choice.split()[-1]
        submit(w, Task(actor=n, verb="experiment", item=skill, decision=source))
    elif choice.startswith("repay "):
        if not (option := payments.options(w, n).get(choice)):
            return "There is no known payment on those terms."
        try:
            approaches.pursue(w, choice, option, source, submit=submit)
        except Invalid as exc:
            return str(exc)
    elif choice == "arrange an inheritance":
        heirs = [k for k in p.known_children if k not in p.losses and can_address(w, n, k)]
        if not heirs:
            return "No child is close enough to hear my will."
        schedule("will", target=max(heirs, key=lambda k: p.reputation.get(k, 0)))
    elif choice == "support a common table":
        request = _donation(n)
        request.decision = source
        request.travel_to = True
        submit(w, request)
    elif choice.startswith("apply for "):
        schedule("apply", choice.removeprefix("apply for "))
    elif choice == "seek civilian work":
        role = mandates.position(w, p.town, "guard")
        if not role or n not in role.members:
            return "There is no such post to leave."
        schedule("quit", role.name)
    elif choice == "use my strongest trade":
        skill = strongest(w, n)
        if not skill:
            return "I have no eligible practice to pursue."
        p.preferred_trade = skill
        p.preference_source = w.emit(
            n,
            "work preference",
            f"{n} wants to seek work in {skill}.",
            causes=[source, p.learned_from.get(skill, 0)],
        )
    elif choice != "keep my present routine":
        return "I have no method for that intention."
    return ""


def review(w: World, n: str, ask: Ask, *, submit: Submit) -> None:
    p = w.people[n]
    if (
        p.age < 18
        or n == w.player
        or n in w.tasks
        or n in w.travel
        or n in w.civic.imprisoned
        or n in w.suspended
        or n in w.journeys
        or p.away
        or not p.alive
    ):
        return
    discovery.inspect(w, n)
    because = reasons_for_review(w, n)
    f = p.focus
    priority = p.development.active(p.development.priority)
    aim = priority.wish if priority else p.goal or "keep the household secure"
    if not f:
        f = p.focus = Pursuit(aim=aim, source=p.formation)
    elif aim != f.aim:
        f.aim = aim
        f.next_review = w.day
    if (
        not because
        and f.next_review > w.day
        and p.arrears < 15
        and not (w.edition == "E2" and (p.hunger >= 5 or p.thirst > 0))
    ):
        return
    p.needs = motives(w, p)
    observed: dict[str, Alternative] = {}
    opportunities: dict[str, Opportunity] = {}
    options = alternatives(w, n, observed=observed, opportunities=opportunities)
    d = p.development
    valuation = Valuation(p, w.day)
    mastery = d.active("mastery")
    for label, rating in observed.items():
        if label not in options:
            continue
        if mastery and rating.action == "experiment" and mastery.subject == rating.method:
            options[label] += 12 + valuation.weigh(label, "skill in " + rating.method)
        options[label] += valuation.exposure(label, rating)
        rating.score = options[label]
    ranked = sorted(options, key=options.__getitem__, reverse=True)
    f.next_review = w.day + (2 if p.thirst or p.hunger else 7 if f.obstacle else 60)
    f.next_review = valuation.next_change(f.next_review)
    signature = str(
        (
            ranked,
            p.town,
            p.work,
            bool(p.arrears),
            p.coins >= sum(p.known_debts.values()) if p.known_debts else False,
            bool(p.known_debts),
            p.will,
            min(3, p.thirst),
            min(3, p.hunger // 3),
            (
                p.last_appeal,
                w.civic.leaders[p.town],
                w.economy.markets[p.town].delegate,
                freight.closed(w, "outside", "grain"),
                p.coins >= freight.import_price("grain", 6) + w.civic.toll.get(p.town, 0),
            )
            if p.thirst or p.hunger
            else (),
            tuple(evidence(w, n, k) for k in ranked),
            tuple((label, a.basis, a.excluded, a.score) for label, a in observed.items()),
            tuple(
                (label, offer.action.units, offer.by)
                for label, offer in opportunities.items()
                if offer.by or offer.action.units != 1
            ),
            tuple((a.interest, a.stage, min(3, a.attempts), bool(a.obstacle)) for a in d.aims.values()),
        )
    )
    if (
        signature == f.signature
        and (not f.obstacle or f.attempts >= 3)
        and not (
            f.chosen.startswith(("build ", "repair ", "carry ", "drink", "order six"))
            and w.day >= f.reviewed + 2
        )
    ):
        return
    if signature != f.signature:
        f.attempts = 0
    f.signature = signature
    f.reviewed = w.day
    f.attempts += 1
    choice = ranked[0]
    question = ""
    difficult = len(ranked) > 1 and (
        any(option.startswith(("try stealing", "report ", "propose delegate ")) for option in ranked)
        or abs(options[choice] - options[ranked[1]]) <= 6
        or (
            (
                choice in {"arrange an inheritance", "seek civilian work"}
                or choice.startswith(
                    ("file a claim on ", "invite a successor for ", "seek command under ")
                )
            )
            and not f.obstacle
        )
    )
    presented: list[str] = []
    if difficult and w.local:
        presented = shortlist({k: options[k] for k in ranked}, "keep my present routine")
        q = Question(
            actor=n,
            role="judgment",
            goal=f"My priority is {f.aim}. Choose what to do.",
            facts=[
                f"I am {p.age}, working as {p.work}. I have {p.coins} coins. I am owed {p.arrears}.",
                f"I have {len(p.known_children)} children. I owe {sum(p.known_debts.values())} coins.",
                comparison("My purse", p.coins, "My total debts", sum(p.known_debts.values())),
                comparison("Meals stored", p.inventory.get("food", 0), "One day's meals", 3),
                f"My strongest present need is {max(p.needs, key=p.needs.__getitem__)}.",
                *([f"Previous difficulty: {f.obstacle}"] if f.obstacle else []),
                *(
                    ["I heard that the treasury could not pay my relief claim this week."]
                    if p.hunger and politics.unfunded_relief(w, n)
                    else []
                ),
                *p.readings.values(),
                *(a.reason for k, a in observed.items() if k in presented),
                *reasons(p, w.day),
                *(
                    [
                        f"My hunger is {p.hunger}. My thirst is {p.thirst}. My attitude to risk is {p.traits.get('risk', 50)} out of 100. I value honesty at {p.traits.get('honesty', 50)} out of 100.",
                        *[
                            m.text
                            for m in recall(
                                p,
                                w.at,
                                topic=f.aim,
                                limit=4,
                                context=situation(w, n),
                                kinds=frozenset(
                                    {
                                        "teaching",
                                        "care",
                                        "theft",
                                        "betrayal",
                                        "aid",
                                        "harm",
                                        "agreement",
                                        "contract",
                                    }
                                ),
                            )
                        ],
                    ]
                    if w.edition == "E2"
                    else []
                ),
            ],
            options=presented,
            seed=w.seed,
        )
        choice = presented[decide(w, ask, q).choice - 1]
        question = q.key()
    if choice == "keep my present routine":
        for option in presented or ranked:
            if option in opportunities and opportunities[option].grounds:
                p.considered[option] = opportunities[option].grounds
            elif reason := evidence(w, n, option):
                p.considered[option] = reason
    f.chosen = choice
    for action, value in options.items():
        observed.setdefault(action, Alternative(reason=f.aim, score=value))
    review = Comparison(
        options=observed,
        choice=choice,
        routine="keep my present routine",
        judgment="local" if question else "policy",
        presented=presented,
    )
    src = w.emit(
        n,
        "deliberation" if question else "decision",
        f"{n} weighed {', '.join(ranked)} and chose to {choice}. Priority was {f.aim}.",
        causes=[
            *because,
            f.source,
            p.development.source,
            politics.unfunded_relief(w, n) if p.hunger else 0,
        ],
        changes=options,
        influences=valuation.effects,
        choice=choice,
        audience=[],
        channel="inference",
        comparison=review,
    )
    f.source = src
    saved = w.cause
    w.cause = src
    try:
        if selected := opportunities.get(choice):
            approaches.pursue(w, choice, selected, src, submit=submit, ask=ask)
            if selected.grounds:
                p.considered[choice] = selected.grounds
            f.obstacle = ""
        else:
            f.obstacle = implement(w, n, choice, submit=submit)
        if not f.obstacle and choice.startswith("apply for "):
            p.considered[choice] = evidence(w, n, choice)
    except Invalid as exc:
        f.obstacle = str(exc)
    finally:
        w.cause = saved
    # Retain the reason to look again. A refusal or a chosen alternative must stand.
    f.awaiting = {
        label: a.contact
        for label, a in observed.items()
        if a.contact
        and (a.excluded in {"unavailable", "unreachable"} or choice == label and f.obstacle)
        and a.contact not in p.losses
        and not free_listener(w, n, a.contact)
    }
    if f.obstacle:
        f.status = "dormant" if f.attempts >= 3 else "blocked"
        f.next_review = w.day + 7
        w.emit(n, "obstacle", f.obstacle, causes=[src])
    else:
        f.status = (
            "resting"
            if choice == "keep my present routine"
            else ("scheduled" if n in w.tasks else "acted")
        )
        if (
            choice.startswith(("inspect the survey of ", "repay "))
            or choice == "buy a board for the waterworks"
        ):
            f.next_review = w.day + 1


def relief_options(w: World, n: str) -> dict[str, int]:
    """Eligible choices from the same assessment used for action."""
    return {
        label: a.assessment.score
        for label, a in remedies.offers(w, n).items()
        if a.assessment.score is not None
    }


def evidence(w: World, n: str, choice: str) -> str:
    """A changed menu alone does not reopen a personal commitment."""
    p = w.people[n]
    if choice.startswith("report "):
        suspect = choice[7:].removesuffix(" to the chair")
        return str(politics.fresh_evidence(w, n, suspect))
    if choice == "arrange an inheritance":
        return str(
            (
                sorted(k for k in p.known_children if k not in p.losses),
                p.known_partner,
                p.health < 45,
                p.home,
                len(p.known_debts),
            )
        )
    if choice.startswith(("file a claim on ", "inspect the survey of ")):
        key = choice.removeprefix("file a claim on ").removeprefix("inspect the survey of ")
        return str((p.town, p.site, p.readings.get(key), w.civic.leaders[p.town]))
    if choice.startswith("apply for "):
        return discovery.basis(w, n, choice.removeprefix("apply for "))
    if choice in {"seek civilian work", "use my strongest trade"}:
        return str(
            (
                p.work,
                p.town,
                p.arrears // 30,
                p.coins < 8,
                max(p.skills, key=p.skills.__getitem__, default=""),
            )
        )
    return ""


def official_choice(
    w: World,
    ask: Ask,
    n: str,
    topic: str,
    options: list[str],
    facts: list[str],
    policy: int,
    signature: str,
    *,
    evidence: tuple[int, ...] = (),
) -> int:
    key = topic + " assessment " + w.people[n].town
    if w.signatures.get(key) == signature:
        return -1
    p = w.people[n]
    goal = f"My aim is {p.goal or 'security'}. Protect people in my care while weighing the cost to their livelihoods. Choose what to do."
    facts = [
        *facts,
        f"My tolerance for risk is {p.traits.get('risk', 50)} out of 100. My empathy is {p.traits.get('empathy', 50)}.",
    ]
    previous = p.considered.get(topic)
    if previous:
        facts.append(f"My last response to this issue was to {previous}.")
    if w.local:
        q = Question(actor=n, role="judgment", options=options, facts=facts, goal=goal)
        policy = decide(w, ask, q).choice - 1
    w.signatures[key] = signature
    p.considered[topic] = options[policy]
    source = w.emit(
        n,
        "deliberation" if w.local else "decision",
        f"{n} weighed {', '.join(options)} and chose to {options[policy]}. Priority was {goal} {' '.join(facts)}",
        audience=[],
        changes={option: int(i == policy) for i, option in enumerate(options)},
        causes=list(evidence),
        choice=options[policy],
    )
    if topic == "supply":
        w.emit(
            n,
            "supply decision",
            f"{n} chose to {options[policy]}.",
            audience=[],
            causes=[source],
            changes={"stock": w.economy.stock[p.town + " market"]["grain"]},
        )
    return source if policy == 0 else 0


def water_review(w: World, town: str, ask: Ask, *, submit: Submit) -> None:
    from .sources import priority

    n = w.civic.leaders.get(town, "")
    people = max(1, w.economy.markets[town].needs["food"] // 4)
    if priority(w, town):
        w.signatures.pop("water assessment " + town, None)
        return
    if (
        n == w.player
        or n in w.tasks
        or not capable_adult(w, town, n)
        or not at_service(w, n, "council")
    ):
        return
    water = directions.latest(w, n, "water")
    if not water or water.day != w.day:
        return
    if water.available > 2 * people:
        w.signatures.pop("water assessment " + town, None)
        return
    p = w.people[n]
    critical = water.available < people
    source = official_choice(
        w,
        ask,
        n,
        "water",
        ["reserve drinking water for thirty days", "retain open use"],
        [
            f"I chair {town}. I last saw {water.available} unclaimed measures at the spring today for {people} residents.",
            "Each needs a drink daily. Work can exhaust the spring before everyone drinks. Priority can reduce baking and harvests.",
        ],
        0 if critical or p.traits.get("empathy", 50) + p.traits.get("diligence", 50) > 75 else 1,
        str((n, critical, water.available == 0)),
        evidence=(water.source,),
    )
    if source > 0:
        submit(w, Task(actor=n, verb="reserve", item="water", decision=source))


def market_review(w: World, ask: Ask, *, submit: Submit) -> None:
    """Every runtime sees the same turning points, with explicit jurisdiction."""
    for town in w.towns:
        water_review(w, town, ask, submit=submit)
        supply_review(w, town, ask, submit=submit)


def supply_review(w: World, town: str, ask: Ask, *, submit: Submit) -> None:
    """A review requires the appointed person's access to the sales records."""
    e = w.economy
    market = e.markets[town]
    n = market.delegate
    if n == w.player or n in w.tasks or not freight.authorized(w, town):
        return
    shop = town + " market"
    stock = e.stock[shop]
    grain = stock["grain"]
    target = freight.grain_target(w, town)
    if grain >= target or w.civic.service.get("grain " + town):
        w.signatures.pop("supply assessment " + town, None)
        return
    purse = e.cash[shop]
    lane = e.land[town]
    supply = freight.assess(w, shop, "grain", observer=n)
    gap = max(0, target - grain - supply.pending)
    toll = w.civic.toll.get(town, 0)
    cost = freight.import_price("grain", min(gap, lane.capacity)) + toll if gap else 0
    pop = max(1, market.needs["food"] // 4)
    ready = stock["food"]
    inventory = grain + stock["flour"] + stock["fish"]
    days = (ready + inventory * 3) // (3 * pop)
    prior = [x for x in market.production if x.at // DAY == w.day - 1 and "food" in x.received]
    supplied = sum(x.received["food"] for x in prior)
    unmet = market.unmet.get("food", 0)
    urgent = days <= lane.travel_days + 4  # Next dispatch, storm delay and one processing day.
    closed = freight.closed(w, "outside", "grain")
    payroll = sum(e.arrears.get(shop, {}).values())
    small = freight.import_price("grain", min(6, gap)) + toll if gap else 0
    # Changes in danger and physical feasibility justify a fresh review.
    sig = str(
        (
            n,
            grain == 0,
            purse >= cost,
            purse >= small,
            purse - cost >= payroll,
            closed,
            urgent,
            days <= lane.travel_days,
            not gap,
            supply.evidence,
            supply.awaiting,
            supply.due_by(w.at, w.at + days * DAY),
            any(x.due is not None and x.due < w.at for x in supply.dispatched),
            ready == 0 and days == 0,
            unmet > 0,
            ready + supplied < 3 * pop,
        )
    )
    if w.signatures.get("supply assessment " + town) == sig:
        return
    impending = (
        "Waiting risks severe harm before the next delivery."
        if urgent
        else "There is time to reconsider."
    )
    facts = [
        f"I manage {town}'s market for {pop} residents. We have {grain} grain against a reserve target of {target}.",
        f"We have {ready} portions and sold {market.last.get('food', 0)} recently. With milling, fuel and water, supplies may last {ready // (3 * pop)} to {days} days. {impending}",
        f"The market left {unmet} portions unfilled. "
        + (
            f"Yesterday the market received {supplied} portions from local work."
            if prior
            else "There is no entry for food produced yesterday."
        )
        + " Today's output is uncertain.",
        supply.describe(w.at, "grain"),
        f"The market has {purse} coins and owes {payroll} in wages. Six measures or the remaining deficit cost {small}. The next full lot costs {cost}, leaving {purse - cost}.",
        f"A standing order fills only the deficit for 30 days, at most {lane.capacity} daily, taking {lane.travel_days} to {lane.travel_days + 2} days in transit. Outside stock is uncertain. "
        + ("The route is currently blocked." if closed else "The route is open."),
        "Waiting preserves the present arrangements. No extra shipments will be ordered.",
    ]
    buy = freight.willing(w, town) and (urgent or purse - cost >= payroll)
    source = official_choice(
        w,
        ask,
        n,
        "supply",
        ["authorize outside grain purchases", "retain the usual arrangements"],
        facts,
        0 if buy else 1,
        sig,
        evidence=(*(x.event for x in prior), *supply.evidence),
    )
    if source > 0:
        submit(w, Task(actor=n, verb="reserve", item="grain", decision=source))
