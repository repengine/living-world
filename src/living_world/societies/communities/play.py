"""One player can interrupt the same actions, shortages and disputes as anyone else."""

from __future__ import annotations

import re

from . import appeals, clock, economy, freight, kin, politics, social
from .accounts import endow
from .decisions import MARKET_MODEL, MODEL, Ask, Question, decide, speech
from .state import DAY, Command, H, Invalid, Person, Task, World, timestamp

LOCATIONS = (
    "Square",
    "Harbor",
    "Mill",
    "Yard",
    "Inn",
    "Market",
    "Ford",
    "Fields",
    "Forge",
    "Hall",
    "Keep",
    "Wood",
)
MATERIAL = {
    "work",
    "repair",
    "salvage",
    "experiment",
    "buy",
    "sell",
    "give",
    "barter",
    "lend",
    "repay",
    "store",
    "retrieve",
    "hire",
    "ship",
    "ration",
    "eat",
    "teach",
}
MINUTES = {
    "support": 2,
    "oppose": 2,
    "petition": 5,
    "visit": 30,
    "gather": 60,
    "project": 10,
    "adopt": 30,
    "repair": 120,
    "repair road": 120,
    "salvage": 180,
    "work": 120,
    "teach": 60,
    "care": 60,
    "move": 15,
    "experiment": 120,
}
WORDS = {
    "bake": "work bake",
    "cook": "work hearth",
    "sleep": "rest",
    "walk": "move",
    "go": "move",
    "eat": "eat",
    "read": "inspect",
    "surrender": "yield",
    "negotiate": "parley",
    "attack": "threaten",
    "fight": "threaten",
    "promise": "pledge",
    "help": "aid",
}


def validate_entry(w: World, actor: str, visitor: str) -> None:
    if w.ended or (w.player and w.people[w.player].alive) or bool(actor) == bool(visitor):
        raise Invalid("Choose one available life.")
    if actor and actor not in w.living():
        raise Invalid("That person is unavailable.")
    if visitor and (
        w.player
        or not visitor.isalpha()
        or len(visitor) > 32
        or visitor.casefold() in {x.casefold() for x in [*w.people, *w.towns, "outside"]}
    ):
        raise Invalid("Use a new, simple name.")


def enter(w: World, actor: str, visitor: str) -> None:
    validate_entry(w, actor, visitor)
    if visitor:
        n = visitor
        t = w.towns[0]
        p = w.people[n] = Person(
            name=n,
            town=t,
            home=f"{n}'s lodging",
            goal="Find a place to live",
            traits={k: 50 for k in next(iter(w.people.values())).traits},
        )
        kin.enroll(w, n)
        economy.settle(w, n, t, p.home)
        endow(w, n, 18, {"food": 6})
    else:
        n = actor
    w.player = n
    w.trail = []
    w.watches = []
    w.orders = []
    w.replies = {}
    w.routines = False
    w.waiting = 0
    w.until_watch = ""
    w.emit(
        n,
        "arrival" if visitor else "viewpoint",
        f"You {'arrive in' if visitor else 'take up your life in'} {w.people[n].town} as {n}.",
    )


def nearby(w: World) -> list[str]:
    n = w.player
    return [k for k in w.living() if kin.near(w, n, k)] if n else []


def scene(w: World) -> str:
    n = w.player
    p = w.people[n]
    if w.ended:
        return "Your story is closed. Its history remains."
    if not p.alive:
        return "You have died. End this story, return to an earlier day or continue in another life."
    if p.away:
        return "You are beyond the region. You can return when the route is open."
    if n in w.travel:
        return f"You're on the road to {w.destinations[n]}. You expect to arrive at {timestamp(w.travel[n])}."
    line = (
        "The roofs run down to the harbor."
        if p.town == w.towns[0]
        else "Above the market roofs, the road winds toward the keep."
    )
    text = f"{line} You are at the {p.site} in {p.town}. The weather is {w.weather[p.town]}."
    if n in w.tasks:
        text += f" You are midway through {w.tasks[n].verb}."
    if n in w.suspended:
        text += " You have work left unfinished."
    if p.hunger:
        text += f" You have missed {p.hunger} meals."
    if p.health < 45:
        text += " You are badly hurt."
    if w.stopping:
        text += " " + w.stop_reason
    elif n not in w.tasks:
        outstanding = notebook(w)
        notices = outstanding["Open requests"] + outstanding["Local hearings"]
        if notices:
            text += " " + notices[0]
    if n in w.civic.imprisoned:
        text += " You are in custody."
    return text


