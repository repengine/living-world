"""Responses to a shortage, using only terms the person can see or remember."""

from ..domain.deliberation import Alternative
from ..domain.presence import can_address, capable_adult
from ..domain.state import Invalid, Task, World
from . import approaches, freight, journeys, politics, prices, surveys, water
from .proposals import Opportunity


def supplies(w: World, n: str, verb: str, kind: str) -> list[Task]:
    """A purchase can lead to work, subject to rechecking the need on return."""
    [item] = water.materials(verb)
    price = prices.estimate(w, n, item)
    if not price:
        raise Invalid("I have not seen the price of the supplies.")
    return [Task(actor=n, verb="buy", item=item, limit=price), Task(actor=n, verb=verb, item=kind)]


def _offer(w: World, actions: list[Task], value: int, reason: str, basis: list[int]) -> Opportunity:
    task = actions[0]
    option = Alternative(reason=reason, action=task.verb, score=value, basis=sorted(set(basis) - {0}))
    if task.verb == "drink":
        return Opportunity(task, option, "")
    stops = [journeys.destination(w, a) for a in actions]
    return approaches.assess(w, task, option, stops)


def _water(w: World, n: str) -> dict[str, Opportunity]:
    p = w.people[n]
    town = p.town
    upkeep = surveys.maintenance(w, n)
    dry = surveys.expected(w, n, "water") < w.economy.markets[town].needs["food"] // 2
    if not (
        p.thirst or dry or any(job.method == "build" and job.contributed for job in upkeep.values())
    ):
        return {}
    report = surveys.report(w, n, "water")
    basis = [report.source] if report else []
    reason = "I expect little water at the source." if dry else "I need to secure water."
    options = {}
    if dry and not water.priority(w, town) and n != w.civic.leaders[town]:
        claim = Task(actor=n, verb="petition", item="water", target=w.civic.leaders[town])
        options["petition for water"] = _offer(w, [claim], 63 + min(20, 5 * p.thirst), reason, basis)
    diligence = 55 + p.traits.get("diligence", 50) // 4
    for move in water.water_options(w, n):
        verb, _, item = move.partition(" ")
        if verb in {"carry", "drink"} and (p.thirst or dry):
            score = 80 if p.thirst else 39
        elif verb in {"prospect", "build", "repair"}:
            score = diligence
        else:
            continue
        options[move] = _offer(w, [Task(actor=n, verb=verb, item=item)], score, reason, basis)
    for kind, job in upkeep.items():
        board = prices.known(w, n)
        [item] = water.materials(job.method)
        if p.inventory.get(item) or not board or prices.sold_out(w, n, item):
            continue
        price = board.prices.get(item)
        if not price or p.coins < price + 5:
            continue
        label = (
            "buy parts and repair " + kind
            if job.method == "repair"
            else "buy a board for the waterworks"
        )
        detail = f"I saw that the {kind} needed work. The last price I saw for {item} was {price}."
        actions = supplies(w, n, job.method, kind)
        options[label] = _offer(
            w, actions, diligence if job.method == "repair" else 58, detail, [*basis, board.source]
        )
    return options


def offers(w: World, n: str) -> dict[str, Opportunity]:
    p = w.people[n]
    town = p.town
    c = w.civic
    if not capable_adult(w, town, n):
        return {}
    options = _water(w, n)
    if p.hunger < 3:
        return options
    chair = c.leaders[town]
    board = prices.known(w, n)
    empty = prices.sold_out(w, n, "food")
    reason = "I saw the stall was out of food today." if empty else "I am short of meals."
    basis = [board.source] if board else []

    def petition(item: str, score: int, target: str = chair) -> None:
        label = "propose delegate " + target if item == "delegate" else "petition for " + item
        task = Task(actor=n, verb="petition", item=item, target=target)
        options[label] = _offer(w, [task], score, reason, basis)

    if not empty and chair:
        if not politics.unfunded_relief(w, n) and not any(
            o.person == n and o.subject == "relief" for o in c.hearings
        ):
            petition("relief", 40 + p.hunger * 5)
        return options
    if (
        p.labor
        and p.coins >= freight.import_price("grain", 6) + c.toll.get(town, 0)
        and not freight.assess(w, n, "grain", observer=n).pending
    ):
        order = Task(actor=n, verb="order", item="grain", units=6)
        options["order six grain"] = _offer(
            w, [order], 74 + p.traits.get("independence", 50) // 4, reason, basis
        )
    standing = c.service.get("grain " + town)
    if not standing:
        petition("grain", 73 + p.hunger)
        if chair:
            petition("purchase", 59 + p.hunger)
    if not freight.mandated(w, town) or p.hunger >= 8 and not standing:
        petition("accounts", 58)
        merchant = w.economy.markets[town].delegate
        available = [
            k
            for k in p.contacts
            if k != merchant and can_address(w, n, k) and capable_adult(w, town, k)
        ]
        if available:
            who = max(available, key=lambda k: p.reputation.get(k, 0))
            petition("delegate", 62 + p.hunger + p.reputation.get(who, 0) // 4, who)
    return options
