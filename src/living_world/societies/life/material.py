"""Life's public interface for work, trade, physical assets and estates."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...domain import DAY, Invalid
from ..living.economy import remit, transform
from ..living.world import title
from ..region.life import market
from ..region.state import H
from . import assets, economy, finance, justice
from .contracts import Intention, Opportunity
from .economy import work as work
from .justice import detained as detained
from .material_types import Material as Material
from .material_types import Observation

if TYPE_CHECKING:
    from .world import World


def initialize(w: World) -> None:
    w.material.base_cash = w.initial_cash
    for n in w.people:
        assets.enroll(w, n)
    assets.initialize(w)
    finance.initialize(w)
    for town in w.stock:
        economy.quote(w, town)


def enroll(w: World, n: str) -> None:
    w.material.base_cash += w.people[n].coins
    assets.enroll(w, n)


def shock(w: World, kind: str, days: int) -> None:
    if kind not in {"war", "rebellion", "blight", "blockade"} or days <= 0:
        raise Invalid("Unknown or unbounded shock")
    w.material.effects[kind] = w.at + days * DAY
    w.emit(
        "",
        "shock",
        f"Controlled {kind} trial for {days} days.",
        [],
        changes={"until": w.material.effects[kind]},
    )


def daily(w: World) -> None:
    m = w.material
    day = w.at // DAY
    if m.last_day >= day:
        return
    m.last_day = day
    for key, t in sorted(w.titles.items()):
        town = w.sites[w.goods[key].site]
        exposed = t.kind in {"vessel", "land", "roof", "dwelling", "livestock", "transport"}
        if exposed or day % 7 == 0:
            wet = w.weather[town] in {"rain", "storm"}
            assets.wear(w, key, w.config.rain_wear if exposed and wet else w.config.ordinary_wear)
    for town in sorted(w.stock):
        economy.spoil(w, town)
        if economy.active(w, "rebellion"):
            m.arrears[town] = m.arrears.get(town, 0) + m.turnover.pop(town, 0) * m.tax[town] // 100
        economy.quote(w, town)
    finance.accounts(w)


def equip(w: World, n: str) -> bool:
    """A confirmed enlistment draws from the same stores as the rest of the town."""
    name = n + " sword"
    if "Garrison" not in w.offices or w.people[n].place != "Keep" or name in w.goods:
        return False
    if not transform(w, "Guild", {"parts": 1, "iron": 1}, {}):
        return False
    src = w.emit(
        n, "equipment", f"{n} drew a service sword at the keep.", changes={"parts": -1, "iron": -1}
    )
    title(w, name, n, "Keep", "sword", [n])
    assets.construct(w, name, "Hal", "smith", src)
    assets.remember(w, n, name, src)
    return True


def hourly(w: World) -> None:
    justice.custody(w)
    if w.freight or w.at >= w.next_ship:
        economy.Industry(w).freight()
    day = w.at // DAY
    m = w.material
    if w.at // H % 24 != 5 or m.last_provision == day:
        return
    m.last_provision = day
    names = sorted(n for n, p in w.people.items() if p.alive and p.standing and not p.destination)
    if not names:
        return
    # Rotate delivery order, protecting against persistent alphabetic priority in shortages.
    start = day % len(names)
    for n in names[start:] + names[:start]:
        p = w.people[n]
        wanted = max(0, 4 - p.food)
        if wanted and not economy.provision(w, n, wanted, w.lives[n].budget):
            m.shortfalls[n] = w.emit(
                n,
                "shortage",
                f"{n} could not obtain the usual meals for {w.lives[n].budget} or less apiece.",
            )
        elif p.food >= 3:
            m.shortfalls.pop(n, None)


def death(w: World, n: str) -> None:
    p = w.people[n]
    m = w.material
    if p.alive or n in m.estates:
        raise Invalid("No open estate")
    family = w.lives[n].household
    candidates = w.homes[family].members if family else []
    heir = next((k for k in candidates if w.people[k].alive), "")
    m.estates[n] = heir
    if heir:
        successor = w.people[heir]
        coins = p.coins
        remit(w, n, heir, coins)
        src = w.emit(
            heir,
            "estate",
            f"{heir} succeeded to {n}'s property and obligations.",
            [heir],
            changes={"food": p.food, "coins": coins, "arrears": p.wage_due},
        )
        successor.food += p.food
        successor.tools += p.tools
        successor.materials += p.materials
        successor.wage_due += p.wage_due
        p.food = p.tools = p.materials = p.wage_due = 0
        for claims in m.wages.values():
            if n in claims:
                claims[heir] = claims.get(heir, 0) + claims.pop(n)
        for name, q in w.people.items():
            if n in q.debts:
                amount = q.debts.pop(n)
                if name != heir:
                    q.debts[heir] = q.debts.get(heir, 0) + amount
        for lender, amount in p.debts.items():
            if lender != heir:
                successor.debts[lender] = successor.debts.get(lender, 0) + amount
        p.debts.clear()
        for item, units in w.inventories[n].copy().items():
            economy.move(w, n, heir, item, units)
        for lot in w.freight:
            if lot.receiver == n:
                lot.receiver = heir
        for key, a in w.goods.items():
            if a.owner == n:
                a.owner = heir
            if a.keeper == n:
                a.keeper = heir
            if n in w.titles[key].users:
                users = w.titles[key].users
                users.remove(n)
                if heir not in users and a.owner == heir:
                    users.append(heir)
            if a.owner == heir and key not in m.observations[heir]:
                m.observations[heir][key] = Observation(
                    at=w.at, source=src, detail=f"Inherited {key}, condition unknown", condition=-1
                )
        for group in w.homes.values():
            if group.landlord == n:
                group.landlord = heir
        for page in w.pages:
            if page.owner == n:
                page.owner = heir
    else:
        w.emit("", "estate", f"No living household claimant for {n}. Estate held.", [])
    for key, office in w.offices.items():
        office.delegates.pop(n, None)
        if m.mandates[key].agent == n:
            m.mandates[key].active = False
        if office.chair != n:
            continue
        replacement = next(
            (
                k
                for k in office.members
                if w.people[k].alive and k not in m.withdrawn and w.people[k].age >= 16
            ),
            "",
        )
        if replacement:
            office.chair = replacement
            w.emit(
                replacement,
                "succession",
                f"{replacement} is acting chair of {key}. Existing personal mandates require renewal.",
                [k for k in office.members if w.people[k].alive],
            )
    if n in w.partners:
        peer = w.partners.pop(n)
        del w.partners[peer]


def options(w: World, n: str) -> list[Opportunity]:
    p = w.people[n]
    if not p.alive:
        return []
    m = w.material
    town = w.sites[p.place]
    key = market(w, town)
    site = w.offices[key].site
    inv = w.inventories[n]
    offers: list[Opportunity] = []

    def offer(
        kind: str,
        item: str = "",
        score: int = 10,
        *,
        target: str = "",
        at: str = "",
        units: int = 1,
        price: int = 0,
        hours: int = 1,
        familiar: bool = False,
    ) -> None:
        offers.append(
            Opportunity(
                kind=kind,
                item=item,
                target=target,
                site=at or p.place,
                units=units,
                price=price,
                hours=hours,
                familiar=familiar,
                owner="material",
                score=score,
            )
        )

    prices = m.prices[town]
    if p.food < 3 or not p.standing:
        price = prices["food"]
        if p.coins >= price:
            offer(
                "buy",
                "food",
                80 if p.food == 0 else 30,
                at=site,
                units=min(4 - p.food, p.coins // price) if p.food < 3 else 1,
                price=price,
                familiar=p.standing and price <= w.lives[n].budget,
            )
        if p.food <= 1 and p.coins < price and p.age >= 12:
            offer("steal", "food", 25, at=site)
    if p.age < 12:
        return offers
    needs = set()
    for asset, known in sorted(m.observations[n].items()):
        location = w.goods[asset].site
        if w.sites[location] != town:
            continue
        if known.condition < 0 or known.at + 7 * DAY < w.at or not p.standing:
            offer("inspect", asset, 12, at=location, familiar=True)
        # Condition is the person's dated observation, never a remote live query.
        if 0 <= known.condition < 80 and asset not in w.reservations:
            if inv.get("parts", 0):
                offer("repair", asset, 35 if known.condition < 50 else 12, at=location, hours=2)
            else:
                needs.add("parts")
    idea = assets.idea(w, n)
    if idea:
        _, item, method = idea
        if inv.get(item, 0):
            offer("experiment", method, 16, hours=2)
        else:
            needs.add(item)
    if p.employment:
        for domain in ("archery", "swordsmanship"):
            offer("practice", domain, 13, at=p.shift, familiar=True)
        if p.wage_due:
            offer("resign", target=p.employment)
    for creditor, debt in sorted(p.debts.items()):
        if p.coins and debt > 0:
            offer("repay", target=creditor, units=min(debt, p.coins))
    for org, office in sorted(w.offices.items()):
        if org in w.homes or n not in office.members or n in m.withdrawn:
            continue
        offer("audit", target=org, at=office.site)
        if not finance.permits(w, org, n):
            continue
        offer("divert", target=org, at=office.site, units=5)
        if n == office.chair and not m.mandates[org].active:
            offer("authorize", target=org, at=office.site)
        if org == m.treasury[town] and n == office.chair:
            offer("tax", target=org, at=office.site, units=20 if m.tax[town] != 20 else 25)
            if m.issued > m.retired:
                offer(
                    "retire",
                    target=org,
                    at=office.site,
                    units=min(10, m.issued - m.retired),
                )
            if inv.get("iron", 0):
                offer("mint", target=org, at=office.site, units=100)
            else:
                needs.add("iron")
        if org == key:
            offer("order", "oak", target=key, at=site, units=6, price=12)
    for item in sorted(needs):
        if m.listings[town].get(item, 0) and p.coins >= prices[item]:
            offer("buy", item, 17, at=site, price=prices[item], familiar=p.standing and item == "parts")
    for item, units in sorted(inv.items()):
        if units and item in prices:
            offer("sell", item, at=site, units=min(3, units), price=max(1, prices[item] - 1))
    return offers + justice.options(w, n)


def apply(w: World, n: str, action: Intention) -> None:
    a = action
    p = w.people[n]
    if not p.alive or a.site and a.site != p.place:
        raise Invalid("Not present for that work")
    match a.kind:
        case "ambush" | "investigate" | "arrest" | "report" | "counterfeit":
            ok = justice.apply(w, n, a)
        case "inspect":
            ok = assets.observe(w, n, a.item, a.cause)
        case "repair":
            ok = assets.repair(w, n, a.item)
        case "experiment":
            ok = assets.experiment(w, n, a.item)
        case "buy" | "sell":
            ok = economy.purchase(w, n, a.kind == "buy", a.item, a.units, a.price)
        case "repay":
            ok = finance.repay(w, n, a.target, a.units)
        case "steal":
            ok = a.item == "food" and finance.steal(w, n)
        case "resign":
            ok = finance.resign(w, n)
        case "practice":
            ok = bool(p.employment and a.item in {"archery", "swordsmanship"} and p.place == p.shift)
            if ok:
                condition = w.weather[w.sites[p.place]]
                src = w.emit(n, "practice", f"{n} worked on {a.item} drills in {condition} conditions.")
                assets.feedback(w, n, a.item, condition + " drill", 2 + int(condition == "wind"), src)
        case "order":
            key = market(w, w.sites[p.place])
            ok = (
                a.target == key
                and w.offices[key].site == p.place
                and finance.permits(w, key, n)
                and a.item == "oak"
                and a.price == a.units * 2
                and economy.Industry(w).shipment("Mainland", key, a.item, a.units, a.price, 36, n)
            )
        case _:
            ok = finance.fiscal(w, n, a.kind, a.target, a.units)
    if not ok:
        raise Invalid("Terms, supplies or authority no longer available")


def check(w: World) -> None:
    m = w.material
    if (
        w.initial_cash != m.base_cash + m.issued + m.counterfeit - m.retired
        or min(m.issued, m.counterfeit, m.retired, m.issued - m.retired) < 0
    ):
        raise Invalid("Unaccounted currency")
    if (
        m.works.keys() != w.titles.keys()
        or m.skills.keys() != w.people.keys()
        or m.observations.keys() != w.people.keys()
    ):
        raise Invalid("Missing productive identity")
    for key, item in m.works.items():
        if (
            not item.parts
            or item.maker not in w.people
            or w.titles[key].condition != min(x.condition for x in item.parts)
            or any(x.source > w.serial or x.condition < 0 or x.condition > 100 for x in item.parts)
        ):
            raise Invalid("Inconsistent physical components")
    for n, p in w.people.items():
        if p.wage_due != sum(owed.get(n, 0) for owed in m.wages.values()) or p.wage_due < 0:
            raise Invalid("Unbalanced payroll")
        if (
            not p.debts.keys() <= w.people.keys()
            or n in p.debts
            or any(c < 0 for c in p.debts.values())
        ):
            raise Invalid("Invalid creditor")
        if any(
            s.last_feedback > w.serial or max(s.techniques.values(), default=0) > w.serial
            for s in m.skills[n].values()
        ):
            raise Invalid("Unsourced learning")


def context(w: World, n: str) -> str:
    p = w.people[n]
    m = w.material
    town = w.sites[p.place]
    inv = ", ".join(f"{v} {k}" for k, v in sorted(w.inventories[n].items()) if v)
    known = ", ".join(f"{k} {assets.rank(w, n, k)}" for k in sorted(m.skills[n]))
    observations = sorted(m.observations[n].values(), key=lambda x: (-x.at, x.detail))[:2]
    return (
        f"{p.coins} coins, {p.food} meals (posted {m.prices[town]['food']} each), {p.wage_due} unpaid, debts {p.debts}. "
        f"Goods {inv or 'none'}. Skills {known or 'untrained'}. "
        + "; ".join(f"day {o.at // DAY + 1} saw {o.detail}" for o in observations)
    )
