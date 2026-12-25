"""One player can interrupt the same actions, shortages and disputes as anyone else."""

from __future__ import annotations

import re

from ..domain import rations
from ..domain.accounts import endow
from ..domain.agreements import open_business
from ..domain.judgments import accounts_heard
from ..domain.knowledge import recall
from ..domain.participation import Tender
from ..domain.presence import (
    asleep,
    at_home,
    at_service,
    capable_adult,
    free_listener,
    together,
    tool_here,
    walking,
    witness,
)
from ..domain.recollection import dated, situation
from ..domain.state import DAY, Command, H, Invalid, Person, Task, World, timestamp
from . import (
    access,
    accommodation,
    activities,
    attendance,
    bargains,
    clock,
    conversation,
    correspondence,
    custody,
    delivery_orders,
    directions,
    economy,
    freight,
    hiring_desk,
    households,
    housing,
    intake,
    kin,
    livelihoods,
    lodging,
    mandates,
    notices,
    occupation,
    offices,
    politics,
    prices,
    production,
    recovery,
    relationships,
    residence,
    shift_requests,
    social,
    staffing,
    statements,
    stays,
    tenders,
    water,
    ways,
    workshop,
)
from . import notebook as journal
from .decisions import Ask, Question, decide

MATERIAL = {
    "collect",
    "claim",
    "carry",
    "fetch",
    "provide",
    "feed",
    "pack",
    "redeem",
    "swap",
    "drink",
    "conserve",
    "prospect",
    "build",
    "work",
    "repair",
    "salvage",
    "experiment",
    "buy",
    "sell",
    "give",
    "aid",
    "barter",
    "lend",
    "repay",
    "store",
    "retrieve",
    "hire",
    "ship",
    "order",
    "purchase",
    "ration",
    "eat",
    "teach",
    "study",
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
        p = w.admit(
            Person(
                name=n,
                town=t,
                home=f"{n}'s lodging",
                site=w.services[t]["landing"],
                goal="Find a place to live",
                traits={k: 50 for k in next(iter(w.people.values())).traits},
            )
        )
        kin.enroll(w, n)
        housing.register(w, n, t, p.home)
        endow(w, n, 18, {"food": 6})
    else:
        n = actor
    w.player = n
    w.trail = []
    w.watches = []
    w.orders = []
    w.replies = {}
    w.suggestion = ""
    w.routines = False
    w.provisions = False
    w.waiting = 0
    w.waiting_watch = ""
    w.player_notices.clear()
    w.warned_intake = -1
    w.until_watch = ""
    clock._situation(w)
    w.emit(
        n,
        "arrival" if visitor else "viewpoint",
        f"You {'arrive in' if visitor else 'take up your life in'} {w.people[n].town} as {n}.",
    )


def nearby(w: World) -> list[str]:
    n = w.player
    return [k for k in w.living() if together(w, n, k)] if witness(w, n) else []


def listeners(w: World) -> list[str]:
    """A person can be visible but too busy to stop and talk."""
    if w.player in w.tasks or w.player in w.civic.imprisoned:
        return []
    return [k for k in w.living() if free_listener(w, w.player, k)]


def _deprivation(p: Person) -> str:
    return f"{p.hunger} meal{'s' if p.hunger != 1 else ''} and {p.thirst} drink{'s' if p.thirst != 1 else ''}"


def scene(w: World) -> str:
    n = w.player
    p = w.people[n]
    if w.ended:
        return "Your story is closed. Its history remains."
    if not p.alive:
        return "You have died. End this story, return to an earlier day or continue in another life."
    if p.away:
        if w.blocked.get("outside", 0) > w.day:
            return "You are beyond the region. The way back is closed."
        due = f" Your expected return is {timestamp(p.return_at)}." if p.return_at else ""
        return "You are beyond the region." + due + " You can return early."
    if n in w.travel:
        crossing = w.travel[n]
        note = f"You're on the road to {crossing.destination}. You expect to arrive at {timestamp(crossing.due)}."
        if stop := crossing.stopover:
            activity = "eating a packed portion" if stop.verb == "eat" else "drinking from your jar"
            note += f" You are {activity} until {timestamp(stop.due)}. Use ‘cancel’ to skip the rest of this stop."
        return note
    if asleep(w, n):
        return f"You are midway through a rest, asleep until {timestamp(w.tasks[n].due)}. Interrupt to wake up and finish later, or cancel."
    if walking(w, n):
        trip = w.tasks[n]
        return f"You are on the way from {trip.origin} to {trip.item}. You expect to arrive at {timestamp(trip.due)}."
    line = (
        "The roofs run down to the harbor."
        if p.town == w.towns[0]
        else "Above the market roofs, the road winds toward the keep."
    )
    text = f"{line} You are at the {p.site} in {p.town}. The weather is {w.weather[p.town]}."
    if (
        (inn := ways.inn(w, p.town))
        and p.site == w.economy.homes[inn].site
        and (roof := w.economy.assets.get(inn + " roof"))
    ):
        text += (
            " The roof is leaking. The spare rooms are closed."
            if not accommodation.dry(w, inn)
            else " A temporary cover keeps the rain out."
            if not roof.condition
            else " The roof keeps the rain out."
        )
    from . import making

    if note := stays.status(w, n):
        text += " " + note
    if marks := making.see(w, n):
        text += " " + marks[-1]
    if n in w.tasks and w.tasks[n].verb != "confrontation":
        task = w.tasks[n]
        if task.verb == "attend":
            text += f" You are with {task.target} until {timestamp(task.due)}. Cancel to leave the appointment."
        else:
            text += f" You are midway through {task.verb}."
    if n in w.suspended:
        text += " You have work left unfinished."
    if (fight := w.civic.army) and politics.in_reach(w, n, fight):
        text += f" The next exchange is due at {timestamp(fight.due)}."
        if fight.striker == n:
            text += " Your attack is pending. You can wait, defend or withdraw."
    if p.hunger or p.thirst:
        text += f" You have missed {_deprivation(p)}."
    if p.health < 45:
        text += " You are badly hurt."
    if w.stopping:
        text += " " + w.stop_reason
    elif n not in w.tasks:
        outstanding = notebook(w)
        notices = (
            outstanding["Local conditions"]
            + outstanding["Open requests"]
            + outstanding["Local hearings"]
        )
        if notices:
            text += " " + notices[0]
    if n in w.civic.imprisoned:
        text += " You are in custody."
    return text


def claims(w: World, n: str) -> list[str]:
    return [k for k in w.people[n].inheritances if kin.can_contest(w, n, k)]


def _market(w: World, n: str) -> list[str]:
    p = w.people[n]
    if not p.alive or p.away or n in w.travel:
        return []
    town = p.town
    if not notices.market_board(w, n):
        return [directions.stalls(w, n, "for market notices")]
    m = w.economy.markets[town]
    delegate = m.delegate
    state = "active" if freight.active(w, town) else "suspended" if m.suspended else "paused"
    notes = [
        f"{timestamp(w.at)} · {town}. Routine market trade is {state}. "
        + (f"{delegate} holds the mandate." if delegate else "The office is vacant.")
    ]
    if posting := tenders.current(w, town):
        notes.append(
            f"The posting expires at {timestamp(posting.expires)}. " + tenders.describe(posting)
        )
    if at_service(w, n, "market"):
        notes.extend(
            f"From the road, sent {timestamp(note.sent)}, expires {timestamp(note.expires)}. "
            + tenders.describe(note)
            for note in tenders.known(w, town)
        )
    until = w.civic.service.get("expiry grain " + town)
    if until:
        notes.append(f"A separate grain order runs through day {until} since founding.")
    if n == delegate and freight.authorized(w, town) == n:
        notes.extend(bargains.register(w, town))
        grain = freight.assess(w, town + " market", "grain", observer=n)
        if grain.pending:
            notes.append(grain.describe(w.at, "grain"))
        trade = (
            "‘reserve suspend’ pauses new trade."
            if state == "active"
            else "‘reserve trade’ authorizes routine purchases and sales every four days, with one hour at the landing per 36 units."
        )
        order = (
            "‘reserve cancel’ stops new grain purchases."
            if until
            else "‘reserve grain’ authorizes up to 30 daily purchases from the market purse. Leave one hour at the landing per 36 units."
        )
        notes.append("Use ‘read sales’ to review the last 32 individual sales slips here.")
        if not at_service(w, n, "landing"):
            notes.append(
                "Both orders authorize trips to check the books here, carry goods to the landing and return. Travel takes additional time."
            )
        amount = w.economy.stock[town + " market"]["grain"]
        notes.append(
            f"You manage {amount} grain against a reserve target of {freight.grain_target(w, town)}. {trade} {order} Use ‘reserve share’ to offer up to one meal in eight to people unable to pay, or ‘reserve hold’ to stop."
        )
    if n in offices.eligible(w, town):
        if n == w.civic.leaders[town]:
            notes.append("As chair you can try ‘purchase grain’ from public funds.")
        if not any(o.person == n for o in w.civic.hearings):
            notes.append(
                "Request a hearing with ‘petition grain’, ‘petition accounts’ or ‘petition delegate NAME’. Others may oppose you."
            )
    if capable_adult(w, town, n) and at_service(w, n, "landing"):
        units = min(10, freight.private_space(w, town))
        if freight.closed(w, "outside", "grain"):
            return [*notes, "The outside grain route is closed."]
        if not units:
            return [
                *notes,
                "The freight route is full for this departure. Check again when loading will finish on a later day.",
            ]
        cost = freight.import_price("grain", units) + w.civic.toll.get(town, 0)
        days = w.economy.land[town].travel_days
        notes.append(
            f"Space for up to {freight.private_space(w, town)} units. ‘order {units} grain’ takes an hour and costs {cost} of your own coins. Allow at least {days} days. Supply and passage are uncertain."
        )
    return notes


def _deliveries(w: World, n: str) -> list[str]:
    p = w.people[n]
    reports = [
        f"Reported at {q.deposit.site} in {q.deposit.town} for {q.deposit.owner} — "
        + (f"{q.amount} {q.item}" if q.item != "property" else "property")
        + ". Use ‘collect’ there."
        for q in p.pickups.values()
        if custody.claimant(w, q.deposit) == n
    ]
    expected = [
        f"{lot.units} {lot.item} expected {timestamp(lot.due)} via {lot.route}."
        if lot.due is not None
        else f"{lot.units} {lot.item} dispatched. No arrival date reported."
        for lot in freight.outstanding(w, n)
    ]
    return [*expected, *reports, *attendance.announced(w, n)]


def instruction(t: Task) -> str:
    quantity = str(t.units) if t.units > 1 or t.in_return else ""
    terms = ""
    if terms_in_return := t.in_return:
        terms = f"for {terms_in_return.units or 'the quoted amount of'} {terms_in_return.item} with"
    return (
        " ".join(filter(None, (t.verb, quantity, t.item, terms, t.target))) + " · " + timestamp(t.due)
    )


def _relief(w: World, n: str) -> list[str]:
    town = w.people[n].town
    notes = []
    if at_service(w, n, "council") and n == mandates.signer(w, town, True):
        notes.append(
            "With a deputy here, use ‘reserve AMOUNT relief for NAME’ to allow spending on meals at the stalls until midnight. Use ‘reserve freeze relief’ to withdraw it."
        )
        if terms := mandates.meal_budget(w, town):
            notes.append(f"You authorized {terms.agent} to spend up to {terms.limit} coins today.")
    if at_service(w, n, "market"):
        notes.append(
            "Short of food? Ask for a share with ‘claim 1 food’. Eat it separately with ‘eat 1’."
        )
    return notes


def notebook(w: World) -> dict[str, list[str]]:
    n = w.player
    p = w.people[n]
    from . import making

    return {
        "Handmade objects": [
            f"{x.design.name} · made by {x.maker} from {', '.join(x.design.inputs())}. "
            + f"Condition {x.condition}."
            for x in making.carried(w, n)
        ],
        "My methods": [
            w.workshop.pieces[src].design.describe() for src in w.workshop.learned.get(n, {}).values()
        ],
        "Local marks": making.see(w, n),
        "Meal relief": _relief(w, n),
        "Belongings": [f"{p.coins} coins", *(f"{q} {k}" for k, q in sorted(p.inventory.items()) if q)],
        "Local routes": directions.describe(w, n),
        "My household": [
            p.home,
            *([f"Earlier home · {p.former_home} in {p.former_town}"] if p.former_home else []),
            *lodging.address_book(w, n),
            *lodging.notes(w, n),
            *(f"Parent · {k}" for k in p.parents),
            *(f"Child · {k}" for k in p.known_children),
            *([f"Partner · {p.known_partner}"] if p.known_partner else []),
        ],
        "Local conditions": [f"{timestamp(w.at)} · {text}" for text in clock.outlook(w).values()],
        "Eating and drinking": [
            *(
                [line for line in (intake.report(w, n), intake.reminder(w, n)) if line]
                if p.alive and not p.away and n not in w.travel
                else []
            ),
            *(intake.freshness(w, n) if p.alive else []),
        ],
        "Water": [economy.water_view(w, n)] if p.alive else [],
        "Market notices": _market(w, n),
        "Shifts requested": livelihoods.postings(w, n),
        "Expected deliveries": _deliveries(w, n),
        "Letters": [
            f"{timestamp(m.at)} · {m.text}"
            + (
                f" · Use ‘reply to {m.other}, your message’ to answer this letter."
                if p.awaiting.get(m.other) == m.event
                else ""
            )
            for m in p.mailbox
        ],
        "Trades I know about": [
            *(f"At home I knew {k} for {skill}." for k, skill in p.household_trades.items()),
            *(
                f"{timestamp(view.at)} · {view.text}"
                for group in p.examples.values()
                for view in group.values()
            ),
        ],
        "Work experience": [
            f"{skill} · {a.count} shifts, {a.hours} hours. Last on {timestamp(a.last_at)}."
            for skill, a in p.practice.items()
        ],
        "Dependents": [
            f"{timestamp(report.at)} · {c.ward} needed {c.need} portions. "
            + (
                f"Ate {report.consumed}, missed {report.missing}."
                if report.source == c.settled
                else f"Received {report.received}. Ate {report.consumed} so far."
            )
            for c in w.care_plans.values()
            if c.carer == n and (report := c.report)
        ],
        "Open requests": [
            f"{timestamp(a.learned_at)} · Last I heard, {a.person} needed {a.description()} by {timestamp(a.due)}."
            for a in p.requests.values()
            if a.pending(w.at)
        ],
        "Local hearings": [
            f"{o.person} seeks a hearing about {o.subject} at {timestamp(o.due)}."
            for o in w.civic.hearings
            if o.town == p.town and notices.hearing_known(w, n, o) and not p.away and n not in w.travel
        ],
        "Accounts in dispute": [
            f"{b.subject} · {b.issue}. Conflicting accounts from "
            + ", ".join(dict.fromkeys(e.author for e in [*b.sources(), *p.competing(b)]))
            + "."
            for b in p.beliefs.values()
            if b.status == "contested"
        ],
        "Accounts I have given": [
            r.statement
            + (" I invented that account." if r.invented else "")
            + (" I withdrew it." if r.withdrawn else "")
            for r in list(p.assertions.values())[-8:]
        ],
        "What I have heard": accounts_heard(p),
        "Commitments": [entry.reminder() for entry in open_business(p, w.at)]
        + [f"I owe {v} coins to {k}" for k, v in p.known_debts.items()]
        + households.lease_terms(w, n),
        "Skills": [f"{k} · {v}" for k, v in p.skills.items()],
        "Memories": ([f"My recollection · {p.background}"] if p.background else [])
        + [p.record[src].body() for src in sorted(p.record)]
        + [m.text for m in p.milestones[-8:]],
        "What comes to mind": [
            f"{dated(p, w.at, m)} · {m.site or m.place} · {m.text}"
            for m in recall(p, w.at, context=situation(w, n), limit=4)
            if m.text and not any(secret.casefold() in m.text.casefold() for secret in p.protected)
        ],
        "Records": list(p.readings.values()),
        "Personal aims": [p.goal],
        "Staffing": shift_requests.entries(w, n)
        + [post.terms for post in staffing.notices(w, n)]
        + [
            dated(p, w.at, m) + " · " + m.text
            for m in p.memories
            if m.occurrence in {"application", "application read", "application withdrawn"}
        ]
        + [
            f"{a.applicant} applied for {a.role}. The papers expire at {timestamp(a.expiry)}."
            for a in w.civic.applications.values()
            if a.applicant == n or a.known(n) and hiring_desk.here(w, n, a)
        ],
        "Inheritance claims": [
            f"You can contest {k}’s estate before {timestamp((w.society.probate[k].at + 31) * DAY)}."
            for k in claims(w, n)
        ]
        + (
            ["Property is waiting for you here. Use ‘collect’ to take a load."]
            if custody.ready(w, n)
            else []
        ),
        "Watches": w.watches,
        "Instructions": [
            (
                "Daily routines authorized"
                if w.routines
                else "Meals and water authorized. I choose my own work."
                if w.provisions
                else "I choose my own meals, water and work."
            ),
            *[
                f"{payer} hiring {'closed' if h.revoked or h.expires <= w.day else 'open'} until {timestamp(h.expires * DAY)}. {h.committed} of {h.limit} coins promised."
                for payer, h in w.economy.hiring.items()
                if h.author == n
            ],
            *(instruction(t) for t in w.orders),
        ],
    }


def suggestions(w: World) -> list[str]:
    n = w.player
    p = w.people[n]
    if p.away and n not in w.tasks:
        return (["resume", "cancel"] if n in w.suspended else []) + (
            ["return"] if w.blocked.get("outside", 0) <= w.day else []
        )
    if n in w.travel:
        return ["turn back"] if w.travel[n].destination != p.town else []
    if n in w.tasks and w.tasks[n].verb != "confrontation":
        return ["cancel"] if w.tasks[n].verb == "attend" else ["interrupt", "cancel"]
    if w.civic.army and politics.in_reach(w, n, w.civic.army):
        if n not in w.civic.army.party + w.civic.army.defenders:
            return ["parley", "enlist" if p.town == w.civic.army.town else "defend"]
        return ["parley", "defend", "flee"]
    out = lodging.options(w, n)
    if n in w.suspended:
        out.extend(["resume", "cancel"])
    out.extend(shift_requests.actions(w, n))
    if (filed := w.civic.applications.get(n)) and hiring_desk.here(w, n, filed):
        out.append("withdrawal")
    for form in w.civic.applications.values():
        if hiring_desk.answerable(w, n, form):
            out.extend(["appoint " + form.applicant, "reject " + form.applicant])
    for post in staffing.board(w, n):
        out.append("apply " + post.name)
    for post in w.civic.posts:
        if n in post.members and post.town == p.town and at_service(w, n, post.office):
            out.append("quit " + post.name)
    if custody.ready(w, n):
        out.append("collect")
    from .carriage import pickup_cart

    if pickup_cart(w, n)[1]:
        out.append("take cart")
    if n in w.economy.loads:
        out.append("deliver load")
    out.extend("contest " + k for k in claims(w, n))
    for c in w.care_plans.values():
        if (
            c.carer == n
            and c.report
            and access.active(w, c.ward) is c
            and c.short
            and access.contact(w, c)
        ):
            out.append(f"provide {c.short} food {c.ward}")
            if escort := intake.escort(w, n, c.ward):
                out.append(escort)
    from . import meals, needs

    for k in nearby(w):
        if needs.assisted(w, k) and (qty := rations.remaining(w, k)):
            out.append(f"feed {qty} food {k}")
    if p.labor and (short := rations.need(w, n)):
        if (
            at_service(w, n, "market")
            and w.economy.owed(p.town + " market", n) >= w.economy.markets[p.town].prices["food"]
        ):
            out.append(f"redeem {short} food")
        if meals.offer(w, n, n, short):
            out.append(f"pack {short} food")
    for request in p.requests.values():
        out.extend(delivery_orders.suggestions(w, n, request))
    for entry in open_business(p, w.at):
        other = entry.meeting.other
        if not entry.agreed:
            if n != entry.meeting.source and free_listener(w, n, other):
                out.extend(["accept " + other, "decline " + other])
        elif entry.expects_action(n):
            if entry.terms.kind == "pledge" and free_listener(w, n, other):
                out.append("fulfill " + other)
            if entry.terms.kind == "project" and (p.town, p.site) == (
                entry.meeting.place,
                entry.meeting.site,
            ):
                out.append("contribute " + other)
    out.extend("inspect " + key for key in notices.archives(w, n) if key not in p.known_docs)
    for o in w.civic.hearings:
        if politics.entitled(w, o, n) and w.at <= politics.closing(o):
            out += ["support " + o.person, "oppose " + o.person]
    town = p.town
    merchant = freight.authorized(w, town) == n
    can_ask = n in offices.eligible(w, town) and not any(o.person == n for o in w.civic.hearings)
    if "grain" in clock.outlook(w):
        if not notices.known_order(w, n, "grain"):
            if merchant:
                out.insert(0, "reserve grain")
            elif can_ask:
                out.append("petition grain")
        room = min(10, freight.private_space(w, town))
        if (
            room
            and p.labor
            and capable_adult(w, town, n)
            and at_service(w, n, "landing")
            and not freight.closed(w, "outside", "grain")
            and p.coins >= freight.import_price("grain", room) + w.civic.toll.get(town, 0)
        ):
            out.append(f"order {room} grain")
    if merchant and not freight.active(w, town):
        out.append("reserve trade")
    spring = w.economy.land[town].resources["water"]
    low_water = at_service(w, n, "water") and spring.stock < spring.limit // 4
    if low_water and not notices.known_order(w, n, "water"):
        if w.civic.leaders[town] == n and n in offices.eligible(w, town):
            out.append("reserve water")
        elif can_ask:
            out.append("petition water")
    if p.thirst or low_water:
        out.extend(economy.water_options(w, n))
    if p.hunger:
        out.append("eat" if p.inventory.get("food", 0) else "buy 1 food")
    for skill in p.skills:
        if workshop.trial_batch(w, n, skill):
            out.append("experiment " + skill)
            break
    if nearby(w):
        out.append("visit " + nearby(w)[0])
    out.extend(["work gather", *(f"travel {t}" for t in w.towns if t != p.town), "rest 1"])
    return list(dict.fromkeys(out))


def inquiry(w: World, text: str) -> str:
    lower = text.casefold()
    p = w.people[w.player]
    if "changed" in lower or "warning" in lower or "situation" in lower:
        return " ".join(notebook(w)["Local conditions"]) or "No current warning has reached you."
    if "who" in lower and ("here" in lower or "near" in lower):
        return ", ".join(nearby(w)) or "You see nobody close enough to speak to."
    if "relief" in lower:
        return " ".join(_relief(w, p.name)) or "Ask about meals at the market."
    if "pantry" in lower or "household store" in lower:
        amount = households.pantry_food(w, p.name)
        if amount is None:
            return "You cannot inspect a shared pantry here."
        table = " You may still ask to eat here with ‘eat 1’ if there is a share at the table."
        if not amount:
            return "No portions are available to take from the pantry." + table
        quantity = "one portion" if amount == 1 else f"{amount} portions"
        return f"You may take {quantity} from the pantry. Allow an hour to collect food." + table
    if re.search(r"\b(?:letters?|post|mail|postage)\b", lower):
        return (
            " ".join(notebook(w)["Letters"][-3:])
            or "No correspondence yet. Write to a contact with ‘write NAME, your message’. Allow one hour and a coin for postage."
        )
    if "aim" in lower or "plan" in lower:
        return p.goal
    if any(term in lower for term in ("delivery", "deliveries", "shipment", "cargo")):
        return " ".join(_deliveries(w, p.name)) or "You have no known deliveries due."
    if "barter" in lower:
        return (
            "Meet the person with the goods. Allow five minutes. Use ‘barter AMOUNT GOODS for AMOUNT GOODS with PERSON’. "
            "Leave out the second amount to use a rate one of you has seen."
        )
    if "price" not in lower and any(
        term in lower for term in ("grain", "trade", "mandate", "delegate")
    ):
        notices = _market(w, p.name)
        if not notices:
            raise Invalid("You cannot inspect the grain stores from here.")
        return " ".join([clock.outlook(w).get("grain", ""), *notices]).strip()
    if any(topic in lower for topic in ("health", "hunger", "sleep", "fatigue", "eaten", "drunk")):
        return (
            f"You have missed {_deprivation(p)}. Your health is {p.health} out of 100. You have {p.labor} hours of work left today. "
            + " ".join(
                filter(
                    None,
                    [
                        intake.report(w, p.name),
                        intake.reminder(w, p.name),
                        recovery.describe(w, p.name),
                    ],
                )
            )
        )
    if "market" in lower or "price" in lower:
        if p.away or p.name in w.travel:
            raise Invalid("You cannot see the stalls.")
        if not (board := prices.known(w, p.name)):
            return directions.stalls(w, p.name, "for posted prices")
        lines = ", ".join(f"{k} costs {v} (sell for {board.bids[k]})" for k, v in board.prices.items())
        posting = f"at {board.site} · {timestamp(board.at)}. {lines}"
        if board.empty:
            posting += ". Sold out when observed — " + ", ".join(board.empty) + "."
        if at_service(w, p.name, "market"):
            return f"Current prices {posting}"
        advice = directions.stalls(w, p.name, "to check current prices")
        return f"{advice} Last seen {posting}"
    if "water" in lower or "spring" in lower or "thirst" in lower:
        info = economy.water_view(w, w.player) + " " + intake.report(w, p.name)
        if not at_service(w, p.name, "water"):
            site = directions.guidance(w, p.name, "water")
            return info + (f" Check supplies at {site}." if site else "")
        spring = w.economy.land[p.town].resources["water"]
        rule = "Drinking water takes priority." if water.priority(w, p.town) else "Work draws first."
        if not water.priority(w, p.town) and p.name in offices.eligible(w, p.town):
            if w.civic.leaders[p.town] == p.name:
                rule += " As chair you can try ‘reserve water’."
            elif not any(o.person == p.name for o in w.civic.hearings):
                rule += " You can seek a hearing with ‘petition water’."
        expiry = w.economy.water_until.get(p.town)
        if expiry and expiry > w.day:
            rule += f" Priority expires at {timestamp(expiry * DAY)}."
        options = ", ".join(economy.water_options(w, p.name))
        return f"The spring holds {spring.stock} of {spring.limit} measures. {rule} {info}" + (
            f" You can try {options}." if options else ""
        )
    if "clothes" in lower or "clothing" in lower:
        return f"Your clothes are at {p.clothing.condition}/{p.clothing.original}. You can repair clothes with one cloth and two hours. Worn clothes leave you exposed in frost."
    if any(word in lower for word in ("rooms", "bed", "overnight", "lodging")):
        return stays.notices(w, p.name)
    if "roof" in lower or "shelter" in lower:
        roof = w.economy.assets.get(p.home + " roof")
        if not roof or not witness(w, p.name) or not at_home(w, p.name):
            return "You cannot inspect your roof here."
        return f"The roof at {p.home} is at {roof.condition}/{roof.original}. To repair it use ‘repair roof’ with one board or two wood."
    if "tool" in lower:
        return (
            ", ".join(
                f"{k} ({a.condition}/{a.original})"
                for k, a in w.economy.assets.items()
                if a.owner == w.player and tool_here(w, p.name, a)
            )
            or "You see no tools of your own here."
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
            elif text in {"until free", "until finished"}:
                if w.player not in w.tasks:
                    raise Invalid("You have no work in progress.")
                when = w.tasks[w.player].due
            elif text in {"until morning", "until noon", "until midnight"}:
                when = (
                    w.day * DAY + {"until morning": 7, "until noon": 12, "until midnight": 0}[text] * H
                )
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


TRAVEL_FOR = re.compile(r"(?:i (?:try to |want to )?)?travel for (.+)", re.I | re.S)


PERSONAL_NOTE = re.compile(r"(?:i (?:try to |want to )?)?record\s+(.+)", re.I | re.S)


def _action_parts(w: World, text: str, listener: str) -> list[str]:
    """Delimit successive activities only outside a person's own written words."""
    trip = TRAVEL_FOR.fullmatch(text)
    body = trip[1].strip() if trip else text
    if (
        conversation.MESSAGE.fullmatch(body)
        or PERSONAL_NOTE.fullmatch(body)
        or correspondence.parse_letter(w, body, listener)
    ):
        return [text]
    parts = re.split(r"\s+(?:and )?then\s+", text, flags=re.I)
    if len(parts) > 3:
        raise Invalid("Choose at most three consecutive actions.")
    return [part.rstrip(",.") for part in parts]


def parse(w: World, text: str, listener: str, ask: Ask, *, interpret: bool = True) -> Task:
    n = w.player
    p = w.people[n]
    if trip := TRAVEL_FOR.fullmatch(text.strip()):
        intent = trip[1].strip()
        if not intent or TRAVEL_FOR.fullmatch(intent):
            raise Invalid("Choose a single activity to travel for.")
        job = parse(w, intent, listener, ask, interpret=False)
        if job.delivery or job.verb in {"move", "travel", "clarify"}:
            raise Invalid("Choose the intended activity.")
        job.travel_to = True
        return job
    if words := conversation.parse(w, text, listener):
        return words
    if message := correspondence.parse_letter(w, text, listener):
        return message
    if copy := re.fullmatch(r"copy last encounter with (.+?)\.?", text.strip(), re.I):
        return journal.excerpt(w, n, copy[1])
    if note := PERSONAL_NOTE.fullmatch(text.strip()):
        return Task(actor=n, verb="record", item=note[1])
    text = text.strip().strip(".")
    low = re.sub(r"^i (?:try to |want to )?", "", text.casefold())
    low = low.replace("’s ", " ").replace("'s ", " ")
    if proposal := shift_requests.parse(w, n, low):
        return proposal
    if statement := statements.parse(w, low, listener):
        return statement
    if stay := stays.parse(w, n, low):
        return stay
    if quotation := bargains.parse(w, n, low):
        return quotation
    if low in {"yes, try that", "try that", "confirm method"}:
        if not interpret or not w.suggestion:
            raise Invalid("No proposed method is waiting.")
        return parse(w, w.suggestion, listener, ask, interpret=False)
    if low == "take cart":
        from .carriage import BORROW

        return Task(actor=n, verb=BORROW)
    if low == "deliver load" or low == "return supplies":
        from .carriage import RETURN

        return Task(actor=n, verb=RETURN)
    if delivery := delivery_orders.parse(w, n, low):
        return delivery
    if authorization := re.fullmatch(r"reserve (\d+) relief for (.+)", low):
        agent = next((k for k in nearby(w) if k.casefold() == authorization[2]), "")
        if not agent or not 1 <= int(authorization[1]) <= 10000:
            raise Invalid("Name a present person and a positive relief budget.")
        return Task(actor=n, verb="reserve", item="relief", target=agent, units=int(authorization[1]))
    if journey := ways.parse(w, low):
        return journey
    tools = [k for k, a in w.economy.assets.items() if tool_here(w, n, a)]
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
    from . import making

    if proposed_task := making.parse(w, low, listener):
        return proposed_task
    if low.startswith("repair ") and low.endswith(" with market supplies"):
        job = parse(w, low.removesuffix(" with market supplies"), listener, ask, interpret=False)
        if not workshop.handles(job) or job.verb != "repair":
            raise Invalid("Identify the equipment to repair.")
        job.materials = "market"
        return job
    if low == "repair road":
        return Task(actor=n, verb="repair road")
    head, _, tail = low.partition(" ")
    mapped = WORDS.get(head, head)
    if " " in mapped:
        mapped, tail = mapped.split(" ", 1)
    if mapped not in {
        "care",
        "supervise",
        "volunteer",
        "delay",
        "explain",
        "request",
        "refuse",
        "answer",
    } | MATERIAL | social.VERBS | residence.VERBS | politics.VERBS | staffing.VERBS | {
        "move",
        "rest",
        "travel",
    }:
        if not w.local or not interpret:
            raise Invalid(
                "Please describe the intended work, recipient or destination more specifically."
            )
        from ..domain.making import FINISHES, PROCESSES

        prompt = Question(
            role="interpret",
            actor=n,
            seed=w.seed,
            goal=text,
            options=["clarify", "propose"],
            facts=[
                f"At {p.site} in {p.town}. Places: {', '.join(directions.known_sites(w, n))}.",
                "People within reach: " + ", ".join(nearby(w)),
                "Small object: PROCESS a NAME from MATERIAL and optionally FINISH it with MATERIAL.",
                *[f"{op} from {' or '.join(profile.materials)}" for op, profile in PROCESSES.items()],
                "Finishes: " + ", ".join(op + " with " + args[0] for op, args in FINISHES.items()),
                "Other methods: walk to PLACE, request passage to PLACE, mark SHAPE in dust, visit PERSON, ask to repair the inn roof, repair roof, buy GOOD, rest HOURS.",
                "work TASK for " + ", ".join(sorted(production.TASKS)) + ".",
                "On hand: " + ", ".join(k for k, v in p.inventory.items() if v),
            ],
        )
        reply = decide(w, ask, prompt)
        phrase = reply.words.strip().casefold()
        if (
            reply.choice == 2
            and re.fullmatch(r"[a-z][a-z0-9 '-]{1,159}", phrase)
            and " then " not in phrase
        ):
            try:
                candidate = parse(w, phrase, listener, ask, interpret=False)
                if (
                    candidate.verb
                    in {
                        "make",
                        "move",
                        "request passage",
                        "mark",
                        "visit",
                        "request repairs",
                        "repair",
                        "buy",
                        "rest",
                        "work",
                    }
                    and (
                        not candidate.target
                        or candidate.target.casefold() in low
                        or candidate.verb in {"mark", "repair"}
                    )
                    and (not candidate.design or candidate.design.name in low)
                    and (candidate.verb != "work" or candidate.item in production.TASKS)
                ):
                    return Task(actor=n, verb="clarify", item=phrase)
            except Invalid:
                pass
        return Task(actor=n, verb="clarify")
    tail = re.sub(r"^(to |for |at |the )+", "", tail.strip())
    names = {k.lower(): k for k in [*w.people, *w.towns, *w.ways[p.town], *tools, *w.economy.homes]}
    if mapped == "inspect":
        names.update({key.lower(): key for key in notices.archives(w, n)})
    units = 10 if mapped == "order" and tail == "grain" else 1
    count = re.match(r"(\d+)\b", tail) if mapped == "barter" else re.search(r"\b(\d+)\b", tail)
    if count:
        units = int(count[1])
        if not 1 <= units <= 10000:
            raise Invalid("Use a positive quantity.")
        tail = (tail[: count.start()] + tail[count.end() :]).strip()
    if mapped == "move":
        if names.get(tail) in w.towns:
            mapped = "travel"
        elif names.get(tail) in w.people:
            mapped = "relocate"
    target = listener
    if mapped == "carry" and tail.endswith(" home"):
        target = "home"
        tail = tail.removesuffix(" home")
    if mapped == "ship" and tail.endswith(" outside"):
        target = "outside"
        tail = tail.removesuffix(" outside")
    if (
        mapped == "repair" and tail.startswith("clothes")
    ) or mapped in social.VERBS | residence.MOVES | {
        "care",
        "supervise",
        "carry",
        "fetch",
        "provide",
        "feed",
        "pack",
        "redeem",
        "appoint",
        "reject",
        "explain",
        "delay",
        "petition",
        "relocate",
        "host",
        "shelter",
        "evacuate",
        "send",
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
        "aid",
        "hire",
        "barter",
        "repay",
        "lend",
        "teach",
        "study",
    }:
        # Bind the longest full recipient name, including people born generations later.
        recipients = sorted([*w.people, *w.towns], key=len, reverse=True)
        for end in (True, False):
            found = next(
                (
                    name
                    for name in recipients
                    if tail == name.casefold()
                    or (
                        tail.endswith(" " + name.casefold())
                        if end
                        else tail.startswith(name.casefold() + " ")
                    )
                ),
                None,
            )
            if found:
                if target and found != target:
                    raise Invalid("Please clarify the intended person.")
                target = found
                tail = (
                    (tail[: -len(found)] if end else tail[len(found) :])
                    .strip()
                    .removesuffix(" to")
                    .strip()
                )
                break
    if mapped == "barter":
        offer, _, wanted = tail.removesuffix(" with").partition(" for ")
        match = re.fullmatch(r"(?:(\d+) )?([a-z][a-z -]*)", wanted)
        if not offer or not match or not target or match[1] and not 1 <= int(match[1]) <= 10000:
            raise Invalid("Name both goods and the person you want to trade with.")
        tender = Tender(item=match[2], units=int(match[1]) if match[1] else None)
        return Task(actor=n, verb=mapped, units=units, item=offer, target=target, in_return=tender)
    if mapped == "decline" and tail == "lodging":
        return Task(actor=n, verb="host", item="decline", target=target)
    if mapped == "send" and target and tail == "home":
        return Task(actor=n, verb="send", item=target, target=n)
    if mapped == "salvage" and " for " in tail:
        tail, key = tail.split(" for ", 1)
        if key not in names:
            raise Invalid("Choose the tool to patch.")
        target = names[key]
    item = (
        tail
        if mapped not in {"move", "travel", "relocate"} and tail in w.economy.markets[p.town].prices
        else names.get(tail, tail)
    )
    if mapped == "move" and item not in w.ways[p.town]:
        raise Invalid("Choose a known place.")
    task = Task(actor=n, verb=mapped, item=item, target=target, units=units)
    if mapped == "work" and (mode := tail.partition(" ")[0]) in {"private", "paid", "voluntary"}:
        if mode == "private":
            task.work_for = "private"
        elif mode == "paid":
            task.work_for = "paid"
        else:
            task.work_for = "voluntary"
        task.item = tail.partition(" ")[2].strip()
    if mapped in {"fulfill", "contribute"} and (bid := relationships.find(w, n, target)):
        if mapped == "fulfill" and count and not item:
            task.item = bid.item
    return task


def follow_route(w: World, n: str, ask: Ask) -> None:
    while n in w.journeys and not w.stopping and w.people[n].alive:
        task = w.tasks.get(n) or w.travel.get(n)
        if not task or task.journey != w.journeys[n].source:
            break
        clock.advance(w, task.due, ask)


def start(w: World, t: Task, ask: Ask) -> None:
    n = w.player
    w.suggestion = ""
    if t.verb == "clarify":
        w.suggestion = t.item
        w.emit(
            n,
            "clarification",
            f"Do you mean ‘{t.item}’? Enter ‘try that’ to proceed."
            if t.item
            else "What materials, method or person do you have in mind.",
        )
        return
    if (n in w.tasks and not activities.responding(w, t)) or n in w.travel:
        raise Invalid("Interrupt your current activity first.")
    clock.begin(w, t, ask=ask)
    if n in w.journeys and t.cause == w.journeys[n].source:
        follow_route(w, n, ask)
    elif t.verb == "study" and n in w.tasks and w.tasks[n].verb == "attend":
        clock.advance(w, w.tasks[n].due, ask)
    elif t.verb == "strike" and w.civic.army:
        clock.advance(w, w.civic.army.due, ask)
    elif t.due > w.at:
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
    if low not in {"yes, try that", "try that", "confirm method"} and cmd.kind != "inquiry":
        w.suggestion = ""
    if cmd.kind == "inquiry":
        w.emit(n, "inquiry", inquiry(w, text))
    elif cmd.kind == "direction":
        if low.startswith("i intend to "):
            p.goal = text[12:]
        elif low == "i concede":
            clock.begin(w, Task(actor=n, verb="yield"))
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
        if low in {
            "authorize routines",
            "revoke routines",
            "authorize meals and water",
            "revoke meals and water",
        }:
            w.routines = low == "authorize routines"
            w.provisions = low == "authorize meals and water"
        elif low == "cancel orders":
            w.orders.clear()
        elif low.startswith("in ") and "," in text:
            delay, body = text.split(",", 1)
            order = parse(w, body.strip(), cmd.target, ask)
            clock.schedule(w, order, duration(delay[3:]), text)
        else:
            raise Invalid(
                "Try ‘authorize meals and water’, ‘authorize routines’ or ‘in 3 hours, work hearth’."
            )
        w.emit(n, "instruction", text)
    elif cmd.kind == "say":
        k = cmd.target
        if k not in nearby(w):
            raise Invalid("Choose someone who can hear you.")
        start(
            w,
            Task(
                actor=n,
                verb="speak",
                target=k,
                words=text,
                volume=cmd.volume,
                observed_reply=cmd.observed_reply,
            ),
            ask,
        )
    elif cmd.kind == "action":
        if low == "turn back" and n in w.travel:
            clock.turn_back(w, n)
            if n in w.travel:
                clock.advance(w, w.travel[n].due, ask)
        elif low in {"interrupt", "cancel"}:
            if n in w.tasks and w.tasks[n].verb == "confrontation":
                raise Invalid("Withdraw, yield or flee to leave the confrontation.")
            occupation.stop(w, n, suspend=low == "interrupt")
        elif low == "resume":
            task = activities.resume(w, n)
            clock.advance(w, task.due, ask)
            if task.journey:
                follow_route(w, n, ask)
        else:
            tasks = [parse(w, part, cmd.target, ask) for part in _action_parts(w, text, cmd.target)]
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
        w.suggestion = ""
        if cmd.kind == "wait":
            w.waiting = 0
            if cmd.text.lower().strip() == "continue":
                w.until_watch = w.waiting_watch
            elif cmd.text.lower().startswith("until ") and cmd.text.lower() not in {
                "until morning",
                "until midnight",
                "until noon",
                "until free",
                "until finished",
            }:
                w.until_watch = _watch(cmd.text)
        clock.advance(w, min(cmd.until, w.at + 30 * DAY), ask)
        if cmd.kind == "wait":
            w.waiting = cmd.until if w.stopping and cmd.until > w.at else 0
            w.waiting_watch = w.until_watch if w.waiting or w.at < cmd.until else ""
        w.until_watch = ""
        return bool(w.stopping or w.at >= cmd.until or w.player and not w.people[w.player].alive)
    command(w, cmd, ask)
    return True
