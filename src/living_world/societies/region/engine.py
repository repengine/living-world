"""Freeze perceptions, gather independent intentions, bind consequences, publish in stable order."""

from pathlib import Path

from ...domain import Invalid, content_digest
from ..archive import SCHEMA, Journal
from ..engine import Ask, many
from ..minds import Task
from ..model import Command, Memory
from .events import delay
from .life import Life
from .state import COAST, Activity, Choice, Finding, H, Region, Resident, schedule
from .views import Packet, evidence, inbox, offline, perspective, present, referee, safe


def journey(w: Region, p: Resident, dest: str) -> int:
    if dest == p.place:
        return 0
    return 12 * H if w.sites[p.place] != w.sites[dest] else H // 2


def physical(w: Region, n: str, c: Choice) -> bool:
    p = w.people[n]
    return (
        c.act == "physical"
        and not c.target
        and not c.speech
        and (
            not c.item
            or c.item == p.place
            or (c.item in w.goods and w.goods[c.item].keeper == n and w.goods[c.item].site == p.place)
        )
    )


class Session(Life):
    def __init__(self, w: Region, ask: Ask = offline, workers: int = 1) -> None:
        super().__init__(w)
        self.ask = ask
        self.workers = workers

    def pause(self, n: str, action: str) -> bool:
        p = self.w.people[n]
        a = p.task or p.held
        if not a:
            return False
        if action == "resume" and p.held and p.place == a.site:
            a.due = self.w.at + a.remaining
            p.task = a
            p.held = None
        elif action == "pause" and p.task:
            a.remaining = a.due - self.w.at
            p.held = a
            p.task = None
        elif action == "cancel":
            if a.kind == "deliver":
                p.food += a.supplies
            else:
                p.materials += a.supplies
            p.task = p.held = None
        else:
            return False
        self.emit(n, action, a.kind, a.origin)
        return True

    def start(self, n: str, c: Choice, source: int, r: Finding | None = None) -> bool:
        w = self.w
        p = w.people[n]
        kind = c.act
        if p.task or p.held:
            return False
        duration = H
        reserved = prior = 0
        if kind in ("travel", "return", "deliver"):
            if kind == "return":
                c = c.model_copy(update={"travel": p.previous_home or p.home})
                kind = "travel"
            if c.travel not in w.sites:
                return False
            duration = journey(w, p, c.travel)
            if kind == "deliver":
                if c.target not in p.ties or not 0 < c.share <= p.food:
                    return False
                reserved = c.share
                p.food -= reserved
                duration += 600
            elif not duration:
                self.emit(n, "present", p.place, source)
                return True
        elif kind == "repair":
            if p.place != "Inn" or not p.materials or w.facts["Inn/roof"].value == "patched and dry":
                return False
            p.materials -= 1
            reserved = 1
            prior = w.facts["Inn/roof"].source
        elif kind == "physical" and r and safe(w, r) and physical(w, n, c):
            duration = r.duration
            fact = w.facts.get((c.item or p.place) + "/" + r.property)
            prior = fact.source if fact else 0
        elif kind not in ("work", "rest"):
            return False
        if kind == "work":
            duration = 4 * H
        if kind == "work" and (p.place != p.shift or not 6 <= w.at // H % 24 < 20):
            return False
        origin = self.emit(
            n, "start", kind + " " + c.travel, source, reserved=reserved, due=w.at + duration
        )
        if p.current == "work":
            self.emit(n, "interrupted", "Shift left early", p.last_change, origin)
        p.task = Activity(
            start=w.at,
            due=w.at + duration,
            kind=kind,
            site=p.place,
            origin=origin,
            choice=c,
            ruling=r,
            supplies=reserved,
            prior=prior,
        )
        p.current = kind if kind != "work" else "manual"
        return True

    def choose(
        self, n: str, c: Choice, r: Finding | None = None, frozen: list[Memory] | None = None
    ) -> None:
        w = self.w
        p = w.people[n]
        refs = evidence(p) if frozen is None else frozen
        if any(i < 1 or i > len(refs) for i in c.evidence):
            self.emit(n, "invalid evidence", "No matching local observation")
            c = c.model_copy(update={"evidence": []})
        causes = [refs[i - 1].event for i in c.evidence]
        why = p.signal or "Private review"
        self.emit(n, "wake", why, p.signal_source, remember=False)
        p.signal = ""
        p.signal_source = 0
        source = self.emit(
            n, "choice", c.model_dump_json(exclude_defaults=True), *causes, remember=False
        )
        mail = inbox(w, n)
        if mail:
            p.last_report = mail.delivered
        p.decisions_today += 1
        p.reviews += 1
        p.ambition = c.ambition or p.ambition
        p.plan = c.plan or p.plan
        p.watch = c.trigger or p.watch
        if c.concern is not None:
            p.private = c.concern
        if c.outlook:
            p.outlook = c.outlook
        if c.reflection:
            self.emit(n, "reflection", c.reflection, source)
        p.next_review = w.at + (min(c.hours * H, delay(p)) if c.deadline else delay(p))
        self.consider(n, c, source, causes)
        if c.act == "travel" and c.travel == p.place and c.target and c.speech:
            c = c.model_copy(update={"act": "ask"})
        if c.act == "continue":
            return
        if (
            c.act == "routine"
            and 0 <= c.hour < 24
            and c.habit in {"sleep", "chores", "leisure", "study", "work", "rest"}
        ):
            p.habits[c.hour] = c.habit
            p.standing_reason = c.motive or c.intent
            self.emit(n, "standing", f"{c.hour} · {c.habit}", source)
            return
        if c.act in {"travel", "deliver", "return", "repair", "work", "rest", "physical"}:
            ok = self.start(n, c, source, r)
        else:
            ok = self.interact(n, c, source)
        if not ok:
            self.emit(n, "blocked", c.act + " · unavailable or lacks authority", source)

    def consider(self, n: str, c: Choice, source: int, causes: list[int]) -> None:
        """Version-specific private deliberation after recording the original choice."""

    def recall(self, n: str) -> list[Memory]:
        return evidence(self.w.people[n])

    def resolve(self, choices: dict[str, Choice]) -> None:
        w = self.w
        frozen = {n: self.recall(n) for n in choices}
        packets = {}
        cache = {}
        for n, c in choices.items():
            if physical(w, n, c):
                t = referee(w, n, c)
                key = content_digest([t.view, t.question])
                if key not in w.precedents:
                    packets[n] = t
                cache[n] = key
        results = many(list(packets.values()), self.ask, self.workers)
        rulings = {}
        for n, r in zip(packets, results, strict=True):
            if isinstance(r, Finding) and safe(w, r):
                rulings[n] = r
                if r.reusable and not r.uncertain:
                    w.precedents[cache[n]] = r
        for n, c in choices.items():
            self.choose(n, c, rulings.get(n, w.precedents.get(cache.get(n, ""))), frozen[n])

    def think(self) -> None:
        w = self.w
        tasks: list[Task] = []
        for n, p in w.people.items():
            if (
                n == w.player
                or p.decisions_today >= 8
                or p.task
                or not present(p, p.place)
                or not (p.signal or p.next_review <= w.at)
            ):
                continue
            tasks.append(
                Packet(
                    role="Character",
                    actor=n,
                    view=perspective(w, n),
                    question=p.signal or "Private review of your life and current plans.",
                )
            )
        choices = {}
        for t, c in zip(tasks, many(tasks, self.ask, self.workers), strict=True):
            if not isinstance(c, Choice):
                raise Invalid("Expected regional choice")
            choices[t.actor] = c
        self.resolve(choices)

    def player(self, cmd: Command) -> None:
        w = self.w
        n = cmd.actor or w.player
        if n in w.people and not w.people[n].alive:
            raise Invalid("Choose a living resident")
        if cmd.kind == "enter" and not w.player:
            if n not in w.people:
                if not n.isalpha():
                    raise Invalid("Enter a name")
                w.people[n] = Resident(
                    age=24,
                    work="traveler",
                    home="Inn",
                    place="Inn",
                    birthplace="abroad",
                    residence=COAST,
                    shift="Inn",
                    vocation="traveler",
                    voice="",
                    history=cmd.text,
                    private="",
                    ties={},
                    habits=schedule("traveler", 24),
                )
                w.initial_cash += w.people[n].coins
                w.initial_food += w.people[n].food
            w.player = n
            w.people[n].standing = False
            self.emit(n, "entered", n)
            return
        if not w.player or n != w.player:
            raise Invalid("Enter on a branch first")
        p = w.people[n]
        if cmd.kind == "direction":
            r = Finding(ordinary=cmd.text, property="detail")
            if not safe(w, r) or p.place + "/detail" in w.facts:
                raise Invalid("Incompatible Direction. Branch earlier.")
            self.fact(n, p.place, "detail", cmd.text, self.emit(n, "direction", cmd.text))
        elif cmd.kind == "say":
            self.resolve({n: Choice(act="ask", intent="Speak", speech=cmd.text, target=cmd.target)})
        elif cmd.kind == "action":
            if cmd.text in {"pause", "resume", "cancel"}:
                if not self.pause(n, cmd.text):
                    raise Invalid("No such activity")
            elif cmd.text in {"authorize", "withdraw"}:
                p.standing = cmd.text == "authorize"
                self.emit(n, "standing", cmd.text)
            else:
                try:
                    choice = Choice.model_validate_json(cmd.text)
                except ValueError as exc:
                    raise Invalid("Provide a valid Choice") from exc
                self.resolve({n: choice})
        else:
            raise Invalid("Unsupported command")

    def boundaries(self) -> list[int]:
        return []

    def step(self, cmd: Command) -> None:
        w = self.w
        if cmd.kind not in ("advance", "wait"):
            self.player(cmd)
        else:
            times = [cmd.until, w.next_tick] + [p.task.due for p in w.people.values() if p.task]
            times.extend(x.delivery for x in w.letters if x.status == "sent" and x.delivery > w.at)
            w.at = min(times + self.boundaries())
            for n in w.people:
                self.finish(n)
            if w.next_tick == w.at:
                self.tick()
            self.mail()
            self.think()
            self.mail()
        w.check()


class Regional(Journal[Region]):
    model = Region

    def __init__(self, root: Path) -> None:
        super().__init__(root / "region", "region.sqlite3", SCHEMA)

    def frame(self, w: Region, ask: Ask, workers: int) -> Session:
        return Session(w, ask, workers)

    def offline(self, task: Task) -> Choice | Finding:
        return offline(task)
