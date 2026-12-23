"""Only direct input can establish a protagonist's words or voluntary choices."""

import re

from ...domain import DAY, Invalid
from ..model import Command
from ..region.state import H
from . import activities, assets, economy, knowledge, social
from .contracts import Intention, Opportunity
from .engine import Clock, choices, resolve
from .routing import SPEAK, describe
from .world import World, newcomer


def scene(w: World) -> str:
    n = w.player
    if not n:
        raise Invalid("Enter on a new branch first")
    p = w.people[n]
    if w.ended:
        return "This story has ended."
    if not p.alive:
        return "You have died. End this story, branch earlier or continue as a living resident."
    hazard = next((m.text for m in reversed(p.recent) if m.event == w.minds[n].danger), "")
    if p.destination:
        return f"You are on the way to {p.destination}. {hazard}".strip()
    present = social.present(w, n)
    company = []
    for other in present:
        person = w.people[other]
        busy = person.current
        what = {
            "work": "working",
            "study": "studying",
            "eat": "eating",
            "chores": "doing chores",
            "repair": "making repairs",
            "draw": "drawing",
            "wash": "washing up",
            "gather": "keeping company",
            "rest": "resting",
            "practice": "practising",
            "perform": "performing",
            "meet": "meeting someone",
        }.get(busy, "")
        company.append(other + (" is " + what if what else " is here"))
    people = ". ".join(company) + "." if company else "You are alone here."
    facts = " ".join(
        f"{x.about} · {x.claim}."
        for x in w.beliefs[n]
        if x.via == "seen" and x.about.startswith(p.place + " ")
    )
    occupation = f"You are occupied with {p.current}." if p.current else ""
    return " ".join(
        x
        for x in (
            f"You are at {p.place} in {w.sites[p.place]}. The weather is {w.weather[w.sites[p.place]]}.",
            people,
            hazard,
            facts,
            occupation,
        )
        if x
    )


def inquiry(w: World, text: str) -> str:
    n = w.player
    p = w.people[n]
    words = text.casefold()
    if any(k in words for k in ("destination", "where can", "places", "route")):
        known = (w.sites.keys() - w.homes.keys()) | {p.place, p.home}
        return " · ".join(
            f"{town} ({', '.join(sorted(k for k in known if w.sites[k] == town))})"
            for town in sorted(set(w.sites.values()))
        )
    if any(k in words for k in ("skill", "teach", "technique")):
        return (
            " · ".join(
                f"{domain} ({', '.join(sorted(s.techniques)) or 'no known techniques'})"
                for domain, s in sorted(w.material.skills[n].items())
            )
            or "You have yet to learn a trade."
        )
    if any(k in words for k in ("friend", "acquaintance", "trust", "contact")):
        contacts = set(p.ties) | w.social.bonds.get(n, {}).keys()
        lines = []
        for other in sorted(contacts):
            b = social.impression(w, n, other)
            parts = [p.ties.get(other, "acquaintance")]
            if b.shared:
                parts.append(f"{b.shared} activities together")
            if b.resentment:
                parts.append("you still feel let down")
            elif b.trust > 0:
                parts.append("you have reason to trust them")
            lines.append(f"{other} ({', '.join(parts)})")
        return " · ".join(lines) or "You have no established contacts here."
    if any(k in words for k in ("inventory", "carry", "own", "purse", "food")):
        items = ", ".join(f"{qty} {key}" for key, qty in sorted(w.inventories[n].items()) if qty)
        return f"You have {p.coins} coins and {p.food} meals." + (
            f" Your stores include {items}." if items else ""
        )
    if any(k in words for k in ("commit", "schedule", "appointment", "plan")):
        plans = [f"{x.aim} ({x.stage})" for x in w.lives[n].plans]
        if p.plan:
            plans.insert(0, p.plan)
        plans.extend(describe(a.terms) for a in social.appointments(w, n))
        return " · ".join(plans) or "There are no outstanding arrangements."
    if any(k in words for k in ("papers", "documents", "records", "pages")):
        return (
            " · ".join(f"{page.title}, signed {page.attributed}" for page in knowledge.visible(w, n))
            or "You see no accessible records."
        )
    if any(k in words for k in ("remember", "heard", "know", "believe")):
        return knowledge.context(w, n) or "You have no recent evidence."
    return scene(w)


def enter(w: World, cmd: Command) -> None:
    if w.player and w.people[w.player].alive:
        raise Invalid("Branch before changing viewpoint")
    if cmd.text:
        newcomer(w, cmd.text)
    n = cmd.actor or cmd.text
    if n not in w.people or not w.people[n].alive:
        raise Invalid("Choose a living person")
    w.player = n
    w.people[n].standing = False
    knowledge.observe(w, n)
    w.emit(n, "viewpoint", scene(w))


