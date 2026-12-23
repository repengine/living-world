"""Local service contracts, inventories and transit. Entries are settled at completion."""

from ...domain import DAY, Invalid
from ..engine import Ask
from ..region.engine import Session
from ..region.life import market
from ..region.state import COAST, TOWN, H
from ..region.views import offline, present
from .world import Freight, ShiftMemory, Tender, World


def transform(w: World, owner: str, inputs: dict[str, int], outputs: dict[str, int]) -> bool:
    stock = w.inventories[owner]
    if any(v < 0 or stock.get(k, 0) < v for k, v in inputs.items()):
        return False
    if any(v < 0 for v in outputs.values()):
        raise Invalid("Negative production")
    for items, sign in [(inputs, -1), (outputs, 1)]:
        for key, v in items.items():
            stock[key] = stock.get(key, 0) + sign * v
            w.balance[key] = w.balance.get(key, 0) + sign * v
    return True


def cash(w: World, n: str) -> int:
    if n == "Mainland":
        return w.outside
    return w.offices[n].funds if n in w.offices else w.people[n].coins


def remit(w: World, payer: str, to: str, amount: int) -> bool:
    if amount < 0 or payer == to or cash(w, payer) < amount:
        return False
    for k, delta in [(payer, -amount), (to, amount)]:
        if k == "Mainland":
            w.outside += delta
        elif k in w.offices:
            w.offices[k].funds += delta
        else:
            w.people[k].coins += delta
            w.lives[k].earnings += max(0, delta)
            w.lives[k].spending += max(0, -delta)
    return True


def rooms(w: World, site: str) -> int:
    beds = sum(
        t.capacity
        for name, t in w.titles.items()
        if t.kind == "rooms" and w.goods[name].site == site and t.condition
    )
    return max(
        0,
        beds
        - sum(p.home == site and bool(p.bed) for p in w.people.values())
        - sum(
            f.subject == site and f.property == "roof" and "leak" in f.value for f in w.facts.values()
        ),
    )


