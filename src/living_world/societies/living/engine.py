"""Run the common regional clock with personal schedules, decisions and outcomes."""

from pathlib import Path

from ...domain import DAY, Invalid
from ..archive import SCHEMA, Journal
from ..engine import Ask
from ..minds import Task
from ..model import Command, Memory
from ..region.life import habit
from ..region.state import Choice, Finding, H
from ..region.views import nearby
from .minds import Thought, exercise
from .people import People
from .world import Person, World


class Day(People):
    def __init__(self, w: World, ask: Ask = exercise, workers: int = 1) -> None:
        super().__init__(w, ask, workers)

    def boundaries(self) -> list[int]:
        return [t for t in self.world.intent_queue.values() if t > self.w.at]

    def pause(self, n: str, action: str) -> bool:
        if not super().pause(n, action):
            return False
        if action == "cancel":
            self.world.lives[n].commute = ""
        return True

    def finish(self, n: str) -> None:
        w = self.world
        life = w.lives[n]
        p = w.people[n]
        if not p.task or p.task.due > w.at:
            return
        if life.commute:
            destination = life.commute
            life.commute = ""
            task = p.task
            p.task = None
            p.place = destination
            p.current = ""
            self.emit(n, "commute", destination, task.origin, remember=False)
            super().routine(n, w.at // H % 24)
            return
        super().finish(n)
        if p.completed_work and p.place + "/roof" in w.facts:
            f = w.facts[p.place + "/roof"]
            if f.since == w.at:
                for holder in nearby(w, p.place):
                    for plan in w.lives[holder].plans:
                        if plan.obstacle == p.place + "/roof":
                            plan.stage = "done"

    def needs(self, n: str, hour: int) -> None:
        p = self.w.people[n]
        if p.current == "rest":
            p.fatigue = max(0, p.fatigue - 2)
        super().needs(n, hour)

    def routine(self, n: str, hour: int) -> None:
        w = self.world
        p = w.people[n]
        life = w.lives[n]
        if not p.standing or p.task or p.held:
            return
        desired = habit(p, hour)
        if p.current == "work" and desired != "work":
            super().routine(n, hour)
        destination = ""
        if desired == "work" and p.place == p.home and not p.conditions:
            destination = p.shift
        elif (
            desired in {"chores", "sleep"}
            and p.place in {p.shift, w.homes[life.household].gathering}
            and p.place != p.home
        ):
            destination = p.home
        elif (
            desired == "leisure"
            and hour == 19
            and p.place == p.home
            and w.at // DAY % 3 == life.review_contact
            and p.age >= 16
            and habit(p, 22) != "work"
        ):
            destination = w.homes[life.household].gathering
        if destination and destination != p.place and w.sites[destination] == w.sites[p.place]:
            if self.start(
                n, Choice(act="travel", travel=destination, intent="Standing journey"), p.last_change
            ):
                life.commute = destination
                return
        super().routine(n, hour)

    def contact(self) -> None:
        w = self.world
        hour = w.at // H % 24
        day = w.at // DAY
        for site in w.sites:
            names = nearby(w, site)
            if len(names) < 2:
                continue
            for n in names:
                p = w.people[n]
                life = w.lives[n]
                if p.task:
                    continue
                peers = [k for k in names if k != n and not w.people[k].task]
                if not peers:
                    continue
                work = p.current == "work"
                if work and hour != 10:
                    continue
                if not work and hour not in {18, 20}:
                    continue
                for k in peers:
                    self.encounter(n, k, work)
                partner = w.partners.get(n, "")
                if partner in peers and work and w.people[partner].current == "work":
                    life.lessons[p.work] = life.lessons.get(p.work, 0) + 1
                    self.emit(
                        n, "collaboration", f"Worked alongside {partner} on {p.work}", p.last_change
                    )
                label = (
                    "Working with "
                    if work
                    else "Sharing supper with "
                    if p.current == "supper"
                    else "Company at " + site + " · "
                )
                source = self.emit(n, "company", label + ", ".join(peers), p.last_change)
                if n == w.player or not p.standing or p.signal or w.policy != "full":
                    continue
                # Personal opportunities, staggered by their freely revisable social habits.
                regular = (
                    day % 3 == life.review_contact
                    and hour == 20
                    and site == w.homes[life.household].gathering
                )
                if (
                    life.willingness in peers
                    or regular
                    or (hour == 18 and (day + life.review_contact) % 7 == 2 and p.age < 16)
                ):
                    life.next_topic = (
                        life.willingness if life.willingness in peers else peers[day % len(peers)]
                    )
                    self.wake(
                        n,
                        "You have company. Choose whether to spend time with anyone, speak in your own voice or enjoy the quiet.",
                        source,
                    )

    def remember_day(self, n: str) -> None:
        w = self.world
        life = w.lives[n]
        for shift in life.shifts:
            summary = f"Day {shift.at // DAY + 1} · {shift.trade}. {shift.outcome}"
            key = self.emit(n, "recollection", summary, shift.event, remember=False)
            life.patterns[shift.trade] = life.patterns.get(shift.trade, 0) + 1
            life.important = [
                *life.important,
                Memory(at=shift.at, event=key, source=n, kind="recollection", text=summary),
            ][-16:]
        life.shifts.clear()

    def tick(self) -> None:
        w = self.world
        hour = w.at // H % 24
        if w.at and not hour:
            for n in w.people:
                self.remember_day(n)
            for town in w.stock:
                w.quotes[town] = 2 if w.stock[town] < 30 else 1
        self.crews = {}
        for k, q in w.people.items():
            if q.current == "work" and w.jobs[q.work].craft == "fish" and q.place == q.shift:
                self.crews.setdefault(q.place, []).append(k)
        self.freight()
        super().tick()
        if w.policy != "routines" and hour in {10, 18, 20}:
            self.contact()
        for n, life in w.lives.items():
            for goal in life.plans:
                if goal.stage in {"open", "postponed"} and goal.due <= w.at:
                    goal.stage = "due"
                    self.wake(
                        n, "Time to consider " + goal.aim, self.emit(n, "due", goal.aim, goal.origin)
                    )
        for o in w.opportunities:
            if o.available and o.expires <= w.at:
                o.available = False
                self.emit(o.owner, "expired", o.detail)

    def player(self, cmd: Command) -> None:
        w = self.world
        if cmd.kind == "say" and (not cmd.text.strip() or w.player and w.people[w.player].task):
            raise Invalid("Speak when available")
        if cmd.kind == "enter":
            if cmd.actor in w.inventories and cmd.actor not in w.people:
                raise Invalid("Reserved name")
            super().player(cmd)
            n = w.player
            if not w.people[n].task:
                w.people[n].current = ""
            if n not in w.lives:
                home = ""
                w.lives[n] = Person(values="", wish="", self_image=cmd.text, household=home)
                w.inventories[n] = {}
            return
        if cmd.kind == "action" and cmd.text == "eat" and w.player and not cmd.actor:
            p = w.people[w.player]
            if not p.food or p.task:
                raise Invalid("No available meal")
            p.food -= 1
            p.hunger = p.thirst = 0
            p.last_meal = w.at
            w.consumption += 1
            self.emit(w.player, "meal", "You eat and drink.", food=-1)
            return
        if (
            cmd.kind == "action"
            and w.player
            and cmd.text not in {"pause", "resume", "cancel", "authorize", "withdraw"}
        ):
            if cmd.actor and cmd.actor != w.player:
                raise Invalid("Wrong actor")
            try:
                c = Thought.model_validate_json(cmd.text)
            except ValueError as exc:
                raise Invalid("Invalid action") from exc
            if w.people[w.player].task:
                raise Invalid("Finish or interrupt the current activity first")
            self.resolve({w.player: c})
            self.mail()
            return
        super().player(cmd)
        self.mail()


class Ledger(Journal[World]):
    model = World
    checkpoint_every = 12

    def __init__(self, root: Path) -> None:
        super().__init__(root / "living", "living.sqlite3", SCHEMA)

    def run(
        self,
        name: str,
        cmd: Command | None = None,
        *,
        expected: int | None = None,
        workers: int = 4,
        ask: Ask | None = None,
    ) -> tuple[int, World]:
        if cmd and cmd.kind == "enter":
            with self.connect() as db:
                if not db.execute(
                    "SELECT 1 FROM lines WHERE name=? AND parent!=''", (name,)
                ).fetchone():
                    raise Invalid("Fork before entering")
        return super().run(name, cmd, expected=expected, workers=workers, ask=ask)

    def frame(self, w: World, ask: Ask, workers: int) -> Day:
        return Day(w, ask, workers)

    def offline(self, task: Task) -> Thought | Finding:
        return exercise(task)