def direction(w: World, text: str) -> None:
    n = w.player
    p = w.people[n]
    if text == "end story" and not p.alive:
        w.ended = True
    elif not p.alive:
        raise Invalid("Choose a living viewpoint or end the story")
    elif text.startswith("I feel ") and text[7:].casefold() in {
        "relieved",
        "uneasy",
        "settled",
        "hopeful",
        "lonely",
        "afraid",
        "angry",
    }:
        w.minds[n].mood = text[7:]
    elif text.startswith("I intend to ") and len(text) > 12:
        p.plan = text[12:]
    elif (
        text in {"I concede", "I withdraw from the contest"}
        and n in w.activities
        and w.activities[n].action.kind == "perform"
    ):
        activities.interrupt(w, n, True)
        w.emit(n, "withdrawal", f"{n} withdraws before finishing.", [n, *social.present(w, n)])
    elif text == "I abandon my task" and n in w.activities:
        activities.interrupt(w, n, True)
    else:
        raise Invalid(
            "Use I feel … or I intend to … for present Direction. Branch earlier to change history."
        )
    w.emit(n, "direction", text)


def menu(w: World) -> list[Opportunity]:
    if w.ended or not w.player or not w.people[w.player].alive:
        return []
    # Projections must never advance a draw stream or mutate preferences.
    return choices(w.model_copy(deep=True), w.player)


