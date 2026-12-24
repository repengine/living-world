"""Time, knowledge and background choices. Decisions share the same pre-application world."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from .campaign import Letter, Report, Turn, World, Wound
from .domain import DAY, Invalid
from .institutions import investments, monthly, policy, settle_estate
from .mechanics import draw
from .providers import Brain, Decision, Line
from .pursuits import DailyChoice, options, preference, pursue
from .society import family_event, remembrance


def here(w: World) -> list[str]:
    return [n for n, a in w.people.items() if a.alive and n != w.player and a.place == w.pc.place]


def observe(w: World) -> None:
    a = w.pc
    for name in here(w):
        other = w.people[name]
        if name not in a.known:
            a.known.append(name)
        if w.player not in other.known:
            other.known.append(w.player)
    if a.place not in a.visited:
        a.visited.append(a.place)


def actor_view(w: World, name: str) -> str:
    p = w.people[name]
    return json.dumps(
        {
            "name": name,
            "day": w.day,
            "place": p.place,
            "voice": p.voice,
            "occupation": p.occupation,
            "past": p.history,
            "aim": p.goal,
            "plan": p.plan,
            "beliefs": [r.model_dump() for r in p.beliefs[-6:]],
            "relationships": {
                n: {"feelings": t.feelings, "promises": t.promises[-3:], "memories": t.memories[-2:]}
                for n, t in p.ties.items()
                if t.memories or t.promises
            },
            "resources": p.coins,
        }
    )


def learn(w: World, name: str, text: str, source: str, reported: bool = False) -> None:
    p = w.people[name]
    if not any(r.claim == text and r.source == source for r in p.beliefs):
        p.beliefs.append(
            Report(claim=text, source=source, when=w.at, status="reported" if reported else "witnessed")
        )


def injure(w: World, t: Turn, cause: str, critical: bool = False, severe: bool = False) -> None:
    wound = Wound(
        cause=cause, severity="critical" if critical else "severe" if severe else "significant"
    )
    wound.due = w.at + w.rules.recovery_days[wound.severity] * DAY
    w.pc.wounds.append(wound)
    t.emit(
        w,
        "InjurySustained",
        cause
        + (
            ". Without immediate care you will die within a day."
            if critical
            else ". Seek treatment before the wound closes or it will leave a lasting impairment."
            if severe and w.rules.version == "3"
            else ". You will need time to heal."
        ),
    )


def death(w: World, t: Turn, name: str) -> None:
    p = w.people[name]
    p.alive = False
    family = [
        p.partner,
        *[n for n, k in p.kin.items() if k == "child"],
        *p.kin,
        *[n for n, a in w.people.items() if p.household and a.household == p.household],
    ]
    heir = next((n for n in family if n and w.people[n].alive), None)
    settle_estate(w, name, heir)
    if p.partner:
        w.people[p.partner].partner = ""
        p.partner = ""
    if heir:
        w.people[heir].coins += p.coins
        p.coins = 0
        for item in w.items.values():
            if item.owner == name:
                item.owner = heir
            if item.holder == name:
                item.holder = heir
    for g in w.groups.values():
        if g.leader == name:
            g.leader = heir or next((n for n, a in w.people.items() if a.alive), name)
    witnesses = [n for n, a in w.people.items() if a.place == p.place]
    for n in witnesses:
        learn(w, n, f"{name} died at {p.place}.", "witness")
    t.emit(
        w,
        "CharacterDied",
        "Your life ends here." if name == w.player else f"{name} dies.",
        name,
        witnesses,
    )


def decide(w: World, t: Turn, b: Brain) -> None:
    jobs: list[tuple[str, str, str, int]] = []
    plans: dict[str, dict[int, str]] = {}
    for n, a in w.people.items():
        if a.alive and a.age >= 16 and n != w.player and (a.principal or w.lived_days % 7 == 0):
            if w.rules.version == "3":
                plans[n] = options(w, n)
                default = preference(a, plans[n], draw(w, "background", 5) - 1)
            else:
                default = draw(w, "background", 4) - 1
            jobs.append(
                (
                    "Character",
                    n,
                    actor_view(w, n) if b.route("Character") != "local" else "",
                    default,
                )
            )
    for n, g in w.groups.items():
        if (g.funds and not g.finished) or (g.finished and w.lived_days % 7 == 0):
            jobs.append(
                (
                    "Faction",
                    n,
                    json.dumps(
                        {
                            "name": n,
                            "mandate": g.agenda,
                            "funds": g.funds,
                            "progress": g.progress,
                            "leader": g.leader,
                            "site": g.site,
                            "previous_decision": g.decision,
                            "supply": g.supply,
                            "morale": g.morale,
                            "market_stock": w.stock,
                            "latest_public_report": w.news[-1].claim,
                            "day": w.day,
                        }
                    ),
                    draw(w, "background", 4) - 1,
                )
            )

    def choose(job: tuple[str, str, str, int]) -> int:
        role, name, view, default = job
        if role == "Character" and name in plans:
            available = dict(plans[name])
            if 2 in available:
                available[2] = "visit " + available[2] + " at home"
            decision = b.ask(
                role,
                "Consider your personal aims, relationships and the reliability of each report. Choose one available number. "
                + json.dumps(available),
                view,
                DailyChoice(choice=default),
            )
            return decision.choice if decision.choice in plans[name] else default
        choices = (
            "0 work, 1 stay home, 2 visit a known person, 3 pass along a report to a colleague"
            if role == "Character"
            else "0 hold reserves, 1 buy one supply for two, 2 give one supply as rent relief, 3 offer one paid shift for five"
            if w.groups[name].finished
            else "0 wait, 1 or 2 invest one, 3 invest two"
        )
        return b.ask(role, "Choose from " + choices, view, Decision(choice=default)).choice

    if any(b.route(j[0]) != "local" for j in jobs):
        with ThreadPoolExecutor(4) as pool:
            votes = list(pool.map(choose, jobs))
    else:
        votes = [j[3] for j in jobs]
    origins = {n: a.place for n, a in w.people.items()}
    messages: list[tuple[str, str, str]] = []
    visits: list[tuple[str, str]] = []
    bids: dict[str, int] = {}
    policies: dict[str, int] = {}
    pursuing: list[str] = []
    for (role, n, _, _), vote in zip(jobs, votes, strict=True):
        if role == "Character":
            a = w.people[n]
            if vote == 4:
                assert a.pursuit
                a.place = a.pursuit.site
                pursuing.append(n)
                continue
            friends = [x for x in a.known if w.people[x].alive]
            friend = friends[w.day % len(friends)] if friends else n
            if vote == 2 and n in plans:
                friend = plans[n][2]
            a.plan = ("work", "rest", "visit", "talk")[vote]
            visit = w.people[friend].home if n in plans else origins[friend]
            a.place = [a.work, a.home, visit, a.work][vote]
            if vote == 0:
                a.coins += 1
                remembrance(w, t, n)
            if vote == 2 and friend not in (n, w.player):
                visits.append((n, friend))
            if vote == 3 and a.beliefs:
                report = a.beliefs[-1]
                if report.status == "reported":
                    messages.append((n, a.place, report.claim))
            t.emit(w, "Routine", f"{n} spends the day at {a.place}.", n, [])
        elif w.groups[n].finished:
            policies[n] = vote
        else:
            bids[n] = (0, 1, 1, 2)[vote]
    for actor in pursuing:
        pursue(w, t, actor)
    investments(w, t, bids)
    policy(w, t, policies)
    for visitor, host in visits:
        if w.people[visitor].place == w.people[host].place:
            w.people[visitor].tie(host).feelings["familiarity"] = "visited at home"
            w.people[host].tie(visitor).feelings["familiarity"] = "received a visit"
    for source, site, text in messages:
        for n, a in w.people.items():
            if a.place == site and a.alive and source != n:
                learn(w, n, text, source, True)


def morning(w: World, t: Turn, b: Brain) -> None:
    w.lived_days += 1
    if w.lived_days % w.year_days == 0:
        for n, a in w.people.items():
            if a.alive:
                a.age += 1
                if a.age >= 90 and n != w.player and draw(w, "background", 4) == 1:
                    death(w, t, n)
        t.emit(w, "Festival", f"Today the city celebrates {w.festival}.")
    monthly(w, t)
    decide(w, t, b)


def respond(w: World, letter: Letter, b: Brain) -> None:
    name = letter.recipient
    a = w.people[name]
    contact = a.tie(letter.sender)
    answer = b.ask(
        "Character",
        "Write a brief personal reply to this letter, in the recipient's own voice. Use only shared knowledge. Avoid new promises and avoid deciding what the correspondent does.",
        json.dumps(
            {
                "name": name,
                "voice": a.voice,
                "letter": letter.body,
                "correspondent": letter.sender,
                "shared_history": contact.memories[-2:],
            }
        ),
        Line(
            text=f"Your letter reached me at {a.place}. If you come by {a.work}, ask for me. — {name}"
        ),
    ).text
    contact.memories.append(f"Replied to {letter.sender} by letter. “{answer}”")
    w.letters.append(
        Letter(sender=name, recipient=letter.sender, body=answer, due=w.at + DAY, response=True)
    )


def advance(w: World, t: Turn, b: Brain, seconds: int, interrupt: bool = True) -> bool:
    if seconds < 0 or seconds > 3650 * DAY:
        raise Invalid("Choose an interval up to ten years.")
    end = w.at + seconds
    observe(w)
    while w.at < end:
        dawn = ((w.at - 8 * 3600) // DAY + 1) * DAY + 8 * 3600
        dusk = ((w.at - 19 * 3600) // DAY + 1) * DAY + 19 * 3600
        due = [m.due for m in w.letters if m.status == "in transit"]
        due.extend(x.due for x in w.pc.wounds if x.due is not None)
        due.extend(w.births.values())
        due.extend(w.pc.calendar.values())
        if w.pc.court_release is not None:
            due.append(w.pc.court_release)
        w.at = min(end, dawn, dusk, *due)
        for parent, due_at in list(w.births.items()):
            if due_at == w.at:
                family_event(w, t, parent)
        for injury in list(w.pc.wounds):
            if injury.due == w.at:
                if injury.severity == "critical":
                    injury.severity = "fatal"
                    injury.due = None
                    death(w, t, w.player)
                    return False
                if w.rules.version == "3" and injury.severity == "severe" and not injury.treated:
                    injury.severity = "permanent"
                    injury.due = None
                    t.emit(
                        w,
                        "LastingInjury",
                        f"{injury.cause} has healed stiffly. You can work again, but the injury still limits you.",
                    )
                    continue
                w.pc.wounds.remove(injury)
                t.emit(w, "Recovery", f"You have recovered from {injury.cause.lower()}.")
        stop = False
        if w.pc.court_release == w.at:
            w.pc.court_release = None
            w.pc.plan = ""
            t.emit(w, "Release", "Your court sentence ends. You are free to go.")
        for note, when in list(w.pc.calendar.items()):
            if when == w.at:
                del w.pc.calendar[note]
                t.emit(w, "Appointment", f"The time you set aside for {note} has come.")
                stop = True
        for letter in w.letters:
            if letter.status == "in transit" and letter.due == w.at:
                if not w.people[letter.recipient].alive:
                    letter.status = "intercepted"
                    continue
                letter.status = "delivered"
                learn(w, letter.recipient, letter.body, letter.sender, True)
                t.emit(
                    w,
                    "LetterDelivered",
                    f"A letter from {letter.sender} arrives. “{letter.body}”",
                    letter.sender,
                    [letter.recipient],
                )
                if letter.recipient == w.player:
                    stop = True
                elif not letter.response and w.people[letter.sender].alive:
                    respond(w, letter, b)
        if dawn == w.at:
            morning(w, t, b)
        if dusk == w.at:
            for n, a in w.people.items():
                if a.alive and n != w.player:
                    a.place = a.home
                    if a.plan == "personal project":
                        a.plan = "rest"
        # Meeting someone changes tomorrow's plans even in a single long skip.
        observe(w)
        if stop and interrupt:
            return False
    return True


def train(w: World, t: Turn, skill: str) -> None:
    a = w.pc
    level = a.skills.get(skill, 0)
    days = a.lessons.setdefault(skill, [])
    if w.day not in days:
        days.append(w.day)
    if (
        level < 4
        and len(days) >= w.rules.training_days[level]
        and (level < 2 or sum(s == skill for s in a.achievements) >= level - 1)
    ):
        a.skills[skill] = level + 1
        days.clear()
        t.emit(
            w,
            "CapabilityAdvanced",
            f"Your work in {skill} has earned you "
            + ["familiarity", "competence", "expertise", "mastery"][level]
            + ".",
        )


def apprentice(w: World, t: Turn, b: Brain, teacher: str) -> None:
    master = w.people[teacher]
    skill = master.occupation
    if w.pc.needs_rest or w.pc.coins < 2:
        raise Invalid("You need to be fit for work and have two currency units for a lesson.")
    if (
        master.age < 18
        or master.skills.get(skill, 0) <= w.pc.skills.get(skill, 0)
        or "resentment" in master.tie(w.player).feelings
    ):
        t.emit(w, "LessonDeclined", f"{teacher} declines to take you on.")
        return
    if not advance(w, t, b, 3 * 3600):
        return
    if teacher not in here(w):
        t.emit(
            w,
            "LessonInterrupted",
            f"{teacher} had to leave before the lesson was over. No fee changes hands.",
        )
        return
    w.pc.coins -= 2
    master.coins += 2
    note = f"Studied with {teacher} at {w.pc.place} on day {w.day}."
    w.pc.tie(teacher).memories.append(note)
    master.tie(w.player).memories.append(f"Taught {w.player} on day {w.day}.")
    if skill not in w.pc.skills:
        w.pc.milestones.append(f"Learned the trade of {skill} from {teacher}.")
    t.emit(
        w,
        "Lesson",
        f"You pay {teacher} two {w.currency} for three hours learning the trade of {skill}.",
    )
    train(w, t, skill)
