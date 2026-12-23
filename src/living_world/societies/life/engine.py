"""Advance to the next physical boundary, never by wall time or provider order."""

from ...domain import DAY, Invalid
from ...mechanics import draw
from ..engine import Ask, many, propose
from ..minds import Task
from ..model import Command, Event, Proposal
from ..region.state import H
from . import activities, knowledge, material, people, social
from .contracts import Intention, Opportunity
from .routing import MAJOR, SPEAK, decision, job
from .world import World


def choices(w: World, n: str, private: bool = True) -> list[Opportunity]:
    options = people.options(w, n, private)
    if material.detained(w, n):
        return people.rank(
            w,
            n,
            [
                x
                for x in options
                if x.kind in {"rest", "sleep", "eat", "wash", "study"}
                and x.site in {"", w.people[n].place}
            ]
            + [Opportunity(kind="rest", site=w.people[n].place, familiar=True)],
        )
    if private:
        options += material.options(w, n) + knowledge.options(w, n)
    else:
        options = [
            a for a in options if a.familiar and a.kind not in MAJOR | SPEAK and a.owner != "social"
        ]
    return people.rank(w, n, options)


def pick(w: World, n: str, options: list[Opportunity], reply: Proposal | None) -> Opportunity:
    if reply:
        return options[int(reply.intent) - 1]
    if not options:
        return Opportunity(kind="rest", familiar=True)
    tied = [a for a in options if a.score == options[0].score]
    if len(tied) < 2:
        return options[0]
    cursor = w.streams.get("tie:" + n, 0)
    i = draw(w, "tie:" + n, len(tied))
    w.emit(
        n,
        "tie",
        "Equally attractive familiar activities",
        [],
        changes={"seed": w.seed, "cursor": cursor, "sides": len(tied), "selected": i},
    )
    return tied[i - 1]


def resolve(w: World, n: str, a: Intention, owner: str) -> None:
    if material.detained(w, n) and (
        a.kind not in {"rest", "sleep", "eat", "wash", "study"}
        or a.site
        and a.site != w.people[n].place
    ):
        raise Invalid("Held pending review")
    if owner == "social":
        people.apply(w, n, a)
    elif a.kind != "continue":
        activities.begin(w, n, a, owner)


def order(w: World, plans: dict[str, Opportunity]) -> list[str]:
    """Contested facilities have an independent stream. Older reservations stand."""
    order = sorted(plans)
    groups: dict[str, list[str]] = {}
    for n in order:
        a = plans[n]
        if a.kind in {"repair", "experiment", "buy", "sell", "order"}:
            groups.setdefault(a.kind + "/" + a.site + "/" + a.item, []).append(n)
    for key, group in sorted(groups.items()):
        if len(group) < 2:
            continue
        positions = [order.index(n) for n in group]
        stream = "claims:" + key
        for i in range(len(group) - 1, 0, -1):
            cursor = w.streams.get(stream, 0)
            j = draw(w, stream, i + 1) - 1
            group[i], group[j] = group[j], group[i]
            w.emit(
                "",
                "priority",
                key,
                [],
                changes={"cursor": cursor, "seed": w.seed, "sides": i + 1, "selected": j + 1},
            )
        for pos, k in zip(positions, group, strict=True):
            order[pos] = k
    return order


