"""Goal pursuit uses changed personal evidence. Stable lives may go years without a new plan."""

from __future__ import annotations

from . import freight, politics
from .accounts import transfer
from .decisions import MARKET_MODEL, Ask, Question, balance, comparison, decide
from .production import TRIALS, trade
from .state import Person, Pursuit, World


def motives(w: World, p: Person) -> dict[str, int]:
    obligations = sum(p.debts.values())
    contact = max(p.contacts.values(), default=p.household_since)
    income = p.inventory.get("food", 0)
    return {
        "survival": min(100, p.hunger * 12 + max(0, 80 - p.health) + max(0, 3 - income) * 10),
        "family": min(
            100,
            p.grief
            + 10 * int(bool(p.partner))
            + 15 * sum(w.people[x].age < 16 and w.people[x].alive for x in p.children),
        ),
        "belonging": min(100, max(0, w.day - contact) * p.traits.get("sociability", 50) // 14),
        "security": min(100, max(0, 15 - p.coins) * 3 + obligations + p.arrears),
        "autonomy": min(100, p.traits.get("ambition", 50) // 2 + p.arrears),
        "curiosity": p.traits.get("curiosity", 50) // 2 + int(p.apprentice != "") * 15,
    }


def alternatives(w: World, n: str) -> dict[str, int]:
    p = w.people[n]
    needs = p.needs
    res = {"keep my present routine": 25}
    craft = trade(p.work)
    if (
        p.labor >= 3
        and craft in TRIALS
        and p.skills.get(craft, 0)
        and p.inventory.get(TRIALS[craft], 0) > 1
        and craft not in w.economy.methods.get(n, [])
        and p.traits.get("curiosity", 0) > 60
        and p.hunger == 0
    ):
        res["try improving " + craft] = needs["curiosity"] + p.aptitude.get(craft, 0) // 5
    if craft == "fish" and "lease" in w.civic.records:
        holder = w.civic.custody["lease"]
        if holder == n and p.age >= 55 and not w.civic.service.get("handover"):
            res["invite a successor"] = 60 + p.age // 3
        elif (
            holder != n
            and p.age >= 18
            and p.skills.get("fish", 0) > 0
            and ("crew" in p.goal or not holder)
        ):
            res["seek command of the boat"] = 55 + p.traits.get("ambition", 50) // 4
    if needs["security"] and p.debts and p.coins > 5:
        res["repay a creditor"] = p.traits.get("honesty", 50) + p.coins // 3
    if p.arrears >= 15 and p.work in politics.GUARDS:
        res["seek civilian work"] = (
            p.arrears + p.traits.get("independence", 50) - p.traits.get("loyalty", 50) // 2
        )
    if w.edition == "E2":
        if p.hunger >= 5 and not p.inventory.get("food") and p.traits.get("risk", 50) >= 55:
            candidates = [
                k
                for k in p.contacts
                if k in politics.local(w, p.town) and k != n and w.people[k].age >= 18
            ]
            if candidates:
                k = min(candidates, key=lambda k: p.reputation.get(k, 0))
                res["try stealing a meal from " + k] = max(
                    1, needs["survival"] + p.traits.get("risk", 50) // 3 - p.traits.get("honesty", 50)
                )
        for k in w.civic.suspicion.get(n, {}):
            if (
                k != n
                and k in politics.local(w, p.town)
                and k not in w.civic.imprisoned
                and w.civic.leaders[p.town]
            ):
                res["report " + k + " to the chair"] = p.traits.get("honesty", 50) + max(
                    0, -p.reputation.get(k, 0)
                )
                break
    if p.hunger >= 3 and w.civic.leaders[p.town]:
        res["petition for relief"] = 40 + p.hunger * 5
    if w.blocked.get("road", 0) > w.day and w.civic.leaders[p.town]:
        res["petition for road repairs"] = p.traits.get("diligence", 40)
    if (
        "restitution" in p.goal
        and "old pasture" in w.economy.fields
        and w.economy.fields["old pasture"].owner != n
    ):
        res["file the land claim" if "pasture" in p.known_docs else "inspect the survey"] = 70
    if p.age >= 55 and any(w.people[k].alive for k in p.children) and not p.will:
        res["arrange an inheritance"] = 40 + p.age // 2
    if (
        p.age < 30
        and p.arrears == 0
        and p.work not in politics.GUARDS
        and (
            "soldier" in p.goal
            or "guard" in p.goal
            or (p.traits.get("ambition", 50) >= 87 and p.coins < 8)
        )
    ):
        res["seek a guard post"] = p.traits.get("risk", 50) + 10
    if p.age <= 60 and p.skills and p.arrears == 0:
        best = max(p.skills, key=p.skills.__getitem__)
        if best != trade(p.work) and p.skills[best] > p.skills.get(trade(p.work), 0) + 1:
            res["use my strongest trade"] = 40 + needs["autonomy"]
    if p.age >= 18 and p.coins >= 35 and needs["belonging"] > 50:
        res["support a common table"] = p.traits.get("empathy", 50)
    return res


def implement(w: World, n: str, choice: str) -> str:
    from . import exchange, kin

    p = w.people[n]
    if choice.startswith("try stealing"):
        politics.perform(w, n, "steal", "food", choice.removeprefix("try stealing a meal from "), 1)
    elif choice.startswith("report "):
        other = choice[7:].removesuffix(" to the chair")
        politics.perform(w, n, "denounce", "", other, 1)
        politics.petition(w, n, "complaint", other)
    elif choice.startswith("try improving "):
        from .production import experiment

        experiment(w, n, choice.split()[-1])
    elif choice in {"invite a successor", "seek command of the boat"}:
        politics.perform(w, n, "nominate", "", n if choice.startswith("seek") else "", 1)
    elif choice == "repay a creditor":
        k = max(p.debts, key=p.debts.__getitem__)
        amount = min(p.debts[k], p.coins - 5)
        if not w.people[k].alive or not kin.near(w, n, k) or amount < 1:
            return "The creditor is out of reach."
        exchange.repayment(w, n, k, amount)
    elif choice == "arrange an inheritance":
        heirs = [k for k in p.children if kin.near(w, n, k)]
        if not heirs:
            return "No child is close enough to hear my will."
        kin.bequeath(w, n, max(heirs, key=lambda k: p.reputation.get(k, 0)))
    elif choice == "inspect the survey":
        politics.perform(w, n, "inspect", "pasture", "", 1)
    elif choice.startswith("petition") or choice == "file the land claim":
        subject = "road" if "road" in choice else "relief" if "relief" in choice else "pasture"
        politics.petition(w, n, subject, w.civic.leaders[p.town])
    elif choice == "support a common table":
        transfer(w, n, p.town + " market", "coins", 3)
        w.emit(n, "gift", f"{n} puts three coins towards the market stores.", public=True)
    elif choice != "keep my present routine":
        job = "porter"
        if choice == "seek a guard post":
            if w.treasury[p.town] < 60:
                return "There is no funded post."
            job = "guard"
        elif choice == "use my strongest trade":
            from .production import JOBS

            skill = max(p.skills, key=p.skills.__getitem__)
            job = next(
                (k for k, v in JOBS.items() if v == skill and k not in {"skipper", "captain"}),
                "laborer",
            )
        p.prior_work, p.work = p.work, job
        w.emit(
            n,
            "livelihood",
            f"{n} left work as a {p.prior_work} to be a {job}.",
            public=True,
            causes=list(p.learned_from.values())[-1:],
        )
    return ""


def review(w: World, n: str, ask: Ask) -> None:
    from .state import Invalid

    p = w.people[n]
    if p.age < 18 or n == w.player or n in w.travel or n in w.civic.imprisoned:
        return
    f = p.focus
    if not f or f.aim != (p.goal or "keep the household secure"):
        f = p.focus = Pursuit(aim=p.goal or "keep the household secure", source=p.formation)
    if f.next_review > w.day and p.arrears < 15 and not (w.edition == "E2" and p.hunger >= 5):
        return
    p.needs = motives(w, p)
    options = alternatives(w, n)
    ranked = sorted(options, key=options.__getitem__, reverse=True)
    f.next_review = w.day + (7 if p.hunger or f.obstacle else 60)
    signature = str(
        (
            ranked,
            p.town,
            p.work,
            bool(p.arrears),
            p.coins >= sum(p.debts.values()) if p.debts else False,
            bool(p.debts),
            p.will,
        )
    )
    if signature == f.signature and (not f.obstacle or f.attempts >= 3):
        return
    if signature != f.signature:
        f.attempts = 0
    f.signature = signature
    f.reviewed = w.day
    f.attempts += 1
    choice = ranked[0]
    question = ""
    difficult = len(ranked) > 1 and (
        any(option.startswith(("try stealing", "report ")) for option in ranked)
        or abs(options[choice] - options[ranked[1]]) <= 6
        or (
            choice
            in {
                "arrange an inheritance",
                "file the land claim",
                "seek civilian work",
                "invite a successor",
                "seek command of the boat",
            }
            and not f.obstacle
        )
    )
    if difficult and w.local:
        q = Question(
            actor=n,
            role="judgment",
            goal=f"My priority is {f.aim}. Choose what to do.",
            facts=[
                f"I am {p.age}, working as {p.work}. I have {p.coins} coins. I am owed {p.arrears}.",
                f"I have {len(p.children)} children. I owe {sum(p.debts.values())} coins.",
                comparison("My purse", p.coins, "My total debts", sum(p.debts.values())),
                comparison("Meals stored", p.inventory.get("food", 0), "One day's meals", 3),
                f"My strongest present need is {max(p.needs, key=p.needs.__getitem__)}.",
                *([f"Previous difficulty: {f.obstacle}"] if f.obstacle else []),
                *p.readings.values(),
                *(
                    [
                        f"I missed {p.hunger} meals. My attitude to risk is {p.traits.get('risk', 50)} out of 100. I value honesty at {p.traits.get('honesty', 50)} out of 100.",
                        *[
                            m.text
                            for m in p.memories[-2:]
                            if m.kind in {"teaching", "care", "theft", "betrayal", "aid", "harm"}
                        ],
                    ]
                    if w.edition == "E2"
                    else []
                ),
            ],
            options=ranked,
            seed=w.seed,
        )
        choice = ranked[decide(w, ask, q).choice - 1]
        question = q.key()
    f.chosen = choice
    src = w.emit(
        n,
        "deliberation" if question else "decision",
        f"{n} weighed {', '.join(ranked)} and chose to {choice}. Priority was {f.aim}.",
        causes=[f.source],
        changes=options,
        audience=[],
    )
    f.source = src
    saved = w.cause
    w.cause = src
    try:
        f.obstacle = implement(w, n, choice)
    except Invalid as exc:
        f.obstacle = str(exc)
    finally:
        w.cause = saved
    if f.obstacle:
        f.status = "dormant" if f.attempts >= 3 else "blocked"
        f.next_review = w.day + 7
        w.emit(n, "obstacle", f.obstacle, causes=[src])
    else:
        f.status = "resting" if choice == "keep my present routine" else "acted"
        if choice in {"inspect the survey", "repay a creditor"}:
            f.next_review = w.day + 1


def market_review(w: World, ask: Ask) -> None:
    """Let a named merchant reconsider at a local shortfall, then again at exhaustion."""
    if w.model != MARKET_MODEL or not w.local:
        return
    e = w.economy
    for town in w.towns:
        n = e.markets[town].delegate
        if not n or n == w.player or n not in politics.local(w, town) or n in w.civic.imprisoned:
            continue
        key = "supply assessment " + town
        shop = town + " market"
        stock = e.stock[shop]["grain"]
        target = freight.grain_target(w, town)
        if stock >= target or w.civic.service.get("grain " + town):
            w.signatures.pop(key, None)
            continue
        purse = e.cash[shop]
        capacity = e.land[town].capacity
        cost = freight.import_price("grain", capacity) + w.civic.toll.get(town, 0)
        signature = str((n, stock == 0, purse >= cost))
        if w.signatures.get(key) == signature:
            continue
        p = w.people[n]
        options = ["authorize outside grain purchases", "retain the usual arrangements"]
        q = Question(
            actor=n,
            role="judgment",
            options=options,
            goal=f"My personal aim is {p.goal or 'security'}. As merchant I weigh local food security against the cost and risk of importing. What shall I do?",
            facts=[
                f"In {town} I manage the market. Its stores hold {stock} grain against a reserve target of {target}.",
                f"The market has {e.stock[shop]['food']} prepared portions and {purse} coins.",
                f"My empathy is {p.traits.get('empathy', 50)} out of 100. My tolerance for risk is {p.traits.get('risk', 50)} out of 100.",
                f"A standing order tries to fill only the deficit, up to {capacity} grain per day for 30 days, with at least {e.land[town].travel_days} days in transit. Supply and delivery are uncertain.",
                f"One full shipment costs {cost} coins including tolls. At most {30 * cost} coins for 30 shipments.",
                balance(purse, 30 * cost, 0, "coins"),
                "Keeping the current arrangements adds no spending or extra shipments.",
            ],
        )
        choice = options[decide(w, ask, q).choice - 1]
        w.signatures[key] = signature
        src = w.emit(
            n,
            "supply decision",
            f"{n} weighed {' or '.join(options)} and chose to {choice}.",
            audience=[],
            changes={"stock": stock, "target": target, "purse": purse, "full lot cost": cost},
        )
        if choice == options[0]:
            freight.commission(w, n, True, src)
