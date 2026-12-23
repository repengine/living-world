"""Named authority, household claims and public accounts. All money flows through remit."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...domain import DAY
from ...mechanics import attempt
from ..living.economy import cash, remit, transform
from ..region.life import market
from ..region.state import COAST, schedule
from . import justice, social
from .material_types import Discrepancy, Mandate

if TYPE_CHECKING:
    from .world import World


def initialize(w: World) -> None:
    m = w.material
    for town in w.stock:
        m.treasury[town] = "Council" if town == COAST else "Court"
        m.tax[town] = 15 if town == COAST else 30
    for key, office in w.offices.items():
        m.mandates[key] = Mandate(
            agent="Gret" if key == "Garrison" else office.chair, purpose=office.mandate, ceiling=180
        )
        m.paid[key] = 0


def permits(w: World, key: str, n: str, right: str = "spend") -> bool:
    office = w.offices[key]
    return bool(
        w.people[n].alive
        and n not in w.material.withdrawn
        and office.permits(n, right)
        and sum(w.people[k].alive for k in office.members) >= office.quorum
    )


def standing(w: World, key: str, amount: int = 0) -> bool:
    m = w.material.mandates[key]
    return (
        m.active
        # Taking over a person suspends their personal routines. A signed public
        # or commercial mandate continues until it lapses or is withdrawn.
        and (key not in w.homes or w.people[m.agent].standing)
        and permits(w, key, m.agent)
        and w.material.paid[key] + amount <= m.ceiling
    )


def pay(w: World, org: str, to: str, amount: int) -> int:
    """Settle only the available portion of a previously authorized expenditure."""
    m = w.material
    amount = min(amount, cash(w, org), m.mandates[org].ceiling - m.paid[org])
    if amount > 0 and standing(w, org, amount) and remit(w, org, to, amount):
        m.paid[org] += amount
        return amount
    return 0


def claim(w: World, org: str, n: str, due: int) -> int:
    m = w.material
    owed = m.wages.setdefault(org, {})
    p = w.people[n]
    owed[n] = owed.get(n, 0) + due
    paid = pay(w, org, n, owed[n])
    p.wage_due += due - paid
    owed[n] -= paid
    if not owed[n]:
        del owed[n]
    return paid


def levy(w: World, town: str) -> None:
    m = w.material
    payer = market(w, town)
    key = m.treasury[town]
    if not standing(w, key) or m.effects.get("rebellion", 0) > w.at:
        return
    base = m.turnover.get(town, 0)
    tax = base * m.tax[town] // 100
    due = m.arrears.get(town, 0) + tax
    collected = pay(w, payer, key, due)
    m.arrears[town] = due - collected
    author = m.mandates[key].agent
    if due:
        w.emit(
            author,
            "levy",
            f"{payer} paid {collected} to {key} on {base} sales. {due - collected} still due.",
            [author, m.mandates[payer].agent],
            changes={"receipts": base, "coins": collected, "assessed": tax, "arrears": due - collected},
        )
    m.turnover[town] = 0
    if key == "Court" and standing(w, "Garrison"):
        amount = pay(w, key, "Garrison", max(0, 64 - cash(w, "Garrison")))
        if amount:
            w.emit(
                author,
                "appropriation",
                f"{author} released {amount} for guard wages.",
                [author, m.mandates["Garrison"].agent],
                changes={"coins": amount},
            )


def household(w: World, key: str) -> None:
    group = w.homes[key]
    chair = w.offices[key].chair
    if not w.people[chair].alive:
        return
    if group.style == "pooled":
        for n in group.members:
            p = w.people[n]
            life = w.lives[n]
            if p.alive and p.standing and p.coins > life.reserve + 9 and remit(w, n, key, 1):
                life.contributions += 1
                w.emit(
                    n,
                    "contribution",
                    f"{n} put one coin into the shared purse.",
                    [n, chair],
                    changes={"coins": -1},
                )
    if w.at // DAY % 7 or not group.lease or group.landlord == chair:
        return
    if not w.people[group.landlord].alive:
        return
    due = group.lease
    paid = pay(w, key, group.landlord, due) if group.style == "pooled" else 0
    if paid < due and w.people[chair].standing:
        extra = min(due - paid, cash(w, chair))
        if remit(w, chair, group.landlord, extra):
            paid += extra
    debts = w.people[chair].debts
    if paid < due:
        debts[group.landlord] = debts.get(group.landlord, 0) + due - paid
    w.emit(
        chair,
        "lease",
        f"{key} paid {paid} of {due} rent to {group.landlord}.",
        [chair, group.landlord],
        changes={"rent": paid, "debt": due - paid},
    )


def accounts(w: World) -> None:
    m = w.material
    for key in m.paid:
        m.paid[key] = 0
    for town in w.stock:
        levy(w, town)
    for key, owed in m.wages.items():
        for n in sorted(owed):
            if not w.people[n].alive:
                continue
            paid = claim(w, key, n, 0)
            if paid:
                w.emit(
                    m.mandates[key].agent,
                    "arrears",
                    f"{key} cleared {paid} of {n}'s overdue wages.",
                    [n, m.mandates[key].agent],
                    [w.people[n].completed_work],
                    {"coins": paid},
                )
    for n, life in w.lives.items():
        if life.pension and w.people[n].alive:
            key = m.treasury[w.people[n].residence]
            paid = claim(w, key, n, life.pension)
            w.emit(
                m.mandates[key].agent,
                "allowance",
                f"{n} received {paid} in support.",
                [n],
                changes={"coins": paid},
            )
    for key in w.homes:
        household(w, key)


def repay(w: World, n: str, to: str, units: int) -> bool:
    debts = w.people[n].debts
    amount = min(units, debts.get(to, 0), cash(w, n))
    if amount <= 0 or not w.people[to].alive or not remit(w, n, to, amount):
        return False
    debts[to] -= amount
    if not debts[to]:
        del debts[to]
    w.emit(
        n, "repayment", f"{n} paid {to} {amount}.", [n, to], changes={"coins": -amount, "debt": -amount}
    )
    return True


def fiscal(w: World, n: str, act: str, key: str, units: int) -> bool:
    if key not in w.offices or key in w.homes or w.offices[key].site != w.people[n].place:
        return False
    office = w.offices[key]
    m = w.material
    if act == "audit":
        if n not in office.members:
            return False
        hidden = [d for d in m.diversions if d.office == key and d.by != n and not d.discovery]
        src = w.emit(
            n,
            "audit",
            f"{n} counted {office.funds} coins at {key}. {len(hidden)} unexplained withdrawals.",
            changes={"coins": office.funds},
        )
        for d in hidden:
            d.discovery = w.emit(
                n,
                "discrepancy",
                f"{key} is missing {d.amount} from {d.by}'s signed account.",
                [n],
                [src, d.source],
                {"missing": d.amount},
            )
            justice.evidence(w, d.by, "diversion", d.discovery, [n])
        return True
    if not permits(w, key, n):
        return False
    if act == "divert":
        if not 0 < units <= 10 or not remit(w, key, n, units):
            return False
        source = w.emit(n, "diversion", f"{n} pocketed {units} from {key}.", changes={"coins": units})
        m.diversions.append(Discrepancy(by=n, office=key, amount=units, source=source))
        return True
    if act == "authorize" and office.chair == n:
        src = w.emit(n, "mandate", f"{n} renewed the standing authority for {key}.")
        m.mandates[key] = Mandate(agent=n, purpose=office.mandate, ceiling=180, source=src)
        return True
    town = w.sites[office.site]
    if key != m.treasury[town] or office.chair != n:
        return False
    if act == "mint" and 0 < units <= 100 and transform(w, n, {"iron": 1}, {}):
        office.funds += units
        m.issued += units
        w.initial_cash += units
        w.emit(
            n,
            "issue",
            f"{n} issued {units} lower-fineness coins from one ingot.",
            changes={"coins": units, "iron": -1},
        )
        return True
    if act == "retire" and 0 < units <= min(m.issued - m.retired, office.funds):
        office.funds -= units
        w.initial_cash -= units
        m.retired += units
        w.emit(
            n,
            "retirement",
            f"{n} took {units} circulating coins out of issue.",
            changes={"coins": -units},
        )
        return True
    if act == "tax" and 0 < units <= 50:
        m.tax[town] = units
        w.emit(
            n,
            "tax",
            f"{n} set the levy on local sales to {units} percent.",
            [n, w.offices[market(w, town)].chair],
            changes={"percent": units},
        )
        return True
    return False


def steal(w: World, n: str) -> bool:
    p = w.people[n]
    town = w.sites[p.place]
    key = market(w, town)
    if p.place != w.offices[key].site or not w.stock[town]:
        return False
    witnesses = social.present(w, n)
    result = (
        attempt(
            w,
            "taking food unnoticed",
            1,
            min(4, len(witnesses)),
            ("slipped away with a meal", "took a meal in sight of others", "failed to get the food"),
        )
        if witnesses
        else None
    )
    taken = int(not result or result.result != "setback")
    p.food += taken
    w.stock[town] -= taken
    seen = [n, *witnesses] if result and result.result != "success" else [n]
    src = w.emit(
        n,
        "theft",
        f"{n} {result.delta if result else 'took an unattended meal'}.",
        seen,
        changes={"food": taken},
        check=result,
    )
    justice.evidence(w, n, "theft", src, seen[1:])
    return True


def resign(w: World, n: str) -> bool:
    p = w.people[n]
    if not p.employment or not p.wage_due:
        return False
    old = p.employment
    p.employment = ""
    p.work = "traveler"
    p.shift = p.home
    p.habits = schedule(p.work, p.age)
    w.material.withdrawn.append(n)
    office = w.offices[old]
    office.delegates.pop(n, None)
    if w.material.mandates[old].agent == n:
        w.material.mandates[old].active = False
    if office.chair == n:
        office.chair = next(
            (k for k in office.members if w.people[k].alive and k not in w.material.withdrawn), n
        )
    src = w.emit(
        n,
        "desertion",
        f"{n} left {old} with {p.wage_due} owed.",
        [n, w.offices[old].chair],
        [p.completed_work],
    )
    justice.evidence(w, n, "desertion", src, [office.chair])
    return True