def claims(w: World, n: str) -> list[str]:
    p = w.people[n]
    return [
        k
        for k, e in w.society.probate.items()
        if e.heir
        and n != e.heir
        and n in e.claimants
        and w.day <= e.at + 30
        and not e.contested_by
        and kin.near(w, n, e.heir)
        and p.town == w.people[k].town
        and not any(x.recipient == n and x.subject == k for x in w.society.notices)
    ]


def notebook(w: World) -> dict[str, list[str]]:
    n = w.player
    p = w.people[n]
    return {
        "Belongings": [f"{p.coins} coins", *(f"{q} {k}" for k, q in sorted(p.inventory.items()) if q)],
        "My household": [
            p.home,
            *(f"Parent · {k}" for k in p.parents),
            *(f"Child · {k}" for k in p.children),
            *([f"Partner · {p.partner}"] if p.partner else []),
        ],
        "Open requests": [
            f"{a.person} needs {a.amount} {a.item} by {timestamp(a.due)}."
            for a in w.appeals.values()
            if n in a.witnesses and (n == a.person or appeals.present(w, a, n))
        ],
        "Local hearings": [
            f"{o.person} seeks a hearing about {o.subject} at {timestamp(o.due)}."
            for o in w.civic.orders
            if o.town == p.town and not p.away and n not in w.travel
        ],
        "What I have heard": [
            f"{r.source} reported {r.kind} by {r.subject}."
            + (" That account was corrected." if r.corrected else "")
            for r in p.gossip
            if r.source != n
        ],
        "Commitments": [
            f"{a.actor} and {a.target} · {a.kind} {a.item} · "
            + (
                f"agreed, finish before {timestamp((a.due + 1) * DAY)}"
                if a.accepted
                else f"pending until {timestamp(a.expires * DAY)}"
            )
            for a in w.society.offers
            if n in (a.actor, a.target)
        ]
        + [f"I owe {v} coins to {k}" for k, v in p.debts.items()],
        "Skills": [f"{k} · {v}" for k, v in p.skills.items()],
        "Memories": p.record + [m.text for m in p.milestones[-8:]],
        "Records": list(p.readings.values()),
        "Personal aims": [p.goal],
        "Inheritance claims": [
            f"You can contest {k}’s estate before {timestamp((w.society.probate[k].at + 31) * DAY)}."
            for k in claims(w, n)
        ],
        "Watches": w.watches,
        "Instructions": [
            ("Daily routines authorized" if w.routines else "I choose my own work"),
            *(t.verb + " " + t.item + " · " + timestamp(t.due) for t in w.orders),
        ],
    }


def suggestions(w: World) -> list[str]:
    n = w.player
    p = w.people[n]
    if p.away:
        return ["return"]
    if n in w.travel:
        return ["turn back"]
    if n in w.tasks:
        return ["interrupt", "cancel"]
    if w.civic.army and politics.in_reach(w, n, w.civic.army):
        if n not in w.civic.army.party + w.civic.army.defenders:
            return ["parley", "enlist" if p.town == w.civic.army.town else "defend"]
        return ["parley", "defend", "flee"]
    out = []
    if n in w.suspended:
        out.append("resume")
    out.extend("contest " + k for k in claims(w, n))
    for request in w.appeals.values():
        if appeals.present(w, request, n) and n not in request.refused:
            out.extend(
                [f"answer {request.amount} {request.item} {request.person}", "refuse " + request.person]
            )
    for a in w.society.offers:
        if n == a.target and not a.accepted:
            out.extend(["accept " + a.actor, "decline " + a.actor])
        if a.accepted and n in (a.actor, a.target) and n not in a.contributions:
            if a.kind == "project":
                out.append("contribute " + (a.target if n == a.actor else a.actor))
            elif n == a.actor:
                out.append("fulfill " + a.target)
    for o in w.civic.orders:
        if o.town == p.town and n not in o.support + o.opposition:
            out += ["support " + o.person, "oppose " + o.person]
    if (
        not p.away
        and n not in w.travel
        and w.economy.stock[p.town + " market"]["grain"] < freight.grain_target(w, p.town)
        and not w.civic.service.get("grain " + p.town)
    ):
        out.insert(0, "reserve grain" if w.economy.markets[p.town].delegate == n else "petition grain")
    spring = w.economy.land[p.town].resources["water"]
    if spring.stock < spring.limit // 4 and not w.civic.service.get("water " + p.town):
        out.append("reserve water" if w.civic.leaders[p.town] == n else "petition water")
    if p.hunger:
        out.append("eat" if p.inventory.get("food", 0) else "buy 1 food")
    if nearby(w):
        out.append("visit " + nearby(w)[0])
    out.extend(["work gather", *(f"travel {t}" for t in w.towns if t != p.town), "rest 1"])
    return out[:5]


