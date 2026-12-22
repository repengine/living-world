"""A round has a single writer. Workers only see serialized, frozen perspectives."""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from ..domain import DAY, Check, Invalid
from ..mechanics import attempt, draw
from .minds import Task, perspective, thinking
from .model import Command, Event, Memory, Mind, Parcel, Proposal, Ruling, Society

Ask = Callable[[Task], Proposal | Ruling]


def many(tasks: list[Task], ask: Ask, workers: int) -> list[Proposal | Ruling]:
    if len(tasks) < 2 or workers == 1:
        return [ask(t) for t in tasks]
    with ThreadPoolExecutor(min(4, workers)) as pool:
        return list(pool.map(ask, tasks))


def propose(r: Proposal | Ruling) -> Proposal:
    if not isinstance(r, Proposal):
        raise Invalid("Expected an intention")
    return r


def next_time(w: Society, end: int) -> int:
    times = [end, (w.at // DAY + 1) * DAY, w.shipment]
    for n, a in w.people.items():
        if not a.alive:
            continue
        if a.arrival:
            times.append(a.arrival)
        if n != w.player:
            times.append(max(a.busy, a.next_at, a.arrival))
    times.extend(w.births.values())
    times.extend(g.next_at for g in w.groups.values())
    times.extend(p.at for p in w.parcels)
    return max(w.at, min(times))


def review_in(a: Mind, p: Proposal) -> int:
    if a.hungry_days or a.sick_until > 0 and "hungry" in a.conditions:
        return min(6, p.hours) * 3600
    if p.deadline:
        return min(p.hours, 336) * 3600
    if p.routine:
        return 14 * DAY
    if p.promise or p.give or p.share:
        return 3 * DAY
    return 7 * DAY


class Round:
    def __init__(self, w: Society, ask: Ask, workers: int = 4) -> None:
        self.w = w
        self.ask = ask
        self.workers = workers
        self.events: list[Event] = []
        self.interrupt = False

    def emit(
        self,
        who: str,
        kind: str,
        text: str,
        seen: list[str],
        causes: list[int] | None = None,
        check: Check | None = None,
        changes: dict[str, int] | None = None,
    ) -> int:
        w = self.w
        w.serial += 1
        ev = Event(
            number=w.serial,
            at=w.at,
            actor=who,
            kind=kind,
            text=text,
            audience=sorted(set(seen)),
            causes=sorted(set(c for c in causes or [] if c)),
            check=check,
            changes=changes or {},
        )
        if any(c >= ev.number for c in ev.causes):
            raise Invalid("Invalid causal link")
        self.events.append(ev)
        for n in ev.audience:
            a = w.people[n]
            m = Memory(event=ev.number, at=w.at, source=who, kind=kind, text=text)
            a.recent.append(m)
            if len(a.recent) > 12:
                older = a.recent.pop(0)
                if older.kind not in {"weather", "routine", "travel"}:
                    a.remembered = (a.remembered + [older])[-12:]
            if (who != n or kind == "arrival") and (
                kind in a.wake_on
                or kind
                in {
                    "report",
                    "shortage",
                    "danger",
                    "transfer",
                    "promise",
                    "proposal",
                    "arrival",
                    "loss",
                }
            ):
                a.cause = w.serial
                if kind == "report":
                    a.exchanges = a.exchanges + 1 if w.at - a.last_report < 3600 else 1
                    a.last_report = w.at
                if kind != "report" or a.exchanges <= 3:
                    a.next_at = min(a.next_at, w.at + 600)
                if n == w.player and kind in {"danger", "report", "shortage", "loss", "proposal"}:
                    self.interrupt = True
        return w.serial

    def present(self, n: str) -> list[str]:
        w = self.w
        return [
            k
            for k, a in w.people.items()
            if a.alive and a.place == w.people[n].place and not a.destination
        ]

    def physical(self, old: int) -> None:
        w = self.w
        for n, a in w.people.items():
            if a.arrival and a.arrival <= w.at:
                a.place = a.destination
                a.destination = ""
                a.arrival = 0
                self.emit(n, "arrival", f"{n} arrived at {a.place}.", self.present(n), [a.cause])
        for p in list(w.parcels):
            if p.at <= w.at:
                w.parcels.remove(p)
                if w.people[p.target].alive:
                    self.emit(p.sender, "report", p.claim, [p.target], [p.cause])
        for parent, due in list(w.births.items()):
            if due <= w.at:
                del w.births[parent]
                guardian = w.people[parent]
                if guardian.alive:
                    child = f"Child of {parent} {w.serial}"
                    w.people[child] = Mind(
                        age=0,
                        work="dependent",
                        home=guardian.home,
                        place=guardian.place,
                        history="Newborn",
                        voice="",
                        private="",
                        ties={parent: "parent"},
                        guardian=parent,
                        next_at=w.at + 14 * DAY,
                        food=0,
                        coins=0,
                    )
                    guardian.ties[child] = "child"
                    self.emit(parent, "birth", f"{child} was born.", self.present(parent))
        if w.at == w.shipment:
            amount = len(w.people) * 4
            w.stock += amount
            w.shipment += 14 * DAY
            self.emit(
                "Supply",
                "import",
                f"{amount} units of {w.supply} arrived.",
                list(w.groups[next(iter(w.groups))].members),
                changes={"stock": amount},
            )
        if w.at // DAY == old // DAY:
            return
        day = w.at // DAY
        season = day % 365 // 91
        r = draw(w, "environment", 12)
        w.weather = w.conditions[3 if r <= 1 + int(season == 3) else r % 3]
        names = [k for k, a in w.people.items() if a.alive]
        self.emit("Environment", "weather", w.weather, names)
        # Daily subsistence is an aggregated standing activity. Rotate access to scarce stock.
        produced = 0
        consumed = 0
        sold = 0
        for n in names[day % max(1, len(names)) :] + names[: day % max(1, len(names))]:
            a = w.people[n]
            if day % 365 == 0:
                a.age += 1
                if a.age >= 18:
                    a.guardian = ""
            if (
                a.age >= 16
                and not a.destination
                and max(a.busy, a.sick_until) <= w.at
                and w.weather != w.conditions[3]
                and (n != w.player or a.plan)
            ):
                qty = 1 + int(day % 3 == 0)
                a.food += qty
                produced += qty
            if a.food <= 1 and a.guardian and a.age < 18:
                # Household provisioning is a standing responsibility. Do not
                # spend the player's stores, or draw on anyone absent.
                adults = [
                    k
                    for k, b in w.people.items()
                    if b.alive
                    and b.age >= 18
                    and k != w.player
                    and not b.destination
                    and b.place == a.place
                    and (b.home == a.home or k == a.guardian)
                    and b.food > 1
                ]
                if adults:
                    donor = max(adults, key=lambda k: (w.people[k].food, k == a.guardian, k))
                    w.people[donor].food -= 1
                    a.food += 1
                    self.emit(
                        donor,
                        "care",
                        f"Shared one unit with {n}.",
                        [donor, n],
                        changes={donor: -1, n: 1},
                    )
            if a.food <= 1 and w.stock and a.coins and n != w.player:
                a.coins -= 1
                w.treasury += 1
                w.stock -= 1
                sold += 1
                a.food += 1
            if a.food:
                a.hungry_days = 0
                a.food -= 1
                consumed += 1
                if "hungry" in a.conditions:
                    a.conditions.remove("hungry")
            elif "hungry" not in a.conditions:
                a.conditions.append("hungry")
                self.emit("Supply", "shortage", f"No {w.supply} left for {n}.", [n])
            if "hungry" in a.conditions:
                a.hungry_days += 1
                if a.hungry_days == 3:
                    a.sick_until = w.at + 3 * DAY
                    self.emit(
                        n, "danger", "Prolonged shortage is now life-threatening.", self.present(n)
                    )
                if a.hungry_days >= 6:
                    self.death(n)
                    continue
            if day % 30 == 0:
                for creditor, debt in list(a.debts.items()):
                    if n != w.player and a.coins and w.people[creditor].alive:
                        a.coins -= 1
                        w.people[creditor].coins += 1
                        a.debts[creditor] = debt - 1
                        if debt == 1:
                            del a.debts[creditor]
                        self.emit(
                            n,
                            "transfer",
                            f"{n} repaid one coin to {creditor}.",
                            [n, creditor],
                            changes={n: -1, creditor: 1},
                        )
        self.emit(
            "Stores",
            "routine",
            f"Daily {w.resource} and consumption",
            [],
            changes={"production": produced, "consumption": -consumed, "stock": -sold, "sales": sold},
        )

    def death(self, n: str) -> None:
        w = self.w
        a = w.people[n]
        seen = list(set(self.present(n)) | {n})
        a.alive = False
        a.arrival = 0
        a.destination = ""
        kin = [k for k in [a.partner, *a.ties] if k and w.people[k].alive]
        if kin:
            heir = kin[0]
            w.people[heir].coins += a.coins
            a.coins = 0
            for item, owner in list(w.assets.items()):
                if owner == n:
                    w.assets[item] = heir
                    w.offers.pop(item, None)
            for child in w.people.values():
                if child.guardian == n:
                    child.guardian = heir
        if a.partner:
            w.people[a.partner].partner = ""
            a.partner = ""
        self.emit(n, "loss", f"{n} died after a prolonged shortage.", seen)
        self.interrupt |= n == w.player

    def market(self, proposals: dict[str, Proposal]) -> None:
        w = self.w
        for item, owner in sorted(w.assets.items()):
            seller = w.people[owner]
            if not seller.alive:
                continue
            if owner in proposals and proposals[owner].item == item:
                price = proposals[owner].price
                if price:
                    w.offers[item] = price
                else:
                    w.offers.pop(item, None)
                self.emit(
                    owner,
                    "offer",
                    f"{item} offered at {price}" if price else f"{item} withdrawn",
                    self.present(owner),
                )
                continue
            if item not in w.offers:
                continue
            bids = {
                k: p.price
                for k, p in proposals.items()
                if p.item == item
                and k != owner
                and k in self.present(owner)
                and w.offers[item] <= p.price <= w.people[k].coins
                and not p.travel
            }
            if not bids:
                continue
            best = max(bids.values())
            leaders = sorted(k for k, v in bids.items() if v == best)
            buyer = leaders[draw(w, "market", len(leaders)) - 1] if len(leaders) > 1 else leaders[0]
            w.assets[item] = buyer
            del w.offers[item]
            w.people[buyer].coins -= best
            seller.coins += best
            self.emit(
                owner,
                "transfer",
                f"{buyer} bought {item} for {best} coins.",
                [owner, *bids],
                changes={owner: best, buyer: -best},
            )

    def bodies(self) -> None:
        w = self.w
        for name, g in w.groups.items():
            if g.next_at > w.at:
                continue
            members = [n for n in g.members if w.people[n].alive]
            g.next_at = w.at + 30 * DAY
            if not members:
                continue
            view = json.dumps(
                dict(
                    members=members,
                    funds=g.funds,
                    mandate=g.mandate,
                    minutes=g.minutes[-3:],
                    policy=g.policy,
                )
            )
            p = propose(
                self.ask(
                    Task(
                        role="Faction",
                        actor=name,
                        view=view,
                        question="Propose one feasible policy for a member vote. Use give and target only for a grant.",
                    )
                )
            )
            voters = [n for n in members if n != w.player]
            votes = many(
                [
                    thinking(
                        w,
                        n,
                        "Independently vote on "
                        + name
                        + " proposal: "
                        + p.intent
                        + ". Return vote true or false.",
                    )
                    for n in voters
                ],
                self.ask,
                self.workers,
            )
            support = [n for n, x in zip(voters, votes, strict=True) if propose(x).vote]
            accepted = len(support) * 2 > len(members)
            line = f"{name} {'adopted' if accepted else 'declined'} {p.intent} ({len(support)}/{len(members)})."
            g.minutes.append(line)
            if accepted:
                g.policy = p.intent
                if p.target in members and p.give <= g.funds and p.give:
                    g.funds -= p.give
                    w.people[p.target].coins += p.give
                    self.emit(
                        name,
                        "transfer",
                        f"Granted {p.give} coins to {p.target}",
                        members,
                        changes={name: -p.give, p.target: p.give},
                    )
            self.emit(name, "meeting", line, members)
            if w.player in members:
                self.emit(name, "proposal", "Your vote was reserved. " + line, [w.player])

    def decide(self) -> None:
        w = self.w
        names = sorted(
            n
            for n, a in w.people.items()
            if n != w.player and a.alive and not a.arrival and max(a.next_at, a.busy) <= w.at
        )
        tasks = [thinking(w, n) for n in names]
        proposals = {
            n: propose(x) for n, x in zip(names, many(tasks, self.ask, self.workers), strict=True)
        }
        self.resolve(proposals)
        self.bodies()

    def resolve(self, proposals: dict[str, Proposal]) -> None:
        w = self.w
        tasks = []
        for n, p in proposals.items():
            if not (
                p.routine
                or p.travel
                or p.speech
                or p.give
                or p.promise
                or p.item
                or p.share
                or p.bond
                or p.fulfill
            ):
                tasks.append(
                    Task(
                        role="Adjudicator",
                        actor=n,
                        view=perspective(w, n),
                        question="Resolve only this attempt. " + p.intent,
                    )
                )
        rulings = {t.actor: r for t, r in zip(tasks, many(tasks, self.ask, self.workers), strict=True)}
        # Install all standing plans before notifications can shorten them.
        for n, p in proposals.items():
            a = w.people[n]
            if n != w.player:
                a.next_at = w.at + review_in(a, p)
                a.wake_on = p.wake_on
        if any(not w.people[n].alive or w.people[n].destination for n in proposals):
            raise Invalid("Unavailable actor")
        self.market(proposals)
        for n in sorted(proposals):
            a = w.people[n]
            p = proposals[n]
            if n != w.player:
                a.reviews += 1
                a.plan = p.plan or a.plan
                a.trigger = p.trigger

            if p.item:
                continue
            target = p.target
            if target and (
                target not in w.people or target not in {*a.ties, *self.present(n)} or target == n
            ):
                self.emit(n, "blocked", "No established contact.", [n])
                continue
            if p.reflection and target:
                a.opinions[target] = p.reflection
            causes = [a.cause]
            if p.travel and p.travel != a.place:
                if p.travel not in w.places or (
                    a.age < 16 and a.guardian and w.people[a.guardian].place != p.travel
                ):
                    self.emit(n, "blocked", "Cannot make this journey.", [n])
                    continue
                a.destination = p.travel
                a.arrival = w.at + (7200 if w.weather == w.conditions[3] else 1800)
                self.emit(n, "travel", f"{n} set out for {a.destination}.", [n], causes)
                continue
            if target and w.people[target].alive:
                if p.speech:
                    local = target in self.present(n)
                    event = self.emit(
                        n,
                        "report" if local else "letter",
                        p.speech,
                        [n, target] if local else [n],
                        causes,
                    )
                    if not local:
                        w.parcels.append(
                            Parcel(
                                at=w.at + 21600, sender=n, target=target, claim=p.speech, cause=event
                            )
                        )
                    a.busy = w.at + 300
                    if local and target != w.player:
                        w.people[target].ties.setdefault(n, "acquaintance")
                if target in self.present(n):
                    other = w.people[target]
                    if p.share and a.food >= p.share:
                        a.food -= p.share
                        other.food += p.share
                        self.emit(
                            n,
                            "transfer",
                            f"Shared {p.share} supplies with {target}.",
                            [n, target],
                            causes,
                            changes={n: -p.share, target: p.share},
                        )
                    if p.fulfill and target in a.promises:
                        self.emit(
                            n, "promise", "Fulfilled: " + a.promises.pop(target), [n, target], causes
                        )
                    mutual = (
                        target in proposals
                        and proposals[target].bond == p.bond
                        and proposals[target].target == n
                    )
                    if p.bond == "separate" and a.partner == target:
                        a.partner = other.partner = ""
                        self.emit(n, "bond", "Separated.", [n, target], causes)
                    elif mutual and n < target and min(a.age, other.age) >= 18:
                        if (
                            p.bond == "partner"
                            and not a.partner
                            and not other.partner
                            and a.guardian != target
                            and other.guardian != n
                        ):
                            a.partner = target
                            other.partner = n
                            self.emit(n, "bond", "Became partners.", [n, target], causes)
                        elif p.bond == "family" and a.partner == target and n not in w.births:
                            w.births[n] = w.at + 270 * DAY
                            self.emit(n, "family", "Expecting a child.", [n, target], causes)
                if p.promise and target in self.present(n):
                    a.promises[target] = p.promise
                    self.emit(n, "promise", p.promise, [n, target], causes)
                if p.give:
                    if target in self.present(n) and p.give <= a.coins:
                        a.coins -= p.give
                        w.people[target].coins += p.give
                        self.emit(
                            n,
                            "transfer",
                            f"{n} gave {target} {p.give} coins.",
                            [n, target],
                            causes,
                            changes={n: -p.give, target: p.give},
                        )
                    else:
                        self.emit(n, "blocked", "Transfer unavailable.", [n], causes)
            r = rulings.get(n)
            if isinstance(r, Ruling):
                check = None
                text = r.ordinary
                if r.uncertain:
                    if not r.cost or not r.setback:
                        raise Invalid("Missing stakes")
                    check = attempt(
                        w,
                        r.skill,
                        a.skills.get(r.skill, 0),
                        r.resistance,
                        (text, r.cost, r.setback),
                        stream="society",
                    )
                    text = check.delta
                a.busy = w.at + r.duration
                if r.condition and (not check or check.result == "success"):
                    a.conditions.append(r.condition)
                a.cause = self.emit(n, "action", text, self.present(n), causes, check)
                w.facts[str(a.cause)] = text
            elif p.routine:
                self.emit(n, "routine", p.intent, [n], causes)
            elif not target:
                self.emit(n, "blocked", "A recipient is needed.", [n], causes)

    def step(self, cmd: Command) -> None:
        w = self.w
        if cmd.kind in {"advance", "wait"}:
            if cmd.until < w.at:
                raise Invalid("Cannot rewind")
            old = w.at
            w.at = next_time(w, cmd.until)
            self.physical(old)
            self.decide()
        elif cmd.kind == "delay":
            if w.at != 90 * DAY or "delay" in w.facts:
                raise Invalid("Use a day 90 control fork")
            w.shipment += 30 * DAY
            w.facts["delay"] = "Shipment delayed"
            self.emit("Supply", "intervention", "Next delivery delayed by 30 days.", [])
        elif cmd.kind == "enter":
            if w.player:
                raise Invalid("Already playing")
            if not cmd.actor:
                raise Invalid("Name required")
            if cmd.actor not in w.people:
                place = w.places[-1]
                w.people[cmd.actor] = Mind(
                    age=24,
                    work="newcomer",
                    home=place,
                    place=place,
                    voice="",
                    history=cmd.text,
                    private="",
                    ties={},
                )
            a = w.people[cmd.actor]
            if not a.alive:
                raise Invalid("Cannot inhabit this resident")
            w.player = cmd.actor
            a.plan = ""
            self.emit(cmd.actor, "entry", "You take control.", [cmd.actor])
        else:
            self.play(cmd)
        w.check()

    def play(self, c: Command) -> None:
        w = self.w
        n = w.player
        if not n or not w.people[n].alive:
            raise Invalid("No active protagonist")
        a = w.people[n]
        if c.kind == "inquiry":
            self.emit(
                n,
                "observation",
                f"At {a.place}: {', '.join(self.present(n))}. Weather: {w.weather}.",
                [n],
            )
            return
        if a.busy > w.at or a.arrival:
            raise Invalid("Complete this activity first")
        if not c.text.strip():
            raise Invalid("Describe what happens")
        if c.kind == "direction":
            if not c.text or c.text in w.facts.values():
                raise Invalid("Direction needs a new event")
            self.emit(n, "direction", c.text, self.present(n))
            w.facts[str(w.serial)] = c.text
            return
        if c.kind == "say":
            if c.target not in self.present(n) or c.target == n:
                raise Invalid("No listener here")
            p = Proposal(intent="Speak", target=c.target, speech=c.text)
        else:
            p = propose(
                self.ask(
                    Task(
                        role="Interpreter",
                        actor=n,
                        view=perspective(w, n),
                        question="Express this attempt only. " + c.text,
                    )
                )
            )
            if p.give or p.share or p.fulfill or p.item or p.promise or p.bond or p.speech:
                raise Invalid("Voluntary commitments need explicit confirmation")
            p.intent = c.text[:500]
        self.resolve({n: p})
