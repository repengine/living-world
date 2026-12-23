"""Finite local recipes, shipping, orders and spot trade."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...domain import DAY, Check
from ..living.economy import Economy, cash, remit, rooms, transform
from ..living.world import title
from ..region.life import market
from . import assets, finance

if TYPE_CHECKING:
    from .world import World


def active(w: World, kind: str) -> bool:
    return w.material.effects.get(kind, 0) > w.at


def available(w: World, n: str, item: str) -> int:
    return w.people[n].food if item == "food" and n in w.people else w.inventories[n].get(item, 0)


def move(w: World, seller: str, buyer: str, item: str, units: int) -> None:
    for n, sign in [(seller, -1), (buyer, 1)]:
        if item == "food":
            w.people[n].food += sign * units
        else:
            w.inventories[n][item] = w.inventories[n].get(item, 0) + sign * units


def exchange(
    w: World,
    seller: str,
    buyer: str,
    item: str,
    units: int,
    price: int,
    cause: int,
    barter: str = "",
    return_units: int = 0,
) -> bool:
    """Settle mutually agreed exact terms, atomically at the meeting."""
    a, b = w.people[seller], w.people[buyer]
    if (
        seller == buyer
        or not (a.alive and b.alive)
        or a.place != b.place
        or units <= 0
        or min(price, return_units) < 0
    ):
        return False
    if item == "loan":
        if barter or return_units or not remit(w, seller, buyer, units):
            return False
        b.debts[seller] = b.debts.get(seller, 0) + units + price
        w.emit(
            seller,
            "loan",
            f"{buyer} borrowed {units} from {seller}, owing {units + price}.",
            [seller, buyer],
            [cause],
            {"coins": -units, "debt": units + price},
        )
        return True
    if (
        available(w, seller, item) < units
        or bool(barter) != bool(return_units)
        or available(w, buyer, barter) < return_units
        or barter == item
        or not remit(w, buyer, seller, price)
    ):
        return False
    move(w, seller, buyer, item, units)
    if barter:
        move(w, buyer, seller, barter, return_units)
    text = f"{seller} gave {buyer} {units} {item} for {price} coins"
    if barter:
        text += f" and {return_units} {barter}"
    w.emit(
        seller,
        "barter" if barter else "trade",
        text + ".",
        [seller, buyer],
        [cause],
        {"units": units, "coins": price, "received": return_units},
    )
    return True


def quote(w: World, town: str) -> None:
    """Merchant posts one day's prices. Back orders, spot supply and debasement matter."""
    m = w.material
    stock = w.inventories[market(w, town)]
    inflation = min(4, (m.issued + m.counterfeit - m.retired) // 100)
    pressure = m.demand.get(town, 0)
    w.quotes[town] = 1 + inflation + int(w.stock[town] < 48 or pressure > 30)
    m.demand[town] = 0
    m.prices[town] = {"food": w.meal_price(town)}
    for k, base in {
        "fish": 1,
        "oak": 3,
        "parts": 2,
        "cloth": 2,
        "wool": 1,
        "boards": 1,
        "iron": 2,
        "hull": 10,
    }.items():
        m.prices[town][k] = base + inflation + int(stock.get(k, 0) < 4)
    m.listings[town] = dict(stock, food=w.stock[town])


def provision(w: World, n: str, units: int, limit: int, auto: bool = True) -> bool:
    p = w.people[n]
    life = w.lives[n]
    town = w.sites[p.place]
    key = market(w, town)
    price = w.meal_price(town)
    if not p.alive or auto and not p.standing or not finance.standing(w, key) or units < 1:
        return False
    if limit < price:
        return False
    payer = n
    group = life.household
    if auto and group and w.homes[group].style == "pooled" and finance.standing(w, group):
        if cash(w, group) > 0 and p.coins < life.reserve + units * price:
            payer = group
    elif (
        auto
        and life.support
        and not p.coins
        and w.people[life.support].standing
        and w.people[life.support].alive
    ):
        payer = life.support
    count = min(units, w.stock[town], cash(w, payer) // price)
    if payer == group:
        count = min(count, (w.material.mandates[group].ceiling - w.material.paid[group]) // price)
    m = w.material
    m.demand[town] = m.demand.get(town, 0) + units - count
    bill = count * price
    if not count or not remit(w, payer, key, bill):
        return False
    if payer == group:
        m.paid[group] += bill
    m.turnover[town] = m.turnover.get(town, 0) + bill
    p.food += count
    w.stock[town] -= count
    life.last_provision = w.at // DAY
    w.emit(
        n,
        "provision",
        f"{payer} paid {bill} for {count} of {units} meals requested for {n}.",
        [n, w.offices[payer].chair if payer == group else payer],
        changes={"food": count, "coins": -bill, "price": price},
    )
    return True


def purchase(w: World, n: str, buy: bool, item: str, units: int, limit: int) -> bool:
    town = w.sites[w.people[n].place]
    key = market(w, town)
    m = w.material
    if (
        w.people[n].place != w.offices[key].site
        or not finance.standing(w, key)
        or item not in m.prices[town]
        or units <= 0
    ):
        return False
    if item == "food":
        return buy and provision(w, n, units, limit, False)
    seller, buyer = (key, n) if buy else (n, key)
    price = m.prices[town][item] if buy else max(1, m.prices[town][item] - 1)
    if buy and price > limit or not buy and price < limit:
        return False
    count = min(units, available(w, seller, item), cash(w, buyer) // price)
    if not buy:
        count = min(count, (m.mandates[key].ceiling - m.paid[key]) // price)
    bill = price * count
    if count <= 0 or not remit(w, buyer, seller, bill):
        return False
    if not buy:
        m.paid[key] += bill
    else:
        m.turnover[town] = m.turnover.get(town, 0) + bill
    move(w, seller, buyer, item, count)
    w.emit(
        n,
        "market",
        f"{seller} sold {buyer} {count} of {units} {item} at {price} apiece.",
        [n, m.mandates[key].agent],
        changes={"units": count, "price": price, "coins": bill},
    )
    return True


class Industry(Economy):
    """Keep existing craft transformations and freight receipts. Replace old standing orders."""

    def __init__(self, w: World) -> None:
        super().__init__(w)
        self.life = w
        self.events = w.events

    def emit(
        self,
        n: str,
        kind: str,
        text: str,
        *causes: int,
        seen: list[str] | None = None,
        check: Check | None = None,
        remember: bool = True,
        **delta: int,
    ) -> int:
        return self.life.emit(n, kind, text, seen, list(causes), delta, check)

    def shipment(
        self, seller: str, buyer: str, item: str, units: int, price: int, hours: int, carrier: str
    ) -> bool:
        w = self.life
        if active(w, "blockade") or any(
            k in w.offices and not finance.standing(w, k, price if k == buyer else 0)
            for k in (seller, buyer)
        ):
            return False
        if seller == buyer or not item or hours <= 0 or price < 0:
            return False
        hours += w.hours_delayed + 24 * int(active(w, "war"))
        if not super().shipment(seller, buyer, item, units, price, hours, carrier):
            return False
        if buyer in w.offices:
            w.material.paid[buyer] += price
        return True

    def freight(self) -> None:
        w = self.life
        if w.at >= w.next_ship:
            w.next_ship = w.at + 7 * DAY
            for town in w.stock:
                key = market(w, town)
                stock = w.inventories[key]
                for k, keep in {"fish": 24, "boards": 10, "cloth": 6, "hull": 0, "parts": 30}.items():
                    amount = min(70, stock.get(k, 0) - keep)
                    if amount > 0:
                        self.shipment(
                            key,
                            "Mainland",
                            k,
                            amount,
                            amount * (14 if k == "hull" else 3),
                            36,
                            "coastal packet",
                        )
                # A named merchant's standing, capacity-limited weekly order. Incoming lots
                # count against the order. Payment is final even if the cargo later spoils.
                for item, level in {
                    "fuel": 45,
                    "flour": 260,
                    "iron": 48,
                    "logs": 24,
                    "parts": 22,
                    "wool": 32,
                }.items():
                    pending = sum(x.units for x in w.freight if x.receiver == key and x.goods == item)
                    amount = min(240, level - stock[item] - pending, available(w, "Mainland", item))
                    if amount > 0:
                        self.shipment(
                            "Mainland", key, item, amount, (amount + 7) // 8, 36, "coastal packet"
                        )
        super().freight()


def spoil(w: World, town: str) -> None:
    key = market(w, town)
    stock = w.inventories[key]
    spoiled = stock["fish"] // 6
    meals = max(0, w.stock[town] - 180) // 5
    if spoiled or meals:
        transform(w, key, {"fish": spoiled}, {})
        w.stock[town] -= meals
        w.lost += meals
        w.emit(
            w.material.mandates[key].agent,
            "spoilage",
            f"{town} discarded {spoiled} fish and {meals} unpreserved portions.",
            changes={"fish": -spoiled, "food": -meals},
        )


def shortfall(w: World, n: str, why: str) -> None:
    life = w.lives[n]
    life.missed += 1
    life.last_outcome = why
    life.last_result = w.emit(n, "missed", why)
    life.outcome_at = w.at


def work(w: World, n: str, crew: tuple[str, ...], hours: int) -> None:
    p = w.people[n]
    job = w.jobs[p.work]
    mode = job.craft
    town = w.sites[p.place]
    key = market(w, town)
    m = w.material
    employer = p.employment or key
    if (
        not p.alive
        or hours < 1
        or p.place != p.shift
        or not job.pay
        or p.sick_until > w.at
        or not finance.standing(w, key)
    ):
        shortfall(w, n, "Unable to work this shift.")
        return
    gear = next(
        (
            k
            for k, t in w.titles.items()
            if job.equipment
            and assets.accessible(w, n, k)
            and (k.endswith(job.equipment) or t.kind == job.equipment)
        ),
        "",
    )
    if mode == "crop":
        gear = n + " plot"
    if mode == "guard":
        gear = "service sword" if n == "Maud" else n + " sword"
    if (
        job.equipment
        and not gear
        or gear
        and (gear not in w.titles or not assets.accessible(w, n, gear) or not w.titles[gear].condition)
    ):
        shortfall(w, n, f"Need serviceable {gear or job.equipment}.")
        return
    if p.tools <= 2 and transform(w, key, {"parts": 1}, {"scrap": 1}):
        p.tools += 24
        w.emit(
            n,
            "tool care",
            f"{n} fitted replacement parts to the tools.",
            changes={"parts": -1, "scrap": 1, "tools": 24},
        )
    if not p.tools:
        shortfall(w, n, "No working tools.")
        return
    m.hours[n] = m.hours.get(n, 0) + hours
    industry = Industry(w)
    industry.crews[p.place] = [
        k
        for k in dict.fromkeys(crew)
        if w.people[k].alive
        and w.people[k].place == p.place
        and (not gear or k in w.titles[gear].users)
    ]
    while m.hours[n] >= 4:
        m.hours[n] -= 4
        shift(w, industry, n, mode, key, town, gear, employer)


def shift(
    w: World, industry: Industry, n: str, mode: str, key: str, town: str, gear: str, employer: str
) -> None:
    p = w.people[n]
    job = w.jobs[p.work]
    life = w.lives[n]
    if not p.tools or gear and not w.titles[gear].condition:
        shortfall(w, n, "Tools or equipment failed.")
        return
    p.skills["craft"] = assets.rank(w, n, mode)
    old_hulls = available(w, n, "hull")
    if mode == "fish" and gear and w.titles[gear].condition < 25:
        result, meals = "", 0
    elif active(w, "blight") and mode in {"crop", "milk"}:
        result, meals = "", 0
    else:
        result, meals = industry.craft(n, mode, key)
    if not result:
        shortfall(w, n, f"Could not finish {job.product} with the crew, weather and supplies at hand.")
        return
    if mode == "cook" and assets.knows(w, n, mode, "split smoke racks") and "smoked" in result:
        meals += 6
    if (
        mode == "crop"
        and assets.knows(w, n, mode, "wool mulch")
        and result.startswith("tended")
        and transform(w, n, {"wool": 1}, {})
    ):
        w.harvest[n] += 1
    if gear:
        assets.wear(w, gear, 2, n)
        if 25 <= w.titles[gear].condition <= 55:
            assets.repair(w, n, gear, True)
    p.days_worked += 1
    p.tools -= 1
    w.stock[town] += meals
    w.production += meals
    due = (job.pay + p.days_worked % 2) // 2
    if mode == "host":
        due = min(due, rooms(w, p.place))
    if mode == "crop":
        due = min(due, w.titles[gear].capacity)
    if mode in {"service", "host", "trade", "guard"} and not active(w, "war"):
        # Visiting cargo captains, lodgers and travellers buy actual local services.
        receipt = due if mode != "guard" else 1
        if remit(w, "Mainland", employer, receipt):
            w.emit(
                n,
                "booking",
                f"Travellers paid {receipt} to {employer} for {job.product}.",
                changes={"coins": receipt},
            )
    wage = finance.claim(w, employer, n, due)
    text = f"{result}. {employer} paid {wage} against {due} due."
    src = p.completed_work = w.emit(
        n, "output", text, changes={"food": meals, "wages": wage, "due": due, "tools": -1}
    )
    life.outcome_at = w.at
    life.last_outcome = text
    life.last_result = src
    if mode == "build" and available(w, n, "hull") > old_hulls:
        transform(w, n, {"hull": 1}, {})
        name = f"{n} hull {src}"

        title(w, name, n, p.place, "vessel", [n])
        assets.construct(w, name, n, mode, src)
        assets.remember(w, n, name, src)
    context = w.weather[town] if mode in {"fish", "crop", "haul"} else result.split()[0]
    assets.feedback(
        w, n, mode, context + " " + mode, 1 + int(context in {"rain", "storm", "wind"}), src
    )