def inquiry(w: World, text: str) -> str:
    lower = text.casefold()
    p = w.people[w.player]
    if "here" in lower or "near" in lower:
        return ", ".join(nearby(w)) or "You see nobody close enough to speak to."
    if "aim" in lower or "plan" in lower:
        return p.goal
    if "grain" in lower and "price" not in lower:
        if p.away or p.name in w.travel:
            raise Invalid("You cannot inspect the grain stores from here.")
        stock = w.economy.stock[p.town + " market"]["grain"]
        merchant = w.economy.markets[p.town].delegate
        deadline = w.civic.service.get("expiry grain " + p.town)
        rule = (
            f"An import order runs through day {deadline} since founding."
            if deadline
            else "No special import order is open."
        )
        if merchant == w.player:
            rule += (
                " Use ‘reserve cancel’ to end future purchases."
                if deadline
                else " Use ‘reserve grain’ to buy grain from the market purse for up to 30 days."
            )
        elif not deadline:
            rule += " Try ‘petition grain’. The merchant must agree."
        return f"The market has {stock} grain. {rule}"
    if "market" in lower or "price" in lower:
        if p.away or p.name in w.travel:
            raise Invalid("You cannot see the stalls.")
        return (
            ", ".join(f"{k} costs {v}" for k, v in w.economy.markets[p.town].prices.items())
            or "No prices posted yet."
        )
    if "water" in lower or "spring" in lower:
        if p.away or p.name in w.travel:
            raise Invalid("You cannot inspect the spring from here.")
        pool = w.economy.land[p.town].resources["water"]
        rule = (
            "Drinking water takes priority."
            if w.civic.service.get("water " + p.town)
            else "Work draws first. You can petition for water."
        )
        return f"The spring holds {pool.stock} of {pool.limit} measures. {rule}"
    if "roof" in lower or "shelter" in lower:
        roof = w.economy.assets.get(p.home + " roof")
        if not roof or p.away or p.name in w.travel or roof.town != p.town:
            return "You cannot inspect your roof here."
        return f"The roof at {p.home} is at {roof.condition}/{roof.original}. To repair it use ‘repair roof’ with one board or two wood."
    if "tool" in lower:
        return (
            ", ".join(
                f"{k} ({a.condition}/{a.original})"
                for k, a in w.economy.assets.items()
                if a.owner == w.player
            )
            or "You own no tools."
        )
    key = next(
        (
            k
            for term, k in {
                "remember": "Memories",
                "rumour": "What I have heard",
                "rumor": "What I have heard",
                "hearing": "Local hearings",
                "inherit": "Inheritance claims",
                "estate": "Inheritance claims",
                "request": "Open requests",
                "family": "My household",
                "owe": "Commitments",
                "promise": "Commitments",
                "commit": "Commitments",
                "learn": "Skills",
                "skill": "Skills",
                "know": "Records",
                "carr": "Belongings",
                "coin": "Belongings",
                "food": "Belongings",
            }.items()
            if term in lower
        ),
        "",
    )
    return (" · ".join(notebook(w)[key]) or "Nothing comes to mind.") if key else scene(w)


def duration(text: str) -> int:
    match = re.fullmatch(
        r"(\d+)\s*(seconds?|minutes?|hours?|days?|weeks?|years?|s|m|h|d|w|y)?", text.strip().lower()
    )
    if not match:
        raise Invalid("Use a duration such as 10 minutes or 2 days.")
    seconds = (
        int(match[1])
        * {"s": 1, "m": 60, "h": H, "d": DAY, "w": 7 * DAY, "y": 365 * DAY}[(match[2] or "h")[0]]
    )
    if not 0 < seconds <= 365 * DAY:
        raise Invalid("Choose up to a year per wait.")
    return seconds


