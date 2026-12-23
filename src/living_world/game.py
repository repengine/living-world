"""Apply one player's command to a working copy of the world."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from .campaign_clock import advance, apprentice, here, injure, learn, observe, train
from .domain import DAY, Command, Invalid, Letter, Record, Report, Turn, World
from .generation import expand
from .institutions import civic, complete_project, contract, credit, crime, mediate, trial, witness
from .mechanics import resolve
from .providers import Brain, Line
from .pursuits import visible_activity
from .society import bond, personal_project


class Intent(Record):
    verb: Literal[
        "go",
        "talk",
        "promise",
        "look",
        "work",
        "apprentice",
        "mediate",
        "loan",
        "repay",
        "contract",
        "train",
        "search",
        "wait",
        "help",
        "fight",
        "persuade",
        "buy",
        "give",
        "send",
        "treat",
        "power",
        "rent",
        "borrow",
        "explore",
        "arrange",
        "visit",
        "marry",
        "separate",
        "fulfill",
        "project",
        "intercept",
        "return",
        "attempt",
        "test",
        "petition",
        "join",
        "supply",
        "negotiate",
        "battle",
        "trial",
        "steal",
        "establish",
        "unknown",
    ]
    argument: str = ""
    target: str = ""


def exact(name: str, choices: list[str]) -> str:
    match = [s for s in choices if s.casefold() == name.strip().casefold()]
    if len(match) != 1:
        raise Invalid("That name isn't available here. Choose an exact name from your view.")
    return match[0]


def duration(text: str) -> int:
    match = re.fullmatch(r"(\d{1,4})\s*(minutes?|hours?|days?|weeks?|months?|years?)", text.lower())
    if not match or not int(match[1]):
        raise Invalid("Give a duration such as 2 hours or 3 days.")
    result = (
        int(match[1])
        * {
            "minute": 60,
            "hour": 3600,
            "day": DAY,
            "week": DAY * 7,
            "month": DAY * 30,
            "year": DAY * 365,
        }[match[2].rstrip("s")]
    )
    if result > 3650 * DAY:
        raise Invalid("Advance at most ten years at a time.")
    return result


def parse(w: World, c: Command, b: Brain) -> Intent:
    text = c.text.strip()
    if not text:
        raise Invalid("Choose an action first.")
    if c.mode == "Dialogue":
        return Intent(verb="talk", argument=text, target=c.target)
    if c.mode == "Time":
        return Intent(verb="wait", argument=text.removeprefix("wait "))
    if c.mode == "Inquiry":
        return Intent(verb="look", argument=text)
    head, _, arg = text.partition(" ")
    verb = {
        "travel": "go",
        "say": "talk",
        "ask": "talk",
        "inspect": "look",
        "study": "train",
        "practice": "train",
        "rest": "wait",
        "duel": "fight",
        "investigate": "search",
        "heal": "treat",
        "use": "power",
    }.get(head.lower(), head.lower())
    if verb == "go":
        arg = arg.removeprefix("to ")
    if verb in Intent.model_json_schema()["properties"]["verb"]["enum"]:
        return Intent.model_validate(dict(verb=verb, argument=arg, target=c.target))
    interpreted = b.ask(
        "Interpreter",
        "Translate only the player's declared intent. Give exact known names. Wait expects e.g. 3 hours. Use attempt for unusual actions with their original wording, unknown if ambiguous. Do not trigger lethal confirmation.",
        json.dumps(
            {
                "request": text,
                "here": here(w),
                "target": c.target,
                "exits": list(w.places[w.pc.place].routes),
            }
        ),
        Intent(verb="unknown"),
    )

    if interpreted.argument.strip().lower() == "lethal confirmed":
        raise Invalid("Explicit lethal confirmation required.")
    return interpreted


class Approach(Record):
    kind: Literal["routine", "risky", "blocked"]
    skill: str
    difficulty: Literal["easy", "trained", "hard"]
    situation: Literal["favourable", "ordinary", "difficult"]
    explanation: str


def endeavor(w: World, t: Turn, b: Brain, arg: str) -> None:
    packet = json.dumps(
        {
            "attempt": arg,
            "culture": w.culture.model_dump(),
            "place": w.places[w.pc.place].detail,
            "here": here(w),
            "skills": list(w.pc.skills),
            "wounds": [x.severity for x in w.pc.wounds],
        }
    )
    role = "Adjudicator" if b.route("Adjudicator") != "local" else "Interpreter"
    # Local free text cannot confer a change of ownership, knowledge or location.
    routine = re.match(
        r"^(read|rest|listen|watch|sketch|sing|whistle|sit|hum|stretch|write)\b", arg, re.I
    )
    hazard = re.search(
        r"\b(broken|unstable|dangerous|slippery|burning|crumbling|flooded|storm|deadline|race)\b",
        arg,
        re.I,
    )
    if b.route(role) == "local" and not (routine or hazard):
        raise Invalid(
            "Describe the danger or use a specific action. An Interpreter can handle other wording."
        )
    plan = b.ask(
        role,
        "Classify feasibility of this personal attempt. Use risky only for uncertain and consequential actions. Routine activities need no roll. Block changes to custody, other actors, hidden information, location or history. Use an existing skill. Explain only observable conditions, never outcomes.",
        packet,
        Approach(
            kind="risky" if hazard else "routine",
            skill=w.craft,
            difficulty="trained",
            situation="ordinary",
            explanation="A delay here could cost you two hours.",
        ),
    )
    if plan.kind == "blocked":
        t.emit(w, "Obstacle", plan.explanation)
        return
    if plan.kind == "routine":
        t.emit(w, "Activity", f"You make time for the activity you chose. {arg}")
        advance(w, t, b, 600)
        return
    skill = exact(plan.skill, list(w.pc.skills))
    cost = -1 if w.pc.wounds else 0
    check = resolve(
        w,
        skill,
        {"easy": 0, "trained": 1, "hard": 2}[plan.difficulty],
        (
            "You achieve your aim.",
            "You manage it, but lose two hours.",
            "The attempt fails and the opportunity passes.",
        ),
        {"favourable": 1, "ordinary": 0, "difficult": -1}[plan.situation] + cost,
    )
    t.emit(w, "Attempt", f"{arg} — {plan.explanation} {check.delta}", check=check)
    advance(w, t, b, 7200 if check.result == "cost" else 600)


def converse(w: World, t: Turn, b: Brain, i: Intent) -> None:
    name = exact(i.target, here(w))
    a = w.people[name]
    words = i.argument
    if not words:
        raise Invalid("What would you like to say?")
    promise = i.verb == "promise" or bool(re.search(r"\bi promise\b", words, re.I))
    theirs = a.tie(w.player)
    mine = w.pc.tie(name)
    subject = words.casefold()
    answer = ""
    testimony = False
    if re.search(
        r"\b(news|heard|fleet|tender|register|ledger|evidence|ships?|pilots?|rumou?rs?)\b", subject
    ):
        if name == w.mystery.witness and w.has_evidence():
            if w.rules.version == "3":
                testimony = True
            else:
                learn(w, w.player, w.mystery.truth, name, True)
            answer = w.mystery.truth
        else:
            report = w.news[-1].claim if "news" in subject or w.inquiry else w.mystery.rumour
            answer = f"All I’ve heard is this. {report}"
    if "how have you" in subject or "how are you" in subject:
        answer = a.milestones[-1] if a.milestones else f"Keeping busy at {a.work}."
        if a.pursuit and a.pursuit.efforts == 4:
            answer = a.pursuit.recollection
        elif a.pursuit and a.pursuit.efforts:
            answer = f"I’ve been spending my free hours at {a.pursuit.site}. I’m working on something of my own."
    if w.dispute and re.search(r"\b(repairs?|inspection|maintenance|compressor)\b", subject):
        group = w.groups[w.dispute.sponsor]
        answer = group.project if group.finished else w.dispute.notice
    if "heard about me" in subject and a.reputation.get(w.player):
        answer = a.reputation[w.player][-1]
    if re.search(r"\b(work|job|trade)\b", subject):
        answer = f"I work at {a.work}. You can always try a shift there."
    if promise:
        answer = "I’ll hold you to that."
        for tie in (theirs, mine):
            tie.promises.append(words)
        theirs.feelings["trust"] = "tentative"
        mine.feelings["obligation"] = "a promise given"
        t.emit(w, "PromiseMade", words, audience=[name])
    elif "remember" in subject and theirs.promises:
        answer = f"You promised me this. “{theirs.promises[-1]}”"
    elif "thank" in subject:
        theirs.feelings["affection"] = "warmed by your kindness"
        answer = "You’re welcome."
    elif not answer and re.match(r"^(hello|hi|good morning|good evening)\b", subject):
        if theirs.promises:
            answer = f"Still good for that promise? You said, “{theirs.promises[-1]}”"
        else:
            answer = "Good to see you again." if theirs.memories else f"Hello. I’m {name}."
    fallback = answer or ("I couldn’t tell you." if "?" in words else "Go on. I’m listening.")
    # Ask only for delivery of authorized content, never private knowledge.
    reply = b.ask(
        "Character",
        "Give only this resident's spoken words, without attribution or enclosing quotes. Respond to the specific question first. Preserve any supplied reply's meaning. If information is missing, admit uncertainty. Use only this conversation, public context and supplied facts. Never repeat an introduction or imply new actions, agreements or disclosures.",
        json.dumps(
            {
                "speaker": name,
                "voice": a.voice,
                "trade": a.occupation,
                "meeting_place": a.place,
                "public_context": w.premise,
                "line": words,
                "reply": answer,
                "prior": theirs.memories[-2:],
            }
        ),
        Line(text=fallback),
    ).text
    if testimony and answer == w.mystery.truth:
        # The witness's exact words must reach the player for a petition to rely on them.
        if answer not in reply:
            reply = answer
        if not w.has_testimony():
            w.pc.beliefs.append(Report(claim=answer, source=name, when=w.at, status="established"))
    exchange = f"“{words}”\n\n{name} answers, “{reply}”"
    for tie in (mine, theirs):
        tie.memories.append(exchange)
        tie.feelings["familiarity"] = "spoken together"
    t.emit(w, "ConversationOccurred", exchange, name, [name, w.player])
    advance(w, t, b, 60)


def challenge(w: World, t: Turn, b: Brain, i: Intent) -> None:
    combat = i.verb == "fight"
    target = exact(i.target or i.argument, here(w))
    danger = i.argument.lower().startswith("lethal")
    if danger and i.argument.lower() != "lethal confirmed":
        raise Invalid("Death is possible. Use fight lethal confirmed only if you accept that risk.")
    if combat and w.pc.needs_rest:
        raise Invalid("You need care before another fight.")
    skill = "Fighting" if combat else "Persuasion"
    other = w.people[target]
    stakes = (
        (
            f"{target} yields the ground. You break away safely.",
            f"You get clear of {target}, but take a deep cut.",
            f"{target} brings you down. You are badly hurt.",
        )
        if combat
        else (
            f"{target} agrees to put in a good word for you.",
            f"{target} agrees, but expects a favour.",
            f"{target} refuses and questions your motives.",
        )
    )
    framing = b.ask(
        "Adjudicator",
        "Describe the objective narrowly in one clause. No outcome, numbers or decision.",
        json.dumps({"attempt": i.argument, "skill": skill, "other": target}),
        Line(text=f"Facing {target}"),
    )
    check = resolve(w, skill, other.skills.get(skill, 1), stakes, -1 if w.pc.wounds else 0)
    t.emit(w, "Confrontation", framing.text + ". " + check.delta, check=check)
    if check.result == "success":
        w.pc.achievements.append(skill)
    if combat:
        witness(w, t, w.player, f"{w.player} fought {target} at {w.pc.place}.")
        other.tie(w.player).feelings.update(resentment="fought in public", fear="witnessed violence")
    if combat and check.result != "success":
        injure(
            w,
            t,
            "A cut across your side",
            danger and check.result == "setback",
            check.result == "setback",
        )
    if not combat:
        if w.pc.plan == "captive" and check.result == "success":
            w.pc.plan = ""
            w.pc.court_release = None
        if check.result == "cost":
            w.pc.tie(target).feelings["obligation"] = "owes a favour"
        other.tie(w.player).feelings["trust"] = (
            "wary" if check.result == "setback" else "willing to help"
        )
    other.tie(w.player).memories.append(check.delta)
    advance(w, t, b, 600)


class Direction(Record):
    destination: str = ""
    injured: bool = False
    protected: bool = False
    captured: bool = False
    defeated: bool = False
    washed_ashore: bool = False
    scene: str = ""


def direct(w: World, t: Turn, b: Brain, c: Command) -> None:
    text = c.text.strip()
    if not text or re.search(
        r"\b(always|yesterday|never happened|retcon|undo|resurrect|actually was|was really)\b",
        text,
        re.I,
    ):
        raise Invalid("Revisit the earlier event on a branch to change history.")
    routes = list(w.places[w.pc.place].routes)
    choices = [s for s in routes if s.lower() in text.lower()]
    if len(choices) > 1:
        raise Invalid("Choose one destination for this scene.")
    shores = [s for s in routes if w.places[s].shore]
    if re.search(
        r"\b(?:not|never|without|avoid(?:ed)?|no|isn.t|wasn.t|don.t|didn.t)\b|\bun(?:hurt|injured|wounded|safe)\b",
        text,
        re.I,
    ):
        raise Invalid(
            "State the new outcome affirmatively. No injury or change of custody has been applied."
        )
    local = Direction(
        destination=choices[0] if len(choices) == 1 else "",
        injured=bool(re.search(r"\b(?:wounds?|wounded|injured|injur(?:y|ies))\b", text, re.I)),
        protected=bool(re.search(r"\b(?:escapes?|escaped|safe|safety)\b", text, re.I)),
        captured=bool(re.search(r"\b(?:captured|prisoner)\b", text, re.I)),
        defeated=bool(
            re.search(r"\b(lose|lost) (a |the |my )?(duel|fight|battle)\b|\bdefeated\b", text, re.I)
        ),
        washed_ashore=bool(re.search(r"\bashore\b", text, re.I)),
        scene=text,
    )
    d = b.ask(
        "Interpreter",
        "Translate an explicit new scene into supported events only. Destination must be an exact adjacent site. Leave scene empty for contradictory history or unknown consequences.",
        json.dumps({"scene": text, "exits": routes, "shores": shores}),
        local,
    )
    if d.washed_ashore:
        if not d.destination and shores:
            # The current carries you to the nearest accessible landing by default.
            d.destination = min(shores, key=w.places[w.pc.place].routes.__getitem__)
        if d.destination not in shores:
            raise Invalid("Choose a reachable stretch of shore.")
    if d.protected and d.captured:
        raise Invalid("Choose whether the scene ends in escape or captivity.")
    if not d.scene or not (d.destination or d.injured or d.protected or d.captured or d.defeated):
        raise Invalid(
            "Direction supports movement to an exit, defeat, escape, injury or capture. Describe the new outcome."
        )
    if d.destination:
        d.destination = exact(d.destination, routes)
        if w.places[d.destination].restricted or (
            w.pc.plan == "captive" and not (d.protected or d.captured)
        ):
            raise Invalid("Establish how you get free before moving.")
    opponent = exact(c.target, here(w)) if c.target and d.defeated else ""
    t.emit(w, "Authored", "You direct the next scene.")
    if not advance(w, t, b, w.places[w.pc.place].routes.get(d.destination, 10) * 60):
        return
    if d.defeated:
        loss = f"{opponent} defeats you." if opponent else "You lose the fight."
        if opponent:
            w.people[opponent].tie(w.player).memories.append(f"Defeated {w.player}.")
            w.pc.tie(opponent).memories.append(loss)
        t.emit(w, "Defeat", loss)
    if d.injured:
        injure(w, t, "A wound from the encounter")
    if d.protected:
        w.pc.plan = ""
        w.pc.court_release = None
        t.emit(w, "Escape", "You reach safety.")
    if d.captured:
        w.pc.court_release = None
        w.pc.plan = "captive"
        t.emit(w, "Captivity", "You wake under guard. Your hands are bound.")
    if d.destination:
        if d.washed_ashore:
            t.emit(w, "Landfall", f"The current washes you ashore at {d.destination}.")
        arrive(w, t, d.destination)


def arrive(w: World, t: Turn, site: str) -> None:
    w.pc.place = site
    observe(w)
    t.emit(
        w,
        "CharacterTravelled",
        f"You reach {site}. {w.places[site].detail} {visible_activity(w)}".strip(),
    )


def action(w: World, t: Turn, b: Brain, i: Intent) -> None:
    a = w.pc
    verb, arg = i.verb, i.argument.strip()
    site = w.places[a.place]
    if a.plan == "captive" and verb not in (
        "talk",
        "promise",
        "look",
        "wait",
        "treat",
        "trial",
        "persuade",
        "attempt",
    ):
        raise Invalid("Your movements are restricted.")
    if verb == "apprentice":
        apprentice(w, t, b, exact(i.target or arg, here(w)))
    elif verb == "mediate":
        if not w.dispute or not w.can_mediate():
            raise Invalid(
                "Bring a firsthand inspection to the disputed workplace while the issue is open."
            )
        if advance(w, t, b, 8 * 3600):
            if w.groups[w.dispute.sponsor].finished:
                t.emit(w, "Hearing", "The work finishes during the hearing. The dispute is closed.")
            else:
                mediate(w, t)
    elif verb in ("loan", "repay"):
        credit(w, t, exact(i.target, here(w)), arg, verb == "repay")
    elif verb in ("petition", "join", "supply", "negotiate", "battle"):
        civic(w, t, verb, exact(arg, list(w.groups)))
        advance(w, t, b, 3600)
    elif verb == "trial":
        trial(w, t)
        advance(w, t, b, 3600)
    elif verb == "steal":
        victim = exact(i.target, here(w))
        crime(w, t, victim, exact(arg, [n for n, x in w.items.items() if x.holder == victim]))
        advance(w, t, b, 120)
    elif verb == "establish":
        if not arg or a.business or a.coins < 10:
            raise Invalid("Starting one named business costs ten currency units.")
        a.coins -= 10
        a.business = arg
        t.emit(w, "Enterprise", f"You open {arg} at {a.place}.")
    elif verb == "arrange":
        when, _, note = arg.partition(" for ")
        if not note or note in a.calendar:
            raise Invalid("Use arrange 3 days for supper with a unique label.")
        a.calendar[note] = w.at + duration(when)
        t.emit(w, "AppointmentMade", f"You reserve time for {note} in {when}.")
    elif verb in ("visit", "marry", "separate"):
        person = exact(i.target or arg, here(w))
        bond(w, t, b, person, verb)
        advance(w, t, b, 3600)
    elif verb == "fulfill":
        person = exact(i.target, here(w))
        tie = a.tie(person)
        if not tie.promises:
            raise Invalid("You have no outstanding promise here.")
        word = tie.promises.pop(0)
        other = w.people[person].tie(w.player)
        other.promises.remove(word)
        other.feelings["trust"] = "kept a promise"
        tie.feelings["obligation"] = "honoured"
        other.memories.append("Kept word: " + word)
        t.emit(w, "PromiseKept", f"You honour your promise to {person}. “{word}”")
    elif verb == "project":
        if not arg or len(arg) > 100:
            raise Invalid("Give the project a short name.")
        if a.projects.get(arg) == 3:
            raise Invalid("That project is already complete.")
        end = w.at + 14400
        advance(w, t, b, 14400)
        if w.at == end and a.alive:
            personal_project(w, t, arg)
    elif verb == "return":
        item = w.items[
            exact(arg, [n for n, x in w.items.items() if x.holder == w.player and x.owner in here(w)])
        ]
        item.holder = item.owner
        t.emit(w, "PropertyReturned", f"You return the {arg} to {item.owner}.")
    elif verb == "intercept":
        letter = next(
            (
                m
                for m in w.letters
                if m.sender == w.player and m.status == "in transit" and m.recipient == i.target
            ),
            None,
        )
        if not letter:
            raise Invalid("No outgoing letter to recall.")
        letter.status = "intercepted"
        t.emit(w, "LetterIntercepted", "You recall the courier before delivery.")
    elif verb in ("attempt", "test"):
        if not arg:
            raise Invalid("Name an objective first.")
        ability = a.skills.get(arg)
        if verb == "test" and ability is None:
            raise Invalid("Choose an established capability.")
        if verb == "test":
            outcome = resolve(
                w,
                arg,
                2,
                (
                    f"Your {arg} demonstration wins recognition.",
                    "You finish, at the expense of a day's work.",
                    "The demonstration falls short. More practice is needed.",
                ),
            )
            t.emit(w, "Demonstration", outcome.delta, check=outcome)
            if outcome.result == "success":
                a.achievements.append(arg)
            advance(w, t, b, DAY if outcome.result == "cost" else 3600)
        else:
            endeavor(w, t, b, arg)
    elif verb == "look":
        text = (site.detail + " " + visible_activity(w)).strip()
        if arg in w.items and w.items[arg].holder == w.player:
            text = w.items[arg].detail
        t.emit(w, "Observation", text)
    elif verb == "go":
        dest = exact(arg, list(site.routes))
        if a.plan == "captive" or w.places[dest].restricted:
            raise Invalid("The way is guarded.")
        if advance(w, t, b, site.routes[dest] * 60):
            arrive(w, t, dest)
    elif verb == "explore":
        expand(w, b, arg)
        t.emit(w, "RouteFound", f"You find the path to {arg}.")
    elif verb in ("talk", "promise"):
        converse(w, t, b, i)
    elif verb in ("fight", "persuade"):
        challenge(w, t, b, i)
    elif verb == "wait":
        if advance(w, t, b, duration(arg)):
            elapsed = f"You spend {arg} at {a.place}."
            t.emit(w, "TimePassed", elapsed if w.narration_version >= 4 else f"{elapsed} {site.detail}")
    elif verb in ("work", "train", "contract"):
        employer = exact(arg, list(w.groups)) if verb == "contract" else ""
        skill = exact(
            w.craft if employer else arg or w.craft,
            list(dict.fromkeys([*a.skills, w.craft, "Fighting", "Persuasion", w.power])),
        )
        if a.needs_rest:
            raise Invalid("You need treatment and rest.")
        if employer:
            g = w.groups[employer]
            if g.site != a.place or not g.hiring(w.at):
                raise Invalid("Choose an open shift here with eight hours remaining.")
        if not advance(w, t, b, 8 * 3600):
            return
        if employer:
            contract(w, t, employer)
        elif verb == "work":
            a.coins += w.prices["shift"]
            t.emit(
                w,
                "WagesEarned",
                f"You finish a shift at {a.place} and earn {w.prices['shift']} {w.currency}.",
            )
        else:
            t.emit(w, "Training", f"You spend the day practising {skill}.")
        train(w, t, skill)
    elif verb == "help":
        group = exact(arg, list(w.groups))
        g = w.groups[group]
        if g.finished:
            raise Invalid("That project is complete.")
        end = w.at + 7200
        advance(w, t, b, 7200)
        if w.at == end and a.alive:
            if g.finished:
                t.emit(w, "WorkEnded", f"The {group} project finishes while you are there. {g.project}")
            else:
                g.progress = min(10, g.progress + 2)
                t.emit(w, "Contribution", f"You spend two hours helping {group} with its work.")
                if g.progress == 10:
                    complete_project(w, t, group)
    elif verb == "search":
        if not advance(w, t, b, 1800):
            return
        text = f"You search {a.place}. Nothing here connects the public account to a particular person."
        if a.place == w.mystery.site:
            learn(w, w.player, w.mystery.clue, a.place)
            text = w.mystery.clue + f" The margin bears a name, {w.mystery.witness}."
            if w.mystery.witness not in a.known:
                a.known.append(w.mystery.witness)
        t.emit(w, "EvidenceExamined", text)
    elif verb == "power":
        if w.culture.requires_shore and not site.shore:
            raise Invalid("This ability requires a shoreline.")
        if a.coins < 1:
            raise Invalid("You lack the necessary supplies.")
        a.coins -= 1
        t.emit(w, "PowerUsed", w.effect)
        if w.dispute:
            sponsor = w.groups[w.dispute.sponsor]
            if sponsor.site == a.place and not sponsor.finished:
                learn(w, w.player, w.dispute.finding, a.place)
                t.emit(w, "Inspection", w.dispute.finding)
        advance(w, t, b, 300)
    elif verb == "treat":
        if not a.wounds or a.coins < 2:
            raise Invalid("Treatment needs an injury and two currency units.")
        x = min(
            (y for y in a.wounds if not y.treated and y.due is not None),
            key=lambda y: y.due or 0,
            default=None,
        )
        if not x:
            raise Invalid("Rest until you recover.")
        x.treated = True
        if x.severity == "critical":
            x.severity = "severe"
        x.due = w.at + max(DAY, w.rules.recovery_days[x.severity] * DAY // 2)
        a.coins -= 2
        t.emit(w, "Treatment", "The wound is cleaned and bound. Now you need rest.")
        advance(w, t, b, 3600)
    elif verb == "send":
        name = exact(i.target, a.known)
        if not arg or not w.people[name].alive:
            raise Invalid("Choose a living correspondent and a message.")
        w.letters.append(Letter(sender=w.player, recipient=name, body=arg, due=w.at + DAY))
        t.emit(w, "LetterSent", f"A courier takes your sealed letter to {name}.")
    elif verb == "rent":
        if a.coins < w.prices["rent"]:
            raise Invalid("Insufficient funds for a room.")
        a.coins -= w.prices["rent"]
        a.home = a.place
        t.emit(w, "Residence", f"You rent a room at {a.home}.")
    elif verb in ("buy", "give", "borrow"):
        name = exact(i.target, here(w))
        holder = w.player if verb == "give" else name
        thing = exact(arg, [n for n, x in w.items.items() if x.holder == holder and x.owner == holder])
        item = w.items[thing]
        if verb == "buy":
            if a.coins < item.price:
                raise Invalid("Insufficient funds.")
            a.coins -= item.price
            w.people[name].coins += item.price
        item.holder = name if verb == "give" else w.player
        if verb != "borrow":
            item.owner = item.holder
        w.people[name].tie(w.player).memories.append(f"{thing} changed hands.")
        t.emit(w, "PropertyTransferred", f"{item.holder} takes the {thing}.")
    else:
        raise Invalid(
            "Try look, go, talk, promise, work, train, wait, search, help, fight, persuade, send, give, buy, borrow, rent, power, treat or explore. Select an Interpreter for free-form actions."
        )


def play(w: World, c: Command, b: Brain) -> Turn:
    t = Turn()
    if w.ended:
        raise Invalid("This timeline has ended.")
    if c.models is not None:
        w.models = c.models
        t.emit(w, "Configuration", "Your model choices are saved.")
        return t
    if not w.pc.alive:
        if c.text == "end":
            w.ended = True
            t.emit(w, "Ending", f"The story of {w.player} ends here.")
        elif c.text == "succeed":
            w.player = exact(c.target, [n for n in w.pc.known if w.people[n].alive])
            observe(w)
            t.emit(w, "Succession", f"You continue as {w.player} at {w.pc.place}.")
        else:
            raise Invalid("Conclude, choose a successor or return to an earlier checkpoint.")
    elif c.mode == "Direction":
        direct(w, t, b, c)
    else:
        action(w, t, b, parse(w, c, b))
    return t


class Assessment(Record):
    faithful: bool
    issue: str = ""


def observations(w: World, t: Turn) -> str:
    lines = []
    for event in t.visible(w):
        days = w.day - (event.at // DAY + 1)
        if not days or w.rules.version == "1":
            lines.append(event.text)
            continue
        when = "Yesterday" if days == 1 else f"{days} days ago"
        text = event.text
        if event.kind == "Festival":
            text = f"The community celebrated {w.festival}."
        lines.append(f"{when} · {text}")
    return "\n\n".join(lines)


def anchored_scene(w: World, t: Turn) -> bool:
    # Material consequences and verbatim correspondence must survive literary compression.
    return w.narration_version >= 2 and any(
        e.check
        or (w.narration_version >= 4 and e.kind in {"TimePassed", "ProjectWork"})
        or (
            w.narration_version >= 3
            and e.kind
            in {
                "WagesEarned",
                "SharedMeal",
                "Enterprise",
                "AppointmentMade",
                "Birth",
                "RouteFound",
            }
        )
        or e.kind
        in {
            "LetterSent",
            "Settlement",
            "LetterDelivered",
            "LetterIntercepted",
            "CharacterDied",
            "InjurySustained",
            "Authored",
            "LastingInjury",
            "Treatment",
            "Hearing",
            "Petition",
            "Recovery",
            "LoanMade",
            "LoanRepaid",
            "LoanDeclined",
            "EvidenceExamined",
            "Succession",
            "Ending",
            "PropertyTransferred",
            "PropertyReturned",
            "Captivity",
            "Lesson",
            "PromiseKept",
            "LessonDeclined",
            "Appointment",
            "LessonInterrupted",
            "PowerUsed",
            "Membership",
            "Contribution",
            "Supply",
            "Contract",
            "CapabilityAdvanced",
            "ProjectCompleted",
            "Business",
            "Residence",
            "Marriage",
            "Separation",
            "Proposal",
        }
        for e in t.visible(w)
    )


def valid_detail(w: World, text: str) -> bool:
    if w.narration_version >= 4:
        words = set(re.findall(r"\b\w{4,}\b", text.casefold()))
        for prior in w.pc.recent_details:
            shared = words.intersection(re.findall(r"\b\w{4,}\b", prior.casefold()))
            if len(shared) >= 3 or prior.casefold() == text.casefold():
                return False
    if w.narration_version >= 3 and (
        w.currency.casefold() in text.casefold()
        or re.search(
            r"\d|\b(pay|wages?|salary|earned|money|spend|paid|her|his|their|asks?|says?|answers?|replies|promises?)\b",
            text,
            re.I,
        )
    ):
        return False
    if len(text) > 320 or re.search(
        r'[“”"]|\b(you|your|he|she|they|letter|letters|courier|envelope|message|note|seal|ink|delivery|delivered|recipient|coins?|blood|wounds?|death|dead|dies|today|tomorrow)\b',
        text,
        re.I,
    ):
        return False
    return not any(re.search(r"\b" + re.escape(n) + r"\b", text, re.I) for n in w.people)


def emphasis(w: World, evidence: str) -> str:
    # Stable on retry. Vary the writing prompt without advancing a gameplay stream.
    options = (
        "Pick out the texture of a material used here.",
        "Notice an irregular sound and where it comes from.",
        "Find a small trace of ordinary work.",
        "Notice what moves against something still.",
        "Use the local temperature and one concrete object.",
        "Bring a distant noise close for an instant.",
        "Find a smell particular to this place.",
        "Follow the edge of a familiar object.",
        "Notice the pressure or weight of something.",
        "Notice a small imperfection, with no explanation.",
    )
    key = f"{w.pc.place}\n{w.at}\n{evidence}".encode()
    return options[hashlib.sha256(key).digest()[0] % len(options)]


def present(w: World, t: Turn, b: Brain, pace: str) -> None:
    evidence = observations(w, t)
    kinds = {e.kind for e in t.visible(w)}
    dialogue = "ConversationOccurred" in kinds
    contextual = w.narration_version < 3 or dialogue
    describe = w.narration_version < 3 or "Arrival" in kinds
    frame = json.dumps(
        {
            "pace": pace,
            "culture": w.culture.model_dump(),
            "background": w.pc.occupation,
            "context_only_do_not_reenact": w.pc.experiences if contextual else [],
            "time": f"Day {w.day}, {w.at % DAY // 3600:02d}:{w.at % 3600 // 60:02d}",
            "exits": list(w.places[w.pc.place].routes),
            "cast": [
                {
                    "name": n,
                    "appearance": w.people[n].appearance if describe else "",
                    "trade": w.people[n].occupation,
                }
                for n in here(w)
            ],
            "wounds": [x.severity for x in w.pc.wounds],
            "contacts": {
                n: w.pc.ties[n].memories[-2:] for n in here(w) if contextual and n in w.pc.ties
            },
            "place": w.pc.place,
            "scene": w.places[w.pc.place].detail,
            "visible": evidence,
            "mechanics": [e.check.summary() for e in t.visible(w) if e.check],
            "present": here(w),
        }
    )
    hint = b.ask(
        "Director",
        "Suggest a single literary emphasis from visible detail. You cannot plan actions for anyone. Keep all suggestions private. Preserve quiet and the selected pace.",
        frame,
        Line(text="Respect the moment."),
    )
    task = (
        "You narrate a lived experience in second-person present tense. Write the visible events of this turn only. Keep quoted words exact. "
        "Prior history establishes context. Do not replay it. Ground a developed scene in spatial relationships, sensory impressions, movement and one telling detail about someone present. "
        "For conversation start with the response, omit the player's own line and use at most one fresh physical detail. Do not repeat the scene setting. A passing month can move in a few strokes. Use natural sentences and vary rhythm. No new decisions, revelations, outcomes, statistics, thoughts assigned to the player or instructions to the reader. "
        "Set the scene generously on arrival. The last sentence can simply be an image."
    )
    if w.rules.version != "1":
        task += " Preserve relative dates. Past milestones happened earlier in the interval. Only the final scene is happening now. Do not invent new story information or speak for an absent person."
        task += {
            "Moment": " Stay with one physical moment. Use at most three sentences.",
            "Conversation": " Prioritize exact speech and omit any recap. Use at most one sentence of description.",
            "Scene": " Write a concise scene, at most two paragraphs unless events require more.",
            "Routine": " Compress ordinary labour and repeated work. Prefer one sentence for a quiet shift.",
            "Until needed": " Summarize the interval in order and stop at the first event requiring a decision.",
        }[pace]
    anchored = anchored_scene(w, t)
    if anchored:
        task = "The engine prints the visible event verbatim. Write only one fresh, short sensory detail of the physical setting, suitable immediately before the event. Describe light, sound, air or surfaces. No characters, actions, conclusions, injuries, messages, dialogue, numbers or second person. Never repeat the event."
    if w.narration_version >= 3:
        if anchored:
            task += (
                " Use a precise verb. Avoid stock atmospheric descriptions, light, glow, thin, pale, soft and faint. "
                + emphasis(w, evidence)
            )
        elif not dialogue and "Arrival" not in kinds:
            task += (
                " No speech, remembered exchanges or invented social actions. Skip the roll call and exact clock time. Preserve the activity and elapsed duration. "
                + emphasis(w, evidence)
            )
        elif dialogue:
            task += " Quote only the current answer. Never repeat earlier speech."
    packet = frame + "\nLiterary emphasis: " + hint.text
    if anchored and w.narration_version >= 4:
        task += " Use present tense. The reader just saw the images listed at the end of the prompt. Find a different subject, material and verb. If it would repeat, return the visible text unchanged."
        packet += "\nRecently used images to avoid: " + json.dumps(w.pc.recent_details)
    t.line = evidence
    for _ in range(2):
        if len(evidence) > 8000:
            break  # Keep all observable events when they exceed the prose response limit.
        line = b.ask("Narrator", task, packet, Line(text=evidence))
        proposed = line.text
        if anchored:
            proposed = (
                line.text + "\n\n" + evidence
                if line.text != evidence and valid_detail(w, line.text)
                else evidence
            )
        elif w.narration_version >= 2:
            for event in t.visible(w):
                if event.kind == "ConversationOccurred":
                    # The Character's approved speech cannot be replaced by a narrator.
                    spoken = event.text.rsplit(" answers, “", 1)[-1].removesuffix("”")
                    if spoken not in proposed:
                        proposed = evidence
                    elif w.narration_version >= 3 and re.search(
                        r'[“”"].+?[“”"]',
                        proposed.replace(spoken, "").replace("“”", "").replace('""', ""),
                    ):
                        proposed = evidence
            if (
                w.narration_version >= 3
                and not dialogue
                and "Arrival" not in kinds
                and re.search(
                    r'[“”"]|\b(answers?|replies|says?|asks?|tells? you|told you|words? (?:return|echo))\b',
                    proposed,
                    re.I,
                )
            ):
                proposed = evidence
        if (
            w.narration_version >= 4
            and proposed != evidence
            and re.search(
                r"°[CF]\b|\b(?:temperature|weather|data|information) (?:is |was )?(?:unavailable|unknown|not (?:given|provided|specified))\b|\bas an ai\b",
                proposed,
                re.I,
            )
        ):
            proposed = evidence
        if (
            w.narration_version >= 2
            and w.mystery.truth.casefold() in proposed.casefold()
            and w.mystery.truth.casefold() not in evidence.casefold()
            and not w.inquiry
        ):
            proposed = evidence
        review = b.ask(
            "Critic",
            "Assess fidelity to visible events and player agency. Allow sensory elaboration, compression, wording and natural perspective. Fail only for an actual contradiction, disclosure, invented consequential act, loss of required outcome or unchosen player decision. Give one specific correction on failure.",
            frame + "\nDraft: " + proposed,
            Assessment(faithful=True),
        )
        if (
            w.rules.version != "1"
            and any(e.kind == "Festival" and e.at // DAY < w.at // DAY for e in t.visible(w))
            and w.festival.casefold() in line.text.casefold()
            and re.search(r"\b(today|tonight)\b", line.text, re.I)
        ):
            review = Assessment(
                faithful=False, issue="The festival occurred earlier. Preserve its exact relative date."
            )
        if review.faithful:
            t.line = proposed
            break
        packet += "\nReplace this draft: " + line.text + "\nCorrect: " + review.issue
    if evidence:
        w.pc.experiences = (w.pc.experiences + [evidence])[-6:]
        if anchored and w.narration_version >= 4 and t.line != evidence:
            detail = t.line.removesuffix("\n\n" + evidence)
            w.pc.recent_details = (w.pc.recent_details + [detail])[-4:]