class Clock:
    def __init__(self, w: World, ask: Ask, workers: int = 1) -> None:
        self.w = w
        self.ask = ask
        self.workers = workers
        self.events: list[Event] = []
        self.interrupt = False

    def decide(self, only: str = "") -> None:
        w = self.w
        menus: dict[str, list[Opportunity]] = {}
        tasks: list[Task] = []
        for n in sorted(w.people):
            p = w.people[n]
            if not p.alive or only and n != only or n == w.player and not p.standing or p.destination:
                continue
            busy = n in w.activities
            if busy and not only:
                continue
            why = (
                people.attention(w, n)
                if w.routes and n != w.player and w.consulted.get(n, -1) != w.at
                else ""
            )
            if only and not why:
                continue
            menu = choices(w, n, bool(why))
            if only:
                menu = [a for a in menu if a.owner == "social"] + [
                    Opportunity(kind="continue", familiar=True)
                ]
            menus[n] = menu
            if why and menu:
                tasks.append(job(w, n, why, menu))
        replies = {
            t.actor: propose(answer)
            for t, answer in zip(tasks, many(tasks, self.ask, self.workers), strict=True)
        }
        plans = {n: pick(w, n, menu, replies.get(n)) for n, menu in menus.items()}
        sequence = order(w, plans)
        # Speak while everyone is still present. Later decisions see delivered words,
        # never a proposal or a private motive. Keep existing jobs running during replies.
        immediate = [n for n in sequence if plans[n].owner == "social"]
        for n in immediate:
            self.execute(n, plans[n], replies.get(n))
        if only:
            return
        for n in sorted(
            {
                plans[k].target
                for k in immediate
                if plans[k].kind in {"ask", "counter", "propose", "follow up"}
            }
        ):
            if n and n != w.player and n not in replies and social.inbox(w, n):
                self.decide(n)
        for n in sequence:
            if n not in immediate:
                self.execute(n, plans[n], replies.get(n))
            if n not in w.activities:
                routine = pick(w, n, choices(w, n, False), None)
                if routine.kind == "continue":
                    routine = Opportunity(kind="rest", familiar=True)
                self.execute(n, routine, None)

    def execute(self, n: str, a: Opportunity, answer: Proposal | None) -> None:
        w = self.w
        try:
            action = decision(w, n, a, answer)
            resolve(w, n, action, a.owner)
        except Invalid as exc:
            w.emit(n, "failed", f"{a.kind} · {exc}")
        finally:
            w.cause = 0

    def advance(self, end: int) -> None:
        w = self.w
        while w.at < end:
            if w.at >= w.next_tick:
                self.decide()
                w.next_tick = (w.at // H + 1) * H
            w.at = min(
                [end, w.next_tick]
                + [t.due for t in w.activities.values()]
                + [p.arrival for p in w.people.values() if p.arrival]
            )
            activities.arrive(w)
            if w.at == w.next_tick:
                self.elapsed()
            activities.finish(w)
            if w.at == w.next_tick:
                social.tick(w)
                material.hourly(w)
                if w.at % DAY == 0:
                    material.daily(w)
                    knowledge.daily(w)
                    for town in sorted(w.weather):
                        w.weather[town] = w.config.weather[
                            draw(w, "weather:" + town, len(w.config.weather)) - 1
                        ]
                if self.interrupt or w.player and not w.people[w.player].alive:
                    self.interrupt = True
                    break
        w.check()

    def elapsed(self) -> None:
        w = self.w
        for n, p in sorted(w.people.items()):
            if not p.alive:
                continue
            prior_danger = w.minds[n].danger
            people.hourly(w, n, p.current or "idle")
            if n == w.player and w.minds[n].danger and not prior_danger:
                self.interrupt = True
            if not p.alive:
                if n in w.activities:
                    activities.interrupt(w, n, True)
                w.suspended.pop(n, None)
                material.death(w, n)
            elif not p.destination and p.current != "sleep":
                knowledge.observe(w, n)

    def step(self, cmd: Command) -> None:
        from .play import command

        w = self.w
        w.events = []
        if w.ended:
            raise Invalid("This story has ended")
        if cmd.kind in {"advance", "wait"}:
            if bool(w.player) != (cmd.kind == "wait") or w.player and not w.people[w.player].alive:
                raise Invalid("Choose a valid viewpoint")
            self.advance(min(cmd.until, w.at + w.config.journal_hours * H))
        else:
            command(self, cmd)
            w.check()
        self.events = w.events
        w.events = []