def prepare(w: World, cmd: Command) -> Command:
    if cmd.kind == "say" and w.local and w.edition == "E2":
        return cmd.model_copy(update={"observed_reply": True})
    if cmd.kind in {"advance", "wait"}:
        if bool(w.player) != (cmd.kind == "wait"):
            raise Invalid("Use a player wait after entering the world.")
        when = cmd.until
        text = cmd.text.lower().strip()
        if not when:
            if text == "continue":
                when = w.waiting
            elif text in {"until morning", "until midnight"}:
                when = w.day * DAY + (7 * H if "morning" in text else 0)
                if when <= w.at:
                    when += DAY
            elif text.startswith("until "):
                when = w.at + 365 * DAY
            else:
                when = w.at + duration(text)
        if when <= w.at:
            raise Invalid("Choose a future time.")
        return cmd.model_copy(update={"until": when})
    return cmd


def _watch(text: str) -> str:
    text = re.sub(
        r"^(?:wake me (?:if|when) |keep an ear out for |tell me about |watch (?:for )?|until |news of (?:the )?)",
        "",
        text.strip().lower(),
    )
    for term, key in {
        "wagon": "delivery",
        "arrives": "arrival",
        "missing grain": "grain",
        "fighting": "blow",
        "shortage": "shortage",
        "someone comes": "invitation",
    }.items():
        if term in text:
            return key
    return text


def parse(w: World, text: str, listener: str, ask: Ask) -> Task:
    n = w.player
    p = w.people[n]
    text = text.strip().strip(".")
    low = re.sub(r"^i (?:try to |want to )?", "", text.casefold())
    low = low.replace("’s ", " ").replace("'s ", " ")
    if low.startswith("record "):
        return Task(actor=n, verb="record", item=text[7:])
    tools = [k for k, a in w.economy.assets.items() if a.town == p.town and a.original]
    if re.match(r"^(?:strip|dismantle|salvage|break apart|take apart|take .* apart)\b", low):
        own = w.economy.tools.get(n, "")
        named = sorted([k for k in tools if k.casefold() in low], key=lambda k: low.index(k.casefold()))
        source = named[0] if named and w.economy.assets[named[0]].owner == n else own
        if (
            not source
            or source not in tools
            or not any(
                term in low
                for term in (
                    source.casefold(),
                    "my " + w.economy.assets[source].tool,
                    "the " + w.economy.assets[source].tool,
                )
            )
        ):
            raise Invalid("Name available equipment that belongs to you.")
        patches = [k for k in named if k != source]
        patch = patches[0] if patches else ""
        if len(patches) > 1 or (not patch and ("patch" in low or " for " in low)):
            raise Invalid("Whose tools should be patched?")
        return Task(actor=n, verb="salvage", item=source, target=patch)
    for phrase, method in {
        "make a simple meal": "work hearth",
        "prepare a meal": "work hearth",
        "grind grain": "work grind",
        "go fishing": "work fish",
        "gather wood": "work chop",
        "gather firewood": "work chop",
        "gather food": "work gather",
        "forage": "work gather",
        "look at the deed": "inspect pasture",
        "repair the road": "repair road",
    }.items():
        if low == phrase:
            low = method
    if low.startswith("repair road"):
        return Task(actor=n, verb="repair road")
    head, _, tail = low.partition(" ")
    mapped = WORDS.get(head, head)
    if " " in mapped:
        mapped, tail = mapped.split(" ", 1)
    if mapped not in {
        "volunteer",
        "request",
        "refuse",
        "answer",
    } | MATERIAL | social.VERBS | politics.VERBS | {"move", "rest", "travel"}:
        if not w.local:
            raise Invalid(
                "Please describe the intended work, recipient or destination more specifically."
            )
        methods = [
            "work hearth",
            "work gather",
            "work grind",
            "work chop",
            "work forge",
            "work fish",
            "rest",
            "parley",
            "defend",
            "repair road",
            "clarify",
        ]
        prompt = Question(
            role="interpret",
            actor=n,
            facts=[f"I am in {p.town}."],
            goal=text,
            options=methods,
            seed=w.seed,
        )
        proposed = methods[decide(w, ask, prompt).choice - 1]
        if proposed == "clarify":
            return Task(actor=n, verb="clarify")
        return Task(actor=n, verb="clarify", item=proposed)
    tail = re.sub(r"^(to |for |at |the )+", "", tail.strip())
    names = {k.lower(): k for k in [*w.people, *w.towns, *LOCATIONS, *tools, *w.economy.homes]}
    units = 1
    count = re.search(r"\b(\d+)\b", tail)
    if count:
        units = int(count[1])
        if not 1 <= units <= 10000:
            raise Invalid("Use a positive quantity.")
        tail = (tail[: count.start()] + tail[count.end() :]).strip()
    if mapped == "rest" and units > 24:
        raise Invalid("Rest at most 24 hours at once.")
    if mapped == "move" and names.get(tail) in w.towns:
        mapped = "travel"
    target = listener
    if mapped == "ship" and tail.endswith(" outside"):
        target = "outside"
        tail = tail.removesuffix(" outside")
    if mapped in social.VERBS | {
        "request",
        "refuse",
        "answer",
        "volunteer",
        "support",
        "nominate",
        "oppose",
        "strike",
        "steal",
        "threaten",
        "denounce",
        "free",
        "arrest",
        "raid",
        "ship",
        "give",
        "hire",
        "barter",
        "repay",
        "lend",
        "teach",
    }:
        words = tail.split()
        for index in (-1, 0):
            if words and names.get(words[index], "") in [*w.people, *w.towns]:
                chosen = names[words.pop(index)]
                if target and chosen != target:
                    raise Invalid("Please clarify the intended person.")
                target = chosen
                tail = " ".join(words).removesuffix(" to").strip()
                break
    if mapped == "salvage" and " for " in tail:
        tail, key = tail.split(" for ", 1)
        if key not in names:
            raise Invalid("Choose the tool to patch.")
        target = names[key]
    item = names.get(tail, tail)
    if mapped == "move" and item not in LOCATIONS:
        raise Invalid("Choose a known place.")
    return Task(actor=n, verb=mapped, item=item, target=target, units=units)


