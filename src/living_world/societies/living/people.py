"""Private interpretations, conversational turns and material agreements."""

from ...domain import Invalid
from ..engine import many
from ..model import Memory
from ..region.state import Choice, Exchange, Finding, H
from ..region.views import inbox, nearby, present
from .economy import Economy, rooms
from .minds import Private, Thought, recall, view
from .world import Project, Tender, Tie


def plain(c: Choice) -> Choice:
    return Choice.model_validate(c.model_dump(include=set(Choice.model_fields)))


class People(Economy):
    def recall(self, n: str) -> list[Memory]:
        return recall(self.world, n)

    def encounter(self, n: str, t: str, work: bool = False) -> Tie:
        life = self.world.lives[n]
        self.w.people[n].ties.setdefault(t, "acquaintance")
        tie = life.ties.setdefault(t, Tie(relation="acquaintance"))
        tie.last = self.w.at
        tie.contact += 1
        tie.shared += int(work)
        return tie

    def consider(self, n: str, c: Choice, source: int, causes: list[int]) -> None:
        w = self.world
        life = w.lives[n]
        life.last_choice = w.at
        w.intent_queue.pop(n, None)
        mail = inbox(w, n)
        if mail and c.act not in ("reply", "ballot"):
            mail.status = "unanswered"
        if not isinstance(c, Thought):
            return
        life.mood = c.feeling or life.mood
        life.interpretation = c.reflection or life.interpretation
        life.wish = c.ambition or life.wish
        if c.import_units and not self.shipment(
            "Mainland",
            n,
            "oak",
            c.import_units,
            c.import_units * 4,
            36 + w.hours_delayed,
            "coastal packet",
        ):
            self.emit(n, "blocked", "Cannot fund the requested delivery", source)
        if c.standing_order:
            self.order(n, c.standing_order, source)
        if c.permit:
            life.budget = c.permit
        if c.seek in life.ties:
            life.willingness = c.seek
        if (
            c.impression
            and c.about
            and c.about != n
            and (c.about in life.ties or c.about in nearby(w, w.people[n].place))
        ):
            tie = life.ties.setdefault(c.about, Tie(relation="acquaintance"))
            tie.preference = c.impression
            key = self.emit(n, "impression", c.about + " · " + c.impression, source, *causes)
            tie.impressions = (
                tie.impressions
                + [Memory(event=key, at=w.at, source=n, kind="impression", text=c.impression)]
            )[-5:]
        if c.belief or c.reflection:
            text = c.belief or c.reflection
            key = self.emit(n, "interpretation", text, source, *causes, remember=False)
            m = Memory(event=key, at=w.at, source=n, kind="interpretation", text=text)
            life.important = (life.important + [m])[-16:]
            if c.belief:
                life.beliefs[c.about or "self"] = m
        if 1 <= c.revise <= len(life.plans):
            old = life.plans[c.revise - 1]
            old.stage = c.stage
            old.obstacle = c.obstacle
            old.aim = c.goal or old.aim
            old.due = w.at + c.after * H
            self.emit(n, "revision", old.stage + " · " + old.aim, source, old.origin)
        elif c.goal:
            life.plans.append(
                Project(
                    aim=c.goal,
                    reason=c.motive,
                    origin=source,
                    since=w.at,
                    due=w.at + c.after * H,
                    peer=c.about,
                    obstacle=c.obstacle,
                )
            )
        if c.quit_team and n in w.partners:
            peer = w.partners.pop(n)
            w.partners.pop(peer)
            self.emit(n, "withdrew", peer, source)
        life.next_topic = ""
        if c.act == "continue" and c.intent:
            self.emit(n, "intent", c.intent, source, remember=False)

    def interact(self, n: str, c: Choice, source: int) -> bool:
        if not super().interact(n, c, source):
            return False
        if c.act == "resign":
            self.w.people[n].shift = self.world.lives[n].anchor
        return True

    def start(self, n: str, c: Choice, source: int, r: Finding | None = None) -> bool:
        return super().start(n, plain(c), source, r)

    def send(self, n: str, c: Choice, source: int, motion: int = 0) -> bool:
        w = self.world
        if c.act == "ask" and (
            c.target not in w.people or not present(w.people[c.target], w.people[n].place)
        ):
            return False
        if not super().send(n, plain(c), source, motion):
            return False
        x = w.letters[-1]
        if x.channel == "speech":
            x.expires = w.at + H
            self.encounter(n, c.target)
        if isinstance(c, Thought):
            if c.audible and x.channel == "speech":
                witnesses = [k for k in nearby(w, w.people[n].place) if k not in (n, c.target)]
                if witnesses:
                    self.emit(n, "overheard", c.speech, x.cause, seen=witnesses)
            if c.deal:
                w.tenders.append(
                    Tender(
                        seller=n,
                        buyer=c.target,
                        kind=c.deal,
                        item=c.item,
                        units=c.units,
                        want=c.want,
                        return_units=c.return_units,
                        price=c.price,
                        cause=x.cause,
                        due=x.expires,
                    )
                )
            elif c.close and c.act == "ask":
                x.terms.act = "letter"
        return True

    def mail(self) -> None:
        w = self.world
        new = [x for x in w.letters if x.status == "sent" and x.delivery <= w.at]
        interrupted = {n: (p.signal, p.signal_source) for n, p in w.people.items() if p.signal}
        super().mail()
        for x in new:
            if not x.delivered:
                continue
            n = x.recipient
            p = w.people[n]
            life = w.lives[n]
            self.encounter(n, x.sender)
            life.next_topic = x.sender
            if (
                x.status == "read"
                and x.channel == "speech"
                and p.signal_source == x.delivered
                and n != w.player
            ):
                p.signal, p.signal_source = interrupted.get(n, ("", 0))
            elif x.channel == "speech":
                w.intent_queue[n] = w.at + 120
            if x.terms.speech:
                m = Memory(
                    event=x.delivered, at=w.at, source=x.sender, kind="report", text=x.terms.speech
                )
                life.important = (life.important + [m])[-16:]
        for deal in w.tenders:
            if deal.status == "offered" and deal.due <= w.at:
                deal.status = "expired"

    def lodgings(self, n: str) -> str:
        return self.w.people[n].shift

    def consent(self, n: str, x: Exchange) -> bool:
        w = self.world
        if x.terms.act == "offer" and (
            x.terms.item not in w.titles or w.titles[x.terms.item].kind in {"dwelling", "land", "rooms"}
        ):
            return False
        if x.terms.act == "lodge" and rooms(w, w.people[n].place) < 1:
            return False
        deal = next((d for d in w.tenders if d.cause == x.cause), None)
        if deal:
            return self.settle(deal)
        if not super().consent(n, x):
            return False
        if x.terms.act == "offer":
            users = w.titles[x.terms.item].users
            if x.sender in users:
                users.remove(x.sender)
            if n not in users:
                users.append(n)
        return True

    def reply(self, n: str, c: Choice, source: int) -> bool:
        w = self.world
        x = inbox(w, n)
        if not x or c.target and c.target != x.sender:
            return False
        if x.motion:
            return super().reply(n, c, source)
        if x.channel == "speech" and not present(w.people[x.sender], w.people[n].place):
            x.status = "missed"
            return False
        status = {
            "accept": "accepted",
            "ignore": "ignored",
            "counter": "countered",
            "decline": "declined",
            None: "answered",
        }[c.response]
        if status == "accepted":
            if not self.consent(n, x):
                status = "blocked"
            else:
                for a, b, text in ((n, x.sender, c.promise), (x.sender, n, x.terms.promise)):
                    if text:
                        w.people[a].promises[b] = text
                        w.people[a].commitments[b] = source
                if x.terms.act == "order":
                    w.people[n].terms[x.terms.office] = x.terms.speech
        x.status = status
        for deal in w.tenders:
            if deal.cause == x.cause:
                deal.status = status
        x.answered = self.emit(n, status, x.sender + " · " + x.terms.act, source, x.delivered)
        if status == "ignored" or not c.speech:
            return True
        answer = Choice(
            act="letter" if isinstance(c, Thought) and c.close else "ask",
            intent="Answer",
            speech=c.speech,
            target=x.sender,
        )
        if x.channel == "letter":
            answer.act = "letter"
        return self.send(n, answer, x.answered)

    def think(self) -> None:
        w = self.world
        if w.policy != "full":
            return
        tasks = []
        for n, p in w.people.items():
            life = w.lives[n]
            if (
                n == w.player
                or p.task
                or not present(p, p.place)
                or life.last_choice == w.at
                or w.intent_queue.get(n, 0) > w.at
            ):
                continue
            if not p.signal and p.next_review > w.at:
                continue
            tasks.append(
                Private(
                    actor=n,
                    role="Character" if p.signal else "Reflection",
                    view=view(w, n),
                    question=p.signal
                    or "Consider how your life is going, what matters today and when you will act.",
                )
            )
        choices: dict[str, Choice] = {}
        for t, answer in zip(tasks, many(list(tasks), self.ask, self.workers), strict=True):
            if not isinstance(answer, Thought):
                raise Invalid("Private decision missing")
            choices[t.actor] = answer
        self.resolve(choices)
