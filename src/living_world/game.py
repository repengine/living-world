"""Apply one player's command to a working copy of the world."""

from __future__ import annotations

import json
import re
from typing import Literal

from .domain import DAY, Command, Invalid, Letter, Record, Turn, World
from .generation import expand
from .mechanics import resolve
from .providers import Brain, Decision, Line
from .simulation import advance, here, injure, learn, observe, train


class Intent(Record):
    verb: Literal[
        "go",
        "talk",
        "promise",
        "look",
        "work",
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
    return b.ask(
        "Interpreter",
        "Translate only this player's declared intent. Never invent a choice. Give exact known names. Unknown if unclear. Wait expects e.g. 3 hours.",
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


def converse(w: World, t: Turn, b: Brain, i: Intent) -> None:
    name = exact(i.target, here(w))
    a = w.people[name]
    words = i.argument
    if not words:
        raise Invalid("What would you like to say?")
    promise = i.verb == "promise" or bool(re.search(r"\bi promise\b", words, re.I))
    theirs = a.tie(w.player)
    mine = w.pc.tie(name)
    answer = a.greeting
    if theirs.memories:
        answer = f"I remember what you said. “{theirs.memories[-1][:120]}”"
    if any(
        word in words.lower()
        for word in ["news", "heard", "fleet", "tender", "register", "ledger", "evidence"]
    ):
        knows = any(r.claim == w.mystery.clue for r in w.pc.beliefs)
        if name == w.mystery.witness and knows:
            learn(w, w.player, w.mystery.truth, name, True)
            answer = w.mystery.truth
        else:
            answer = w.news[-1].claim if len(w.news) > 1 else w.mystery.rumour
    if "work" in words.lower():
        answer = f"I work at {a.work}. You can always try a shift there."
    if promise:
        answer = "I’ll hold you to that."
        for tie in (theirs, mine):
            tie.promises.append(words)
        theirs.feelings["trust"] = "tentative"
        mine.feelings["obligation"] = "a promise given"
        t.emit(w, "PromiseMade", words, audience=[name])
    elif "remember" in words.lower() and theirs.promises:
        answer = f"You promised me this. “{theirs.promises[-1]}”"
    elif "thank" in words.lower():
        theirs.feelings["affection"] = "warmed by your kindness"
    # Ask only for delivery of authorized content, never private knowledge.
    reply = b.ask(
        "Character",
        "Speak as this resident, addressing the player's line in your own voice. Use only the supplied public reply and conversation. No additional facts.",
        json.dumps(
            {
                "speaker": name,
                "voice": a.voice,
                "line": words,
                "reply": answer,
                "prior": theirs.memories[-2:],
            }
        ),
        Line(text=answer),
    ).text
    for tie in (mine, theirs):
        tie.memories.append(words)
        tie.feelings["familiarity"] = "spoken together"
    exchange = f"“{words}”\n\n{name} answers, “{reply}”"
    mine.memories[-1] = exchange
    t.emit(w, "ConversationOccurred", exchange, name, [name, w.player])
    advance(w, t, b, 60)


def challenge(w: World, t: Turn, b: Brain, i: Intent) -> None:
    combat = i.verb == "fight"
    target = exact(i.target or i.argument, here(w))
    danger = i.argument.lower().startswith("lethal")
    if danger and i.argument.lower() != "lethal confirmed":
        raise Invalid("Death is possible. Use fight lethal confirmed only if you accept that risk.")
    if combat and any(x.severity in ("severe", "critical") for x in w.pc.wounds):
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
    if combat and check.result != "success":
        injure(
            w,
            t,
            "A cut across your side",
            danger and check.result == "setback",
            check.result == "setback",
        )
    if not combat:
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
    local = Direction(
        destination=choices[0] if len(choices) == 1 else "",
        injured=bool(re.search("wound|injur", text, re.I)),
        protected=bool(re.search("escape|safe", text, re.I)),
        captured=bool(re.search("captur|prisoner", text, re.I)),
        scene=text,
    )
    d = b.ask(
        "Interpreter",
        "Translate an explicit new scene into supported events only. Destination must be an exact adjacent site. Leave scene empty for contradictory history or unknown consequences.",
        json.dumps({"scene": text, "exits": routes}),
        local,
    )
    if not d.scene or not (d.destination or d.injured or d.protected or d.captured):
        raise Invalid(
            "Direction supports movement to an exit, escape, injury or capture. Describe the new outcome."
        )
    if d.destination:
        d.destination = exact(d.destination, routes)
    t.emit(w, "Authored", "You direct the next scene.")
    if not advance(w, t, b, w.places[w.pc.place].routes.get(d.destination, 10) * 60):
        return
    if d.injured:
        injure(w, t, "A wound from the encounter")
    if d.protected:
        w.pc.plan = ""
        t.emit(w, "Escape", "The others reach safety.")
    if d.captured:
        w.pc.plan = "captive"
        t.emit(w, "Captivity", "You wake under guard. Your hands are bound.")
    if d.destination:
        arrive(w, t, d.destination)


def arrive(w: World, t: Turn, site: str) -> None:
    w.pc.place = site
    observe(w)
    t.emit(w, "CharacterTravelled", f"You reach {site}. {w.places[site].detail}")


def action(w: World, t: Turn, b: Brain, i: Intent) -> None:
    a = w.pc
    verb, arg = i.verb, i.argument.strip()
    site = w.places[a.place]
    if verb == "look":
        text = site.detail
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
            t.emit(w, "TimePassed", f"You spend {arg} at {a.place}. {site.detail}")
    elif verb in ("work", "train"):
        skill = exact(
            arg or w.craft, list(dict.fromkeys([*a.skills, w.craft, "Fighting", "Persuasion", w.power]))
        )
        if any(x.severity in ("critical", "severe") for x in a.wounds):
            raise Invalid("You need treatment and rest.")
        if not advance(w, t, b, 8 * 3600):
            return
        if verb == "work":
            a.coins += 3
            t.emit(w, "WagesEarned", f"You finish a shift at {a.place} and earn three {w.currency}.")
        else:
            t.emit(w, "Training", f"You spend the day practising {skill}.")
        train(w, t, skill)
    elif verb == "help":
        group = exact(arg, list(w.groups))
        g = w.groups[group]
        if g.finished:
            raise Invalid("That project is complete.")
        g.progress += 2
        if advance(w, t, b, 7200):
            t.emit(w, "Contribution", f"You spend two hours helping {group} with its work.")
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
        if a.coins < 1:
            raise Invalid("You lack the necessary supplies.")
        a.coins -= 1
        t.emit(w, "PowerUsed", w.effect)
        advance(w, t, b, 300)
    elif verb == "treat":
        if not a.wounds or a.coins < 2:
            raise Invalid("Treatment needs an injury and two currency units.")
        x = next((y for y in a.wounds if not y.treated), None)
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
        if a.coins < 5:
            raise Invalid("You need five currency units.")
        a.coins -= 5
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


def present(w: World, t: Turn, b: Brain, pace: str) -> None:
    evidence = "\n\n".join(e.text for e in t.visible(w))
    frame = json.dumps(
        {
            "pace": pace,
            "place": w.pc.place,
            "scene": w.places[w.pc.place].detail,
            "visible": evidence,
            "present": here(w),
        }
    )
    hint = b.ask(
        "Director",
        "Suggest emphasis only. Preserve quiet and the selected pace.",
        frame,
        Line(text="Respect the moment."),
    )
    line = b.ask(
        "Narrator",
        "Write in second-person present tense. Render only the provided visible events, retaining speech verbatim. No invented outcomes, feelings, decisions, rolls or follow-up question.",
        frame + "\nEmphasis: " + hint.text,
        Line(text=evidence),
    )
    check = b.ask(
        "Critic",
        "Return choice 0 if faithful to visible evidence and player agency, otherwise 1.",
        frame + "\nDraft: " + line.text,
        Decision(choice=0),
    )
    t.line = evidence if check.choice else line.text