def start(w: World, t: Task, ask: Ask) -> None:
    n = w.player
    if t.verb == "clarify":
        w.emit(
            n,
            "clarification",
            f"Do you mean ‘{t.item}’? Enter it to try."
            if t.item
            else "What materials, method or person do you have in mind.",
        )
        return
    if n in w.tasks or n in w.travel:
        raise Invalid("Interrupt your current activity first.")
    if t.verb == "travel":
        clock.travel(w, n, t.item)
        clock.advance(w, w.travel[n], ask)
        return
    if t.verb in {
        "strike",
        "defend",
        "yield",
        "desert",
        "flee",
        "withdraw",
        "parley",
        "enlist",
        "stand",
        "resist",
    }:
        clock.deliver(w, t)
        clock.advance(w, w.at + 1, ask)
        return
    seconds = t.units * H if t.verb == "rest" else MINUTES.get(t.verb, 1) * 60
    if w.edition == "E2" and t.verb == "work":
        from .production import TOOLS, labor_cost, trade

        p = w.people[n]
        skill = t.item or trade(p.work)
        asset = w.economy.assets.get(w.economy.tools.get(n, ""))
        equipped = bool(
            asset
            and asset.town == p.town
            and asset.owner == n
            and asset.condition
            and trade(p.work) == skill
        )
        rank = p.skills.get(skill, 0) + int(skill in w.economy.methods.get(n, []))
        seconds = H * labor_cost(skill, rank, skill in TOOLS and not equipped)
    t.started = w.at
    t.due = w.at + seconds
    t.cause = w.emit(
        n,
        "attempt",
        f"You set out to {t.verb} {t.item} {t.target}.".replace("  ", " ").replace(" .", "."),
        until=t.due,
    )
    w.tasks[n] = t
    clock.advance(w, t.due, ask)