def offer(w: World, text: str, target: str) -> Intention:
    """The offer specifies terms. Only a later joint meeting can settle them."""
    n = w.player
    p = w.people[n]
    match = re.fullmatch(r"offer (.+?) in (\d+) hours?:\s*(.+)", text, re.I | re.S)
    if not match or target not in social.present(w, n):
        raise Invalid("Select a listener and offer terms in a number of hours, then your words")
    terms, delay, words = match.groups()
    units, price = 1, 0
    if lesson := re.fullmatch(r"lesson (.+)", terms.lower()):
        domain = lesson[1]
        if not assets.rank(w, n, domain):
            raise Invalid("You lack the skill to teach that lesson")
        item = "lesson " + domain
    elif trade := re.fullmatch(r"(\d+) ([\w -]+) for (\d+) coins?", terms.lower()):
        units, price = int(trade[1]), int(trade[3])
        if trade[2] == "loan" or economy.available(w, n, trade[2]) < units:
            raise Invalid("You lack those goods")
        item = "trade " + trade[2]
    elif loan := re.fullmatch(r"loan (\d+) coins?", terms.lower()):
        units, item = int(loan[1]), "loan"
        if units > p.coins:
            raise Invalid("You lack those coins")
    else:
        raise Invalid("Offer a lesson, goods for a total price, or a loan")
    if not 1 <= units <= 10000 or price > 10000 or not 1 <= int(delay) <= 24 * 365:
        raise Invalid("Check the quantity, price and meeting time")
    return Intention(
        kind="propose",
        target=target,
        site=p.place,
        item=item,
        units=units,
        price=price,
        due=(w.at // H + int(delay)) * H,
        text=words,
    )


def direct(w: World, text: str, target: str) -> tuple[Intention, str]:
    n = w.player
    p = w.people[n]
    lower = text.lower().removeprefix("i ").rstrip(".")
    if text.casefold().startswith("confide "):
        phrase = text.split(" ", 1)[1].strip()
        if len(phrase) > 64 or not any(ch.isalnum() for ch in phrase):
            raise Invalid("Choose a private phrase of at most 64 characters")
        return Intention(kind="confide", target=target, text=phrase), "social"
    if text.casefold().startswith("offer "):
        return offer(w, text, target), "social"
    if m := re.fullmatch(r"(?:go|walk|travel) to (.+)", lower):
        site = next((k for k in w.sites if k.casefold() == m[1]), "")
        if not site:
            raise Invalid("Unknown destination")
        return Intention(kind="travel", site=site), "people"
    if m := re.fullmatch(r"(sleep|eat|work|rest|study|wash|chores)(?: for (\d+) hours?)?", lower):
        hours = int(m[2] or 1)
        if not 1 <= hours <= 24 or m[1] == "eat" and hours > 1:
            raise Invalid("Choose a valid duration")
        return Intention(kind=m[1], site=p.shift if m[1] == "work" else p.place, hours=hours), "people"
    if (
        lower == "perform"
        or lower.startswith(("perform ", "enter a ", "compete in "))
        and ("contest" in lower or lower.startswith("perform "))
    ):
        return Intention(kind="perform", site=p.place, text=text), "personal"
    if lower.startswith(
        (
            "try ",
            "draw ",
            "sing ",
            "sketch ",
            "write a poem ",
            "watch ",
            "listen ",
            "fish ",
            "walk along ",
        )
    ):
        return Intention(
            kind="pastime",
            site=p.place,
            text=f"{n} spends an hour on a personal activity. Their intention was “{text}”.",
        ), "personal"
    if lower.startswith("record ") and ":" in text:
        subject, claim = text.split(":", 1)
        return Intention(
            kind="write", item=subject.split(" ", 1)[1].strip(), text=claim.strip()
        ), "knowledge"
    if match := re.fullmatch(r"copy (.+) as (.+)", text, re.I):
        return Intention(kind="copy", item=match[1], text=match[2]), "knowledge"
    if match := re.fullmatch(r"write to (\w+):\s*(.+)", text, re.I):
        name = next(
            (
                k
                for k in p.ties.keys() | w.social.bonds.get(n, {}).keys()
                if k.casefold() == match[1].casefold()
            ),
            "",
        )
        if not name:
            raise Invalid("Choose a known correspondent")
        return Intention(kind="letter", target=name, text=match[2]), "social"
    if lower.startswith("read "):
        return Intention(kind="read", item=text.split(" ", 1)[1]), "knowledge"
    if m := re.fullmatch(r"invite (.+) to (.+) in (\d+) hours?", lower):
        site = next((k for k in w.sites if k.casefold() == m[2]), "")
        if target.casefold() != m[1] or not site:
            raise Invalid("Name the listener and a known destination")
        return Intention(
            kind="propose",
            target=target,
            site=site,
            item="conversation",
            text=text,
            due=w.at // H * H + int(m[3]) * H,
        ), "social"
    if m := re.fullmatch(r"choose (\d+)(?: (.+))?", text, re.S):
        options = menu(w)
        i = int(m[1]) - 1
        if not 0 <= i < len(options):
            raise Invalid("No such current option")
        a = options[i]
        intention = Intention.model_validate(a.model_dump(include=set(Intention.model_fields)))
        if a.kind in SPEAK:
            if not m[2]:
                raise Invalid("Supply your own words for this choice")
            intention.text = m[2]
        return intention, a.owner
    matches = [
        x
        for x in menu(w)
        if lower in {describe(x).lower(), x.kind + " " + x.item.lower(), x.kind}
        and (not target or x.target == target)
    ]
    if len(matches) != 1 or matches[0].kind in SPEAK:
        raise Invalid(
            "That action needs clarification. Select an available activity, travel, or speak directly."
        )
    return Intention.model_validate(
        matches[0].model_dump(include=set(Intention.model_fields))
    ), matches[0].owner


def command(clock: Clock, cmd: Command) -> None:
    w = clock.w
    if cmd.kind == "enter":
        enter(w, cmd)
        return
    n = w.player
    if not n or cmd.actor and cmd.actor != n:
        raise Invalid("Act only as your current character")
    p = w.people[n]
    text = cmd.text.strip()
    if cmd.kind == "direction":
        direction(w, text)
        return
    if not p.alive:
        raise Invalid("This life has ended")
    if cmd.kind == "inquiry":
        w.emit(n, "inquiry", inquiry(w, text))
        return
    if cmd.kind == "say":
        pending = social.inbox(w, n)
        reply = "reply" if pending and pending.actor == cmd.target else "ask"
        if reply == "reply" and pending and pending.action.kind == "ask" and text.endswith("?"):
            reply = "follow up"
        a = Intention(kind=reply, target=cmd.target, text=text)
        owner = "social"
    elif cmd.kind != "action":
        raise Invalid("Unsupported player command")
    elif match := re.fullmatch(
        r"schedule (sleep|wash|eat|work|chores|study|leisure) at (\d{1,2})", text.lower()
    ):
        hour = int(match[2])
        if hour > 23:
            raise Invalid("Use a clock hour from 0 to 23")
        p.habits[hour] = "supper" if match[1] == "eat" else match[1]
        w.emit(n, "instructions", f"{match[1]} at {hour:02}:00 when routines are authorized.")
        return
    elif text in {"authorize routines", "revoke routines"}:
        p.standing = text == "authorize routines"
        w.emit(n, "instructions", text)
        return
    elif text in {"interrupt", "cancel"}:
        activities.interrupt(w, n, text == "cancel")
        return
    elif text == "resume":
        if n not in w.suspended:
            raise Invalid("No interrupted task")
        t = w.suspended[n]
        activities.begin(w, n, t.action, t.owner, resume=True)
        return
    elif text in {"continue", "continue work"}:
        if n not in w.activities:
            raise Invalid("No activity in progress")
        activities.begin(w, n, Intention(kind="continue"), "people")
        return
    else:
        a, owner = direct(w, text, cmd.target)
    event = w.emit(n, "choice", text)
    w.cause = event
    try:
        resolve(w, n, a, owner)
    finally:
        w.cause = 0
    if owner == "social" and a.kind in {"ask", "propose", "counter", "follow up"} and w.routes:
        clock.decide(a.target)


def timestamp(at: int) -> str:
    return f"Day {1 + at // DAY} · {at // H % 24:02}:{at // 60 % 60:02}"