class Economy(Session):
    def __init__(self, w: World, ask: Ask = offline, workers: int = 1) -> None:
        super().__init__(w, ask, workers)
        self.world = w
        self.crews: dict[str, list[str]] = {}

    def shipment(
        self, seller: str, buyer: str, item: str, units: int, price: int, hours: int, carrier: str
    ) -> bool:
        w = self.world
        if (
            units <= 0
            or w.inventories[seller].get(item, 0) < units
            or not remit(w, buyer, seller, price)
        ):
            return False
        w.inventories[seller][item] -= units
        recipients = [
            w.offices[n].chair if n in w.offices else n for n in (seller, buyer) if n != "Mainland"
        ]
        origin = self.emit(
            carrier,
            "shipment",
            f"{seller} to {buyer} · {units} {item}",
            seen=recipients,
            price=price,
            units=units,
        )
        w.freight.append(
            Freight(
                sender=seller,
                receiver=buyer,
                goods=item,
                units=units,
                due=w.at + hours * H,
                price=price,
                reason=origin,
                carrier=carrier,
            )
        )
        return True

    def freight(self) -> None:
        w = self.world
        for x in w.freight[:]:
            if x.due > w.at:
                continue
            inv = w.inventories[x.receiver]
            inv[x.goods] = inv.get(x.goods, 0) + x.units
            w.freight.remove(x)
            recipients = (
                [w.offices[x.receiver].chair]
                if x.receiver in w.offices
                else [x.receiver]
                if x.receiver in w.people
                else []
            )
            receipt = self.emit(
                x.carrier,
                "receipt",
                f"{x.receiver} received {x.units} {x.goods}",
                x.reason,
                seen=recipients,
            )
            if x.receiver in w.people:
                self.wake(x.receiver, "Delivery arrived", receipt)
        if w.at < w.next_ship:
            return
        w.next_ship += 7 * DAY
        for town in w.stock:
            account = market(w, town)
            if not w.people[w.offices[account].chair].standing:
                continue
            stock = w.inventories[account]
            for k in ("cloth", "boards", "fish", "parts", "wool"):
                qty = min(30, max(0, stock[k] - (20 if k in {"parts", "wool"} else 5)))
                if qty:
                    self.shipment(account, "Mainland", k, qty, qty * 3, 36, "coastal packet")
            for k, target in {
                "logs": 30,
                "fuel": 60,
                "iron": 40,
                "wool": 40,
                "parts": 24,
                "flour": 160,
            }.items():
                order = min(target - stock[k], w.inventories["Mainland"][k])
                if order > 0:
                    self.shipment(
                        "Mainland",
                        account,
                        k,
                        order,
                        (order + 3) // 4,
                        36 + w.hours_delayed,
                        "coastal packet",
                    )

    def difficulty(self, n: str, detail: str, source: int) -> None:
        w = self.world
        person = w.lives[n]
        person.missed += 1
        w.people[n].satisfaction -= 1
        i = self.emit(n, "missed", detail, source)
        if detail != person.last_outcome:
            self.wake(n, detail, i)
        person.outcome_at = w.at
        person.last_result = i
        person.last_outcome = detail

    def craft(self, n: str, mode: str, account: str) -> tuple[str, int]:
        w = self.world
        p = w.people[n]
        site = p.shift
        town = w.sites[site]
        stock = w.inventories[account]
        day = w.at // DAY
        storm = w.weather[town] == "storm"
        if mode == "crop":
            plot = w.titles[n + " plot"]
            season = day % 90
            if season < 15 and not w.harvest[n]:
                if not transform(w, n, {"seed": 1}, {}):
                    return "", 0
                w.harvest[n] = 1
                return "sowed seed", 0
            if not w.harvest[n]:
                return "prepared fallow ground", 0
            if season >= 65:
                yield_size = w.harvest[n] * plot.capacity * 4
                transform(w, account, {}, {"grain": yield_size})
                transform(w, n, {}, {"seed": 1})
                w.harvest[n] = 0
                return f"harvested {yield_size} grain from {plot.capacity} strips", 0
            w.harvest[n] += int(not storm)
            return f"tended {plot.capacity} strips, growth {w.harvest[n]}", 0
        if mode == "fish":
            crew = self.crews.get(site, [])
            if len(crew) < 2 or storm:
                return "", 0
            quantity = max(1, 6 + min(3, p.skills["craft"]) - 2 * len(w.lives[n].difficulties))
            transform(w, account, {}, {"fish": quantity})
            return f"landed {quantity} fish with {', '.join(k for k in crew if k != n)}", 0
        if mode == "milk":
            transform(w, account, {}, {"wool": 1})
            return "milked the herd and sorted wool", 6
        if mode == "cook":
            if stock["fish"] >= 12 and transform(w, account, {"fish": 12, "fuel": 1}, {}):
                return "smoked 12 fish", 48
            if transform(w, account, {"flour": 15, "fuel": 1}, {}):
                return "baked 15 sacks of flour", 48
            return "", 0
        if mode == "build":
            if not (transform(w, n, {"oak": 1}, {}) or transform(w, account, {"oak": 1}, {})):
                if transform(w, account, {"boards": 1}, {}):
                    return "maintained old boats with planks, new hull still needs seasoned oak", 0
                return "", 0
            w.progress[account] = w.progress.get(account, 0) + 1
            if w.progress[account] % 2 == 0:
                transform(w, n, {}, {"hull": 1})
                return "completed a hull at the yard", 0
            return f"fitted seasoned oak, hull progress {w.progress[account]}", 0
        if mode == "host":
            count = rooms(w, site)
            return (f"prepared {count} usable rooms", 0) if count else ("", 0)
        if mode == "haul" and TOWN in w.stock:
            # Standing road orders settle only against actual cargo and carriage capacity.
            coast = market(w, COAST)
            if w.at // H % 24 < 14:
                if w.inventories[coast]["flour"] > 110:
                    self.shipment(coast, account, "flour", 30, 8, 12, n)
            else:
                if stock["grain"] > 400:
                    self.shipment(account, coast, "grain", 25, 6, 12, n)
                if stock["parts"] > 24 and w.inventories[coast]["parts"] < 24:
                    self.shipment(account, coast, "parts", 2, 2, 12, n)
        recipes = {
            "saw": ({"logs": 1}, {"boards": 2}),
            "weave": ({"wool": 2}, {"cloth": 1}),
            "mill": ({"grain": 30}, {"flour": 30}),
            "smith": ({"iron": 2, "fuel": 1}, {"parts": 4}),
            "wheel": ({"iron": 1}, {"parts": 1}),
        }
        if mode in {"smith", "wheel"} and stock.get("scrap", 0) >= 2:
            reclaimed = min(stock["scrap"] // 2, recipes[mode][0]["iron"])
            transform(w, account, {"scrap": 2 * reclaimed}, {"iron": reclaimed})
        if mode in recipes:
            costs, made = recipes[mode]
            if not transform(w, account, costs, made):
                return "", 0
            return ", ".join(f"made {v} {k}" for k, v in made.items()), 0
        return w.jobs[p.work].product, 0

    def output(self, n: str, source: int) -> None:
        w = self.world
        p = w.people[n]
        life = w.lives[n]
        job = w.jobs[p.work]
        town = w.sites[p.place]
        account = market(w, town)
        employer = p.employment or account
        if p.place != p.shift or p.sick_until > w.at or p.tools <= 0 or not job.pay:
            self.difficulty(n, "Unable to complete scheduled work", source)
            return
        gear = (
            next(
                (
                    t
                    for key, t in w.titles.items()
                    if n in t.users
                    and w.goods[key].site == p.place
                    and (key.endswith(job.equipment) or t.kind == job.equipment)
                ),
                None,
            )
            if job.equipment
            else None
        )
        if job.equipment and (not gear or gear.condition <= 0):
            self.difficulty(n, "Need serviceable " + job.equipment, source)
            return
        result, meals = self.craft(n, job.craft, account)
        if result and job.craft == "guard" and life.difficulties:
            p.fatigue += 1

        if not result:
            need = {
                "build": "seasoned oak",
                "fish": "safe conditions and crew",
                "cook": "fuel and food inputs",
            }.get(job.craft, "supplies")
            self.difficulty(n, f"Couldn't finish {job.product}, need {need}", source)
            return
        if gear:
            gear.condition -= 1
            if gear.condition <= 10 and transform(w, account, {"parts": 1}, {"scrap": 1}):
                gear.condition += 80
        w.stock[town] += meals
        w.production += meals
        p.days_worked += 1
        p.tools -= 1
        life.lessons[p.work] = life.lessons.get(p.work, 0) + 1
        if life.lessons[p.work] % 80 == 0:
            p.skills["craft"] = min(4, p.skills["craft"] + 1)
        due = job.pay if p.work in {"sentry", "guard"} else (job.pay + p.days_worked % 2) // 2
        if job.craft == "build" and "still needs" in result:
            due = 2
            if not life.missed:
                self.difficulty(n, "Dry dock commission still needs seasoned oak", source)
        if job.craft == "host":
            due = min(due, rooms(w, p.place))
        if job.craft == "crop":
            due = min(due, w.titles[n + " plot"].capacity)
        if employer != account and w.people[w.offices[account].chair].standing:
            remit(w, account, employer, due // 2)
            if remit(w, "Mainland", employer, due - due // 2):
                self.emit(
                    n,
                    "road contract",
                    "External convoy escort earned",
                    coins=due - due // 2,
                    remember=False,
                )
        if job.craft == "host" and remit(w, "Mainland", account, due):
            self.emit(n, "booking", "Rooms held for passing traffic", coins=due, remember=False)
        p.wage_due += due
        wage = min(cash(w, employer), p.wage_due) if w.people[w.offices[employer].chair].standing else 0
        remit(w, employer, n, wage)
        p.wage_due -= wage
        text = f"{result}. {employer} paid {wage} of {due} expected. Tools {p.tools}."
        if life.difficulties:
            text += " " + ", ".join(life.difficulties)
        p.completed_work = self.emit(n, "output", text, source, food=meals, wages=wage, tools=-1)
        life.outcome_at = w.at
        life.last_result = p.completed_work
        life.last_outcome = text
        life.shifts.append(ShiftMemory(at=w.at, event=p.completed_work, trade=p.work, outcome=text))
        if wage < due and p.wage_due <= due:
            self.wake(n, "Missed pay", p.completed_work)

    def replenish(self, n: str) -> None:
        w = self.world
        p = w.people[n]
        life = w.lives[n]
        town = w.sites[p.place]
        account = market(w, town)
        if life.last_provision == w.at // DAY or not w.people[w.offices[account].chair].standing:
            return
        life.last_provision = w.at // DAY
        if life.pension and remit(w, account, n, life.pension):
            self.emit(
                w.offices[account].chair,
                "stipend",
                "Standing school or retirement provision",
                seen=[n],
                coins=life.pension,
            )
        for key, gear in w.titles.items():
            if (
                n in gear.users
                and gear.condition == 0
                and w.goods[key].site == p.place
                and transform(w, account, {"parts": 2}, {})
            ):
                gear.condition = 60
                self.emit(n, "maintenance", "Restored " + key, parts=-2)
        if p.tools <= 4 and transform(w, account, {"parts": 1}, {"scrap": 1}):
            p.tools += 24
            self.emit(n, "maintenance", "Used a spare part on the work tools", tools=24)
        home = life.household
        if not home:
            return
        group = w.homes[home]
        chair = w.offices[home].chair
        if group.style == "pooled" and p.coins > life.reserve + 8 and remit(w, n, home, 2):
            life.contributions += 2
            self.emit(n, "board", home, coins=-2)
        if w.at // DAY % 7 == 6 and group.lease and n == chair:
            payer = home if group.style == "pooled" else n
            if remit(w, payer, group.landlord, group.lease):
                self.emit(n, "lease", group.landlord, coins=-group.lease)
            else:
                p.debts[group.landlord] = p.debts.get(group.landlord, 0) + group.lease
                self.wake(n, "Unpaid rent", self.emit(n, "default", group.landlord))
        if p.food >= 6:
            return
        price = w.meal_price(town)
        if price > life.budget:
            return
        if p.coins < 4:
            donor = home if group.style == "pooled" else life.support
            if donor and w.people[chair if donor == home else donor].standing and remit(w, donor, n, 4):
                self.emit(
                    chair if donor == home else donor,
                    "support",
                    n,
                    seen=[n, chair if donor == home else donor],
                    coins=4,
                )
        units = min(8 - p.food, w.stock[town], p.coins // price)
        if units:
            remit(w, n, account, units * price)
            w.stock[town] -= units
            p.food += units
            self.emit(
                n,
                "trade",
                f"Bought {units} portions from {account} for {units * price}",
                food=units,
                coins=-units * price,
            )

    def order(self, n: str, owner: str, source: int) -> None:
        w = self.world
        order = next((o for o in w.opportunities if o.owner == owner and n in o.known and o.item), None)
        if order and order.available and order.expires > w.at and w.people[owner].standing:
            if owner == n:
                order.available = False
                order.informed = [n]
                self.emit(n, "withdrawn", order.detail, source)
                return
            inv = w.inventories[n]
            if (
                w.people[n].place == order.site
                and inv.get(order.item, 0) >= order.units
                and remit(w, owner, n, order.price)
            ):
                inv[order.item] -= order.units
                stock = w.inventories[owner]
                stock[order.item] = stock.get(order.item, 0) + order.units
                order.available = False
                order.informed = [n, owner]
                self.emit(
                    n,
                    "filled",
                    order.detail,
                    source,
                    seen=[owner, n],
                    coins=order.price,
                    units=-order.units,
                )
                return
        if order and w.people[n].place == order.site and not order.available:
            order.informed.append(n)
        self.emit(n, "blocked", "Could not settle standing order here", source)

    def settle(self, t: Tender) -> bool:
        w = self.world
        a, b = t.seller, t.buyer
        if (
            t.status != "offered"
            or t.due
            and t.due <= w.at
            or a == b
            or b not in w.people
            or a not in w.people
            or not present(w.people[b], w.people[a].place)
            or not present(w.people[a], w.people[b].place)
        ):
            return False
        src, dst = w.inventories[a], w.inventories[b]
        if cash(w, b) < t.price:
            return False
        if t.kind == "lend":
            asset = w.goods.get(t.item)
            if not asset or asset.keeper != a or asset.owner != a or asset.site != w.people[a].place:
                return False
            asset.keeper = b
            if b not in w.titles[t.item].users:
                w.titles[t.item].users.append(b)
        elif t.kind == "loan":
            if not remit(w, a, b, t.units):
                return False
            w.people[b].debts[a] = w.people[b].debts.get(a, 0) + t.units
        elif t.kind in {"help", "lesson", "hire", "commission"}:
            if w.partners.get(a, b) != b or w.partners.get(b, a) != a:
                return False
            w.partners[a] = b
            w.partners[b] = a
        else:
            if (
                src.get(t.item, 0) < t.units
                or t.return_units < 0
                or dst.get(t.want, 0) < t.return_units
            ):
                return False
            for left, right, k, v in [(src, dst, t.item, t.units), (dst, src, t.want, t.return_units)]:
                if v:
                    left[k] -= v
                    right[k] = right.get(k, 0) + v
        remit(w, b, a, t.price)
        t.status = "accepted"
        self.emit(
            b,
            "contract",
            f"{t.kind} with {a} · {t.units} {t.item}",
            t.cause,
            seen=[a, b],
            coins=t.price,
        )
        return True