def command(w: World, cmd: Command, ask: Ask) -> None:
    n = w.player
    text = cmd.text.strip()
    low = text.lower()
    if cmd.kind == "enter":
        enter(w, cmd.target, text)
        return
    if not n or w.ended or not text:
        raise Invalid("Enter an open story and choose what to do.")
    p = w.people[n]
    if not p.alive:
        if cmd.kind == "direction" and low == "end story":
            w.ended = True
            w.emit(n, "ending", "Your story ends here.")
            return
        raise Invalid("Continue as someone else, branch earlier or end this story.")
    if cmd.kind == "inquiry":
        w.emit(n, "inquiry", inquiry(w, text))
    elif cmd.kind == "direction":
        if low.startswith("i intend to "):
            p.goal = text[12:]
        elif low == "i concede":
            clock.deliver(w, Task(actor=n, verb="yield"))
        elif not low.startswith("i feel "):
            raise Invalid(
                "Direct a present intention, feeling or concession. Change earlier events by branching."
            )
        w.emit(n, "direction", text)
    elif cmd.kind == "watch":
        if low == "clear":
            w.watches.clear()
        elif _watch(text) and _watch(text) not in w.watches:
            w.watches.append(_watch(text))
        w.emit(n, "watch", "Current watches · " + (", ".join(w.watches) or "none"))
    elif cmd.kind == "order":
        if low in {"authorize routines", "revoke routines"}:
            w.routines = low.startswith("authorize")
        elif low == "cancel orders":
            w.orders.clear()
        elif low.startswith("in ") and "," in text:
            delay, body = text.split(",", 1)
            order = parse(w, body.strip(), cmd.target, ask)
            if order.verb not in {"work", "eat", "rest", "repair", "buy", "fulfill", "give"}:
                raise Invalid("Name familiar work, food, repairs, purchases or an explicit transfer.")
            order.due = w.at + duration(delay[3:])
            order.cause = w.emit(n, "authorized", text, until=order.due)
            w.orders.append(order)
        else:
            raise Invalid("Try ‘authorize routines’ or ‘in 3 hours, work hearth’.")
        w.emit(n, "instruction", text)
    elif cmd.kind == "say":
        k = cmd.target
        if k not in nearby(w):
            raise Invalid("Choose someone who can hear you.")
        event = w.emit(n, "speech", f"You say to {k}, “{text}”", audience=[k, n])
        answer = speech(w, k, n, text, ask, observed=cmd.observed_reply)
        e = w.emit(k, "reply", f"{k} says, “{answer}”", audience=[k, n], causes=[event])
        social.react(w, n, k, "visit", e)
        social.react(w, k, n, "visit", event)
        clock.advance(w, w.at + 8 + len(text.split()) // 2, ask)
    elif cmd.kind == "action":
        if low == "turn back" and n in w.travel:
            del w.travel[n], w.destinations[n]
            w.emit(n, "returned", f"You turn back toward {p.town}.")
        elif low in {"interrupt", "cancel"}:
            if n not in w.tasks:
                raise Invalid("Nothing is in progress.")
            task = w.tasks.pop(n)
            if low == "interrupt":
                task.due -= w.at
                w.suspended[n] = task
            w.emit(n, "interruption", f"You {low} your work.", causes=[task.cause])
        elif low == "resume":
            if n in w.travel or n in w.tasks or n not in w.suspended:
                raise Invalid("No interrupted work is available.")
            task = w.suspended.pop(n)
            task.due += w.at
            w.tasks[n] = task
            clock.advance(w, task.due, ask)
        else:
            parts = (
                re.split(r"\s+(?:and )?then\s+", text, flags=re.I)
                if not low.startswith("record ")
                else [text]
            )
            if len(parts) > 3:
                raise Invalid("Choose at most three consecutive actions.")
            tasks = [parse(w, part.rstrip(",."), cmd.target, ask) for part in parts]
            if len(tasks) > 1 and any(
                t.verb not in {"work", "move", "rest", "eat", "repair", "travel", "buy"} for t in tasks
            ):
                raise Invalid("Separate important decisions from routine work.")
            for t in tasks:
                start(w, t, ask)
                if w.stopping or n in w.tasks or n in w.travel or not p.alive:
                    break
    else:
        raise Invalid("Choose a response mode.")


def step(w: World, cmd: Command, ask: Ask) -> bool:
    w.events = []
    w.stopping = 0
    w.stop_reason = ""
    w.until_watch = ""
    if cmd.kind in {"advance", "wait"}:
        if cmd.market_review:
            if (
                cmd.kind != "advance"
                or w.player
                or w.edition != "E2"
                or not w.local
                or w.model not in (MODEL, MARKET_MODEL)
            ):
                raise Invalid("Choose a local E2 history without a player for market review.")
            w.model = MARKET_MODEL
        if cmd.kind == "wait":
            w.waiting = 0
            if cmd.text.lower().startswith("until ") and cmd.text.lower() not in {
                "until morning",
                "until midnight",
            }:
                w.until_watch = _watch(cmd.text)
        clock.advance(w, min(cmd.until, w.at + 30 * DAY), ask)
        w.until_watch = ""
        return bool(w.stopping or w.at >= cmd.until or w.player and not w.people[w.player].alive)
    command(w, cmd, ask)
    return True
