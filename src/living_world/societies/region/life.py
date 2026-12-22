"""Calendar, physical work, exchanges and the depletion of real stores."""

from ...domain import DAY
from ...mechanics import draw
from .social import Social
from .state import COAST, FARMS, MATERIALS, SPECIES, H, Region, Resident
from .views import present


def market(w: Region, town: str) -> str:
    return "Trading house" if town == COAST else "Guild"


def habit(p: Resident, hour: int) -> str:
    return p.habits[max(t for t in p.habits if t <= hour)]


class Life(Social):
    def output(self, n: str, source: int) -> None:
        w = self.w
        p = w.people[n]
        town = w.sites[p.place]
        traders = w.offices[market(w, town)]
        if p.place != p.shift or p.sick_until > w.at or p.tools == 0:
            self.emit(n, "missed", p.work, source)
            p.satisfaction -= 1
            return
        quantity = 0
        if p.work in FARMS:
            quantity = (9 + min(3, p.skills["craft"])) if w.weather[town] != "storm" else 6
            w.stock[town] += quantity
            w.production += quantity
        if p.work in MATERIALS:
            p.materials += 1
        p.tools -= 1
        p.days_worked += 1
        # Standing wage contracts pay for completed shifts. The market buys road protection.
        earned = 3 if p.work in {"guard", "sentry"} else 1 + int(p.days_worked % 2 == 0)
        employer = w.offices.get(p.employment, traders)
        if employer != traders and w.people[traders.chair].standing:
            tax = min(traders.funds, earned)
            employer.funds += tax
            traders.funds -= tax
        p.wage_due += earned
        wage = min(employer.funds, p.wage_due) if w.people[employer.chair].standing else 0
        employer.funds -= wage
        p.wage_due -= wage
        p.coins += wage
        p.completed_work = self.emit(n, "output", p.work, source, food=quantity, wages=wage, tools=-1)
        if not wage:
            p.satisfaction -= 1
            if p.wage_due == 3:
                self.wake(n, "Unpaid wages", w.serial)
        if p.tools <= 4 and p.materials == 0:
            self.wake(n, "Tools wearing out", w.serial)

    def replenish(self, n: str) -> None:
        w = self.w
        p = w.people[n]
        town = w.sites[p.place]
        store = w.offices[market(w, town)]
        if not w.people[store.chair].standing:
            return
        if "work" not in p.habits.values():
            # Named shopkeepers honor standing school and pension allowances.
            aid = min(3, store.funds)
            p.coins += aid
            store.funds -= aid
            self.emit(store.chair, "allowance", n, seen=[n], coins=aid, remember=False)
        if p.tools <= 4:
            if not p.materials:
                seller = next(
                    (
                        k
                        for k, q in w.people.items()
                        if q.materials > 2
                        and w.sites[q.place] == town
                        and q.standing
                        and q.work in MATERIALS
                        and q.alive
                    ),
                    None,
                )
                if seller and store.funds:
                    q = w.people[seller]
                    q.materials -= 1
                    p.materials += 1
                    self.emit(n, "supplies", seller, seen=[n, seller], coins=0, materials=1)
            if p.materials:
                p.tools += 26
                p.materials -= 1
                self.emit(n, "maintenance", "Mended personal tools", tools=26, materials=-1)
        if p.food < 6:
            price = 1 + (w.offices["Council"].fee if town == COAST else store.fee)
            units = min(6, w.stock[town], p.coins // price)
            if units:
                store.funds += units * price
                p.coins -= units * price
                p.food += units
                w.stock[town] -= units
                self.emit(n, "trade", store.chair, food=units, coins=-units * price)
            if p.food < 3:
                sponsor = (
                    w.people[p.guardian]
                    if p.guardian
                    else next(
                        (
                            q
                            for q in w.people.values()
                            if q.home == p.home and q.food > 5 and q.place == p.place and q.standing
                        ),
                        None,
                    )
                )
                if sponsor and sponsor.standing and sponsor.place == p.place and sponsor.food > 3:
                    sponsor.food -= 3
                    p.food += 3
                    self.emit(n, "provision", p.home, food=3)

    def needs(self, n: str, hour: int) -> None:
        w = self.w
        p = w.people[n]
        profile = SPECIES[p.species]
        if p.current == "sleep":
            p.fatigue = max(0, p.fatigue - (24 - profile.sleep) // profile.sleep)
        else:
            p.fatigue += 1
        p.hunger += 1
        p.thirst += 1
        if p.thirst >= profile.water // 2 and p.water and p.current != "sleep":
            p.water -= 1
            p.thirst = 0
        if (
            p.hunger > (24 // profile.meals) * 3
            or p.thirst > profile.water * 2
            or p.fatigue > profile.fatigue + (3 if p.age >= profile.elder else 6)
        ):
            if p.sick_until <= w.at:
                p.sick_until = w.at + DAY
                p.conditions = ["exhausted"]
                p.outlook = "urgent"
                self.wake(
                    n, "Physical distress", self.emit(n, "distress", "Rest and provisions needed")
                )
        elif p.conditions and p.sick_until <= w.at:
            p.conditions = []
            p.outlook = "uneasy"
            self.emit(n, "recovery", "Recovered")
        if hour == 0:
            p.recent_messages = {k: t for k, t in p.recent_messages.items() if t > w.at - 6 * H}
            p.decisions_today = 0
        if hour == 0 and w.at % (365 * DAY) == 0:
            p.age += 1

    def routine(self, n: str, hour: int) -> None:
        w = self.w
        p = w.people[n]
        desired = habit(p, hour)
        if p.task or not p.standing:
            return
        if p.sick_until > w.at and desired == "work":
            desired = "rest"
        if desired == p.current and not (hour == 17 and desired == "chores"):
            return
        if p.current == "work":
            if w.at - p.shift_since >= 3 * H:
                self.output(n, p.last_change)
            else:
                self.emit(n, "missed", "Too little time to complete the shift", p.last_change)
        if desired == "work":
            p.shift_since = w.at
        p.current = desired
        p.last_change = self.emit(n, "routine", desired, remember=False)
        if desired != "sleep":
            self.see(n)
            if desired in ("wash", "lunch", "supper", "breakfast", "chores"):
                p.water = 3
        if desired in ("breakfast", "lunch", "supper"):
            if p.food:
                p.food -= 1
                p.hunger = 0
                p.last_meal = w.at
                w.consumption += 1
            else:
                p.shortfalls += 1
                p.satisfaction -= 1
                self.wake(n, "Missed meal", self.emit(n, "shortage", desired))
        if desired == "chores" and hour == 17:
            self.replenish(n)
            if p.bed and w.at >= p.due_rent:
                if p.coins >= p.rent:
                    p.coins -= p.rent
                    w.people[p.bed].coins += p.rent
                    self.emit(n, "rent", p.bed, coins=-p.rent)
                else:
                    p.debts[p.bed] = p.debts.get(p.bed, 0) + p.rent
                    self.wake(n, "Rent due", self.emit(n, "default", p.bed))
                p.due_rent += DAY

    def tick(self) -> None:
        w = self.w
        hour = w.at // H % 24
        if not hour and w.at:
            for town in w.stock:
                w.weather[town] = ["fair", "fair", "rain", "wind", "storm"][
                    draw(w, "weather:" + town, 5) - 1
                ]
                spoiled = w.stock[town] // 20
                w.stock[town] -= spoiled
                w.lost += spoiled
                self.emit(town, "weather", w.weather[town], seen=[], spoiled=spoiled)
        for n, p in w.people.items():
            if p.alive:
                if w.at:
                    self.needs(n, hour)
                self.routine(n, hour)
        w.next_tick = w.at + H

    def finish(self, n: str) -> None:
        from ...mechanics import attempt

        w = self.w
        p = w.people[n]
        a = p.task
        if not a or a.due > w.at:
            return
        p.task = None
        c = a.choice
        p.current = ""
        i = self.emit(n, "done", a.kind, a.origin)
        if a.kind == "travel":
            p.place = c.travel
            if c.act == "return" and p.previous_home:
                p.bed = ""
                p.rent = 0
                p.home = p.previous_home
                p.previous_home = ""
                p.residence = w.sites[p.home]
            self.see(n)
            self.wake(n, "Arrived at " + p.place, self.emit(n, "arrival", p.place, i))
        elif a.kind == "repair":
            if w.facts["Inn/roof"].source == a.prior:
                p.completed_work = i
                self.fact(n, "Inn", "roof", "patched and dry", i)
            else:
                p.materials += a.supplies
                self.emit(n, "released", "Repair already done", i)
        elif a.kind == "deliver":
            t = w.people[c.target]
            p.place = c.travel
            if present(t, p.place):
                t.food += a.supplies
                self.emit(n, "delivered", c.target, i, seen=[n, c.target], food=a.supplies)
            else:
                p.food += a.supplies
                self.emit(n, "released", "Recipient absent", i)
        elif a.kind == "work":
            self.output(n, i)
        elif a.kind == "rest":
            p.fatigue = max(0, p.fatigue - 4)
        elif a.ruling:
            r = a.ruling
            subject = c.item or p.place
            prior = w.facts.get(subject + "/" + r.property)
            if (prior.source if prior else 0) != a.prior:
                self.emit(n, "blocked", "Site changed during work", i)
                return
            check = (
                attempt(
                    w,
                    r.skill,
                    p.skills[r.skill],
                    r.resistance,
                    (r.ordinary, r.cost, r.setback),
                    -int(bool(p.conditions)),
                    stream="physical:" + n,
                )
                if r.uncertain
                else None
            )
            self.fact(n, subject, r.property, check.delta if check else r.ordinary, i, check)
