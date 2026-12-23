"""Rights, public decisions and contests. A position never acts in its own name."""

from __future__ import annotations

from ...mechanics import attempt
from . import freight
from .accounts import consume, endow, transfer
from .state import DAY, Expedition, H, Hearing, Invalid, World, draw

VERBS = {
    "inspect",
    "nominate",
    "petition",
    "support",
    "oppose",
    "challenge",
    "tax",
    "toll",
    "reserve",
    "mint",
    "retire",
    "divert",
    "audit",
    "steal",
    "denounce",
    "arrest",
    "free",
    "threaten",
    "strike",
    "defend",
    "yield",
    "parley",
    "raid",
    "enlist",
    "desert",
    "stand",
    "pursue",
    "withdraw",
    "resist",
    "repair road",
    "flee",
}
GUARDS = {"captain", "guard", "sergeant", "sentry", "quartermaster", "scout", "recruiter"}


def initialize(w: World) -> None:
    c = w.civic
    for town, chair in zip(w.towns, ["Ada", "Hugh"], strict=False):
        c.leaders[town] = chair
        c.mandate[town] = 65
        c.rate[town] = 6
        c.construction[town] = 0
        c.toll[town] = 0
    if "Giles" in w.people:
        plot = w.economy.fields["Giles plot"]
        if plot.strips >= 3:
            plot.strips -= 2
            w.economy.fields["old pasture"] = plot.model_copy(update={"strips": 2, "owner": "Hugh"})
            c.records["pasture"] = (
                "The survey took two strips of Giles's tenancy into the reeve's holding."
            )
            c.custody["pasture"] = "Hugh"
    c.records["lease"] = "The Sea Lark is under Ewan's command. Its crew may nominate a successor."
    c.custody["lease"] = "Ewan"
    for debtor, lender in [("Ewan", "Mira"), ("Harri", "Odo")]:
        if debtor in w.people:
            w.people[debtor].debts[lender] = 15


def local(w: World, town: str) -> list[str]:
    return [n for n in w.living() if w.people[n].town == town and n not in w.travel]


def succession(w: World, n: str, event: int) -> None:
    c = w.civic
    for key, k in c.custody.items():
        if k == n:
            c.custody[key] = w.society.estates.get(n, "")
    for town, chair in c.leaders.items():
        if chair == n:
            c.leaders[town] = ""
            elect(w, town, event)
    w.travel.pop(n, None)
    w.destinations.pop(n, None)
    w.tasks.pop(n, None)
    w.suspended.pop(n, None)
    c.imprisoned.pop(n, None)
    w.appeals.pop(n, None)


def elect(w: World, town: str, source: int) -> None:
    """A local ballot. The player's vote is never inferred."""
    c = w.civic
    residents = [n for n in local(w, town) if w.people[n].age >= 18 and n not in c.imprisoned]
    choices = [n for n in residents if n != w.player]
    if w.player in residents and c.votes.get(w.player, 0):
        choices.append(w.player)
    if not choices:
        return
    counts = dict.fromkeys(choices, 0)
    for n in residents:
        if n == w.player:
            if n in choices:
                counts[n] += 1
            continue

        def score(k: str, n: str = n) -> int:
            p = w.people[k]
            b = w.people[n].bonds.get(k)
            regard = b.trust + b.respect - b.resentment if b else 0
            return (
                regard
                + p.traits.get("diligence", 50) // 4
                + min(25, p.age // 2)
                + int(p.home == w.people[n].home) * 6
            )

        elected = max(choices, key=score)
        counts[elected] += 1
    winner = max(counts, key=counts.__getitem__)
    c.leaders[town] = winner
    c.mandate[town] = min(95, 40 + 50 * counts[winner] // max(1, len(residents)))
    w.emit(
        winner,
        "election",
        f"{winner} takes office with {counts[winner]} votes in {town}.",
        town=town,
        public=True,
        causes=[source],
        changes=counts,
    )
    c.votes.clear()


def nominate(w: World, n: str, candidate: str) -> None:
    """Crew may propose a replacement. Sitting commanders must agree."""
    c = w.civic
    holder = c.custody["lease"]
    p = w.people[n]
    if p.town != w.towns[0] or p.age < 18 or (n != holder and not p.skills.get("fish", 0)):
        raise Invalid("The boat keeper or an experienced local fisher may nominate a successor.")
    if any(o.subject == "lease" for o in c.orders):
        raise Invalid("A nomination is already open.")
    others = [
        k
        for k in local(w, p.town)
        if k != holder
        and w.people[k].age >= 18
        and w.people[k].skills.get("fish", 0) > 0
        and k not in c.imprisoned
    ]
    if not candidate and n == holder and others:
        candidate = max(others, key=lambda k: w.people[k].skills["fish"] + p.reputation.get(k, 0))
    if candidate not in others:
        raise Invalid("Name another experienced local fisher.")
    petition(w, n, "lease", candidate)


def petition(w: World, n: str, subject: str, target: str) -> None:
    town = w.people[n].town
    c = w.civic
    if not c.leaders[town] or any(o.person == n for o in c.orders):
        raise Invalid("There is no vacant hearing for this petition.")
    if subject == "pasture" and (
        "pasture" not in c.records or w.economy.fields["old pasture"].town != town
    ):
        raise Invalid("There is no local survey on file.")
    if subject not in {
        "lease",
        "pasture",
        "relief",
        "water",
        "grain",
        "road",
        "election",
        "levy",
        "complaint",
    }:
        raise Invalid(
            "Name a claim about pasture, relief, water, grain, a road, an election, a levy or a complaint."
        )
    due = w.at + 2 * DAY
    source = w.emit(
        n,
        "petition",
        (
            f"{n} nominates {target} to command the Sea Lark. Speak for or against {n} before the hearing in two days."
            if subject == "lease"
            else f"{n} requests a hearing about {subject} in two days. Residents can speak for or against it."
        ),
        public=True,
        until=due,
        urgent=w.player in {target, c.leaders[town], c.custody.get(subject, "")} and bool(w.player),
    )
    c.orders.append(
        Hearing(
            person=n, respondent=target, town=town, subject=subject, due=due, source=source, support=[n]
        )
    )


def hearing(w: World, o: Hearing) -> None:
    c = w.civic
    t = o.town
    speaker = c.leaders[t]
    c.orders.remove(o)
    if (
        not speaker
        or speaker not in local(w, t)
        or o.person not in local(w, t)
        or speaker in c.imprisoned
    ):
        w.emit(
            o.person,
            "adjourned",
            f"The hearing on {o.subject} lapses without a party.",
            town=t,
            public=True,
            causes=[o.source],
        )
        return
    backing = len(o.support) - len(o.opposition)
    for k in local(w, t):
        p = w.people[k]
        if p.age < 18 or k in o.support + o.opposition or k == w.player:
            continue
        b = p.bonds.get(o.person)
        if b and b.trust + b.gratitude > b.resentment + 5:
            backing += 1
        if b and b.resentment > b.trust + 5:
            backing -= 1
    documented = o.subject in c.records and any(o.subject in w.people[n].known_docs for n in o.support)
    granted = backing >= 2 or documented and backing > 0
    subject = o.subject
    effect = "The petition fails."
    if granted and subject == "pasture" and documented:
        field = w.economy.fields["old pasture"]
        if o.person == "Giles" or w.society.estates.get("Giles") == o.person:
            field.owner = o.person
            effect = f"The disputed strips pass to {o.person}."
    elif subject == "lease":
        holder = c.custody["lease"]
        candidate = o.respondent
        agreed = (
            not holder
            or holder in o.support
            or (
                holder != w.player
                and holder not in o.opposition
                and holder in local(w, t)
                and w.people[holder].age >= 60
                and w.people[holder].reputation.get(candidate, 0) >= 0
            )
        )
        willing = candidate in o.support or (
            candidate != w.player
            and candidate not in o.opposition
            and w.people[candidate].traits.get("risk", 50) >= 35
        )
        if (
            agreed
            and willing
            and backing > 0
            and candidate in local(w, t)
            and candidate not in c.imprisoned
        ):
            c.custody["lease"] = candidate
            c.service["handover"] = o.source
            c.records["lease"] = (
                f"The Sea Lark is under {candidate}'s command. Its crew may nominate a successor."
            )
            effect = f"{candidate} takes command of the Sea Lark and the skipper's share."
            w.people[candidate].work = "skipper"
            if holder and w.people[holder].work == "skipper":
                w.people[holder].work = "fisher"
        else:
            effect = "The nomination lacks consent or support."
    elif granted and subject == "grain":
        merchant = w.economy.markets[t].delegate
        if c.service.get("grain " + t):
            effect = "A grain order is already open."
        elif (
            merchant in local(w, t)
            and merchant not in c.imprisoned
            and merchant not in o.opposition
            and (
                merchant in o.support or merchant != w.player and w.economy.pledge.get(merchant, False)
            )
        ):
            freight.commission(w, merchant, True, o.source)
            effect = f"{merchant} signed a grain order."
        else:
            effect = "No merchant agreed to pay for grain."
    elif granted and subject == "water":
        reserve(w, speaker, True)
        effect = "Set drinking water aside before the day's work."
    elif granted and subject == "election":
        elect(w, t, o.source)
        effect = "Residents hold a new election."
    elif granted and subject == "levy":
        c.rate[t] = max(0, c.rate[t] - 1)
        effect = f"The weekly levy falls to {c.rate[t]} coins."
    elif granted and subject == "complaint" and o.respondent in c.suspicion.get(speaker, {}):
        c.imprisoned[o.respondent] = w.at + DAY
        effect = f"The hearing orders {o.respondent} held for a day."
    elif granted and subject in {"relief", "road"}:
        if w.treasury[t] >= 12:
            if subject == "road":
                transfer(w, t, t + " market", "coins", 12)
                w.blocked["road"] = min(w.day + 1, w.blocked.get("road", 0))
                c.construction[t] += 1
                effect = "The council pays for work on the road."
            else:
                transfer(w, t, o.person, "coins", 12)
                effect = f"{o.person} receives twelve coins."
        else:
            effect = "The treasury cannot cover the proposal."
    w.emit(
        speaker,
        "hearing",
        f"{speaker} announces the result on {subject}. {effect}",
        public=True,
        causes=[o.source],
        changes={"support": backing},
    )


def corps(w: World, town: str) -> list[str]:
    group = []
    for n in local(w, town):
        p = w.people[n]
        if (
            n != w.player
            and 18 <= p.age < 65
            and p.health >= 45
            and n not in w.civic.imprisoned
            and (p.work in GUARDS or p.traits.get("risk", 50) > 65)
            and p.traits.get("loyalty", 50) + w.civic.mandate[town] > 85 + min(50, p.arrears)
        ):
            group.append(n)
    return group


def begin(w: World, n: str, opponent: str, raid: bool) -> None:
    p = w.people[n]
    c = w.civic
    if (
        n in w.civic.imprisoned
        or c.army
        or (raid and (opponent == p.town or opponent not in w.towns or c.leaders[p.town] != n))
    ):
        raise Invalid("No authority or capacity for that expedition.")
    if not raid and (n == opponent or opponent not in local(w, p.town)):
        raise Invalid("No such opponent here.")
    due = w.at + (6 * H if raid else 60)
    party = [n]
    defenders = [opponent]
    if raid:
        party += [k for k in corps(w, p.town) if k != n][:7]
        defenders = corps(w, opponent)[:8]
        if len(party) < 2:
            raise Invalid("No one will muster.")
    audience = sorted(set(party + (local(w, p.town) if raid else defenders)))
    text = (
        f"{n} calls a levy against {opponent}. The column leaves in six hours."
        if raid
        else f"{n} threatens {opponent}. There is time to step in, flee or surrender before the first blow."
    )
    source = w.emit(n, "muster" if raid else "threat", text, audience=audience, urgent=True, until=due)
    c.army = Expedition(
        commander=n,
        town=p.town,
        opponent=opponent,
        objective="raid" if raid else "fight",
        party=party,
        defenders=defenders,
        due=due,
        cause=source,
    )


def finish(w: World, a: Expedition, text: str) -> None:
    w.emit(
        a.commander,
        "aftermath",
        text,
        town=a.town,
        public=True,
        audience=a.party + a.defenders,
        causes=[a.cause],
    )
    w.civic.army = None
    if a.objective == "raid":
        w.civic.last_war = w.day


def in_reach(w: World, n: str, a: Expedition) -> bool:
    if not n or n in w.travel or w.people[n].away or not w.people[n].alive or n in a.withdrawn:
        return False
    if a.objective == "fight":
        return w.people[n].town == a.town and n in a.party + a.defenders
    return n in a.party + a.defenders or w.people[n].town == (
        a.town if a.phase == "muster" else a.opponent
    )


def combat(w: World, a: Expedition) -> None:
    from . import kin, social

    for group in [a.party, a.defenders]:
        group[:] = [
            n
            for n in group
            if w.people[n].alive
            and not w.people[n].away
            and n not in a.withdrawn
            and n not in w.civic.imprisoned
            and n not in w.travel
            and w.people[n].town
            == (a.town if group is a.party or a.objective == "fight" else a.opponent)
        ]
    if not a.party or not a.defenders or a.commander not in a.party:
        finish(w, a, "The confrontation ends when one side withdraws.")
        return
    raid = a.objective == "raid"
    side = a.party + a.defenders
    if raid and a.phase == "muster":
        for k in a.party:
            p = w.people[k]
            if p.inventory.get("food", 0):
                consume(w, k, "food", 1)
                a.stores += 1
            elif k != w.player and (p.arrears or p.hunger > 1):
                a.withdrawn.append(k)
                w.emit(
                    k, "desertion", f"{k} goes home unpaid or hungry.", audience=side, causes=[a.cause]
                )
        if (
            a.stores < len(a.party)
            or len(a.party) - len(a.withdrawn) < 2
            or w.blocked.get("road", 0) > w.day
        ):
            finish(w, a, "Without a route or provisions the expedition breaks up.")
            return
        a.stores -= len(a.party)
        if a.phase == "muster":
            a.phase = "march"
            a.due = w.at + 6 * H
            a.cause = w.emit(
                a.commander,
                "march",
                f"The column starts for {a.opponent}. A fight could kill.",
                town=a.opponent,
                public=True,
                audience=side,
                urgent=True,
                causes=[a.cause],
                until=a.due,
            )
            return
    attacker, defenders = (a.party, a.defenders) if a.rounds % 2 == 0 else (a.defenders, a.party)
    if a.striker:
        attacker, defenders = (a.party, a.defenders) if a.striker in a.party else (a.defenders, a.party)
        if a.striker not in attacker or a.target and a.target not in defenders:
            finish(w, a, "The intended opponent has left.")
            return
    else:
        attacker = [n for n in attacker if n != w.player]
        if not attacker:
            attacker, defenders = [n for n in defenders if n != w.player], attacker or [w.player]
    attacker = [n for n in attacker if n not in a.withdrawn]
    if not attacker:
        finish(w, a, "The remaining fighters have left.")
        return
    n = a.striker or attacker[draw(w, "attack", len(attacker)) - 1]
    k = a.target or defenders[draw(w, "defence", len(defenders)) - 1]
    a.striker = a.target = ""
    guard = 2 if k in a.guarded else 0
    if guard:
        a.guarded.remove(k)
    x, y = w.people[n], w.people[k]
    check = attempt(
        w,
        "defense",
        x.skills.get("arms", 0) + int(x.work in GUARDS),
        y.skills.get("arms", 0) + int(y.work in GUARDS) + guard,
        (
            "A full blow lands.",
            "Both lose ground in the exchange.",
            "The defender turns the blow aside.",
        ),
        int(x.inventory.get("tools", 0) > 0) - int(y.inventory.get("tools", 0) > 0),
        stream=f"fight:{n}",
    )
    hurt = 34 if check.result == "success" else 15 if check.result == "cost" else 0
    # Refuse the first potentially fatal hit without a personal warning.
    if hurt >= y.health and not y.pending_harm:
        hurt = y.health - 1
    y.health -= hurt
    a.rounds += 1
    a.due = w.at + (2 * H if raid else 12)
    danger = y.health <= 35
    a.cause = w.emit(
        n,
        "blow",
        f"{n} strikes at {k}. {check.delta}" + (f" {k} could die from another blow." if danger else ""),
        audience=side,
        causes=[a.cause],
        changes={"health": -hurt},
        check=check,
        urgent=True,
        until=a.due,
    )
    if danger:
        y.pending_harm = a.cause
    if hurt:
        social.react(w, k, n, "harm", a.cause)
    if not y.health:
        kin.death(w, k, "wounds")
        a.withdrawn.append(k)
    elif danger and k != w.player and y.traits.get("risk", 50) < 60:
        a.withdrawn.append(k)
        w.emit(k, "surrender", f"{k} yields.", audience=side, causes=[a.cause])
    if a.rounds >= 6 or len(a.withdrawn) == len(side) - 1:
        if raid and a.opponent in w.treasury:
            loss = min(8, w.treasury[a.opponent])
            if loss and sum(w.people[m].health for m in a.party) > sum(
                w.people[m].health for m in a.defenders
            ):
                transfer(w, a.opponent, a.town, "coins", loss)
                w.blocked["road"] = w.day + 3
                w.civic.mandate[a.opponent] = max(0, w.civic.mandate[a.opponent] - 10)
        finish(
            w, a, "The sides separate. Wounds remain and the survivors can account for what happened."
        )


def incident(w: World, n: str, verb: str, target: str) -> None:
    a = w.civic.army
    if not a or not in_reach(w, n, a):
        raise Invalid("No conflict is within reach.")
    if verb in {"yield", "withdraw", "desert", "flee"}:
        if n not in a.party + a.defenders:
            raise Invalid("You are not in the fight.")
        a.withdrawn.append(n)
        if n == a.commander or a.objective == "fight":
            finish(w, a, f"{n} leaves the confrontation.")
            return
    elif verb == "parley":
        if a.commander == w.player and n != w.player:
            raise Invalid("An answer is required.")
        check = attempt(
            w,
            "parley",
            w.people[n].skills.get("trade", 0),
            int(a.rounds > 0),
            ("They agree to stand down.", "Both sides agree to a short pause.", "Neither side yields."),
            stream=f"talk:{n}",
        )
        w.emit(
            n,
            "parley",
            check.delta,
            check=check,
            audience=a.party + a.defenders + [n],
            causes=[a.cause],
        )
        if check.result == "success":
            finish(w, a, "Negotiation ends the confrontation.")
        elif check.result == "cost":
            a.due += H
        return
    elif verb == "strike":
        if (
            n not in a.party + a.defenders
            or target
            and target not in (a.defenders if n in a.party else a.party)
        ):
            raise Invalid("Choose an opponent in this confrontation.")
        if a.objective == "raid" and (a.phase == "muster" or not a.rounds and a.due > w.at + 1):
            raise Invalid("The column has not arrived.")
        a.striker = n
        a.target = target
        a.due = min(a.due, w.at + 1)
    else:
        if n not in a.party + a.defenders:
            if (verb in {"enlist", "pursue"}) != (w.people[n].town == a.town):
                raise Invalid("You cannot join that side from here.")
            (a.party if verb in {"enlist", "pursue"} else a.defenders).append(n)
        if verb in {"defend", "stand", "resist"}:
            if n not in a.guarded:
                a.guarded.append(n)
    w.emit(n, "stance", f"{n} chooses to {verb}.", audience=a.party + a.defenders, causes=[a.cause])


def reserve(w: World, n: str, enabled: bool) -> None:
    town = w.people[n].town
    if w.civic.leaders[town] != n or n not in local(w, town) or n in w.civic.imprisoned:
        raise Invalid(
            "Only the local chair can change the order of water use. You can petition for water."
        )
    rule = "water " + town
    if bool(w.civic.service.get(rule)) == enabled:
        return
    text = "reserves drinking water ahead of work" if enabled else "restores open access to the spring"
    event = w.emit(
        n, "water order", f"{n} {text} in {town}.", public=True, causes=[w.civic.service.get(rule, 0)]
    )
    w.civic.service[rule] = event if enabled else 0


def perform(w: World, n: str, verb: str, item: str, target: str, units: int) -> bool:
    if verb not in VERBS:
        return False
    from . import social

    p = w.people[n]
    t = p.town
    c = w.civic
    authority = n == c.leaders[t]
    if verb in {"mint", "tax", "toll", "retire", "divert", "free", "arrest"} and not authority:
        raise Invalid("The mandate belongs to someone else.")
    if verb == "reserve" and item in {"grain", "cancel"}:
        freight.commission(w, n, item == "grain")
    elif verb == "reserve":
        if item not in {"water", "abolish"}:
            raise Invalid("Choose reserve water or reserve abolish.")
        reserve(w, n, item == "water")
    elif verb == "nominate":
        nominate(w, n, target)
    elif verb == "inspect":
        if item not in c.records or c.custody[item] not in local(w, t):
            raise Invalid("That record is not available here.")
        if item not in p.known_docs:
            p.known_docs.append(item)
        p.readings[item] = c.records[item]
        w.emit(n, "document", c.records[item])
    elif verb in {"petition", "challenge"}:
        if verb == "challenge":
            item = "election"
        if item == "lease":
            raise Invalid("Use a crew nomination for the lease.")
        petition(w, n, item, target)
        if verb == "challenge":
            c.votes[n] = 1
    elif verb in {"support", "oppose"}:
        case = next((o for o in c.orders if o.town == t and o.person == target), None)
        if not case or n in case.support + case.opposition:
            raise Invalid("There is no new vote here for that claim.")
        (case.support if verb == "support" else case.opposition).append(n)
        w.emit(
            n,
            "testimony",
            f"{n} speaks in {verb} of {target}'s claim.",
            causes=[case.source],
            public=True,
        )
    elif verb == "toll":
        if units > 8:
            raise Invalid("The toll must be eight coins or less.")
        c.toll[t] = 0 if item == "abolish" else units
        w.emit(
            n, "toll", f"{n} sets the charge on each incoming lot to {c.toll[t]} coins.", public=True
        )
    elif verb == "tax":
        if units > 20:
            raise Invalid("The charter limits the weekly levy to twenty.")
        c.rate[t] = units
        c.mandate[t] = max(0, c.mandate[t] - max(0, units - 7))
        w.emit(n, "levy", f"{n} sets the levy at {units} coins a week.", public=True)
    elif verb in {"mint", "retire"}:
        if verb == "mint":
            consume(w, n, "iron", 1)
            endow(w, t, units, {})
            c.issued += units
        else:
            if units > c.issued:
                raise Invalid("Not enough issued coins.")
            consume(w, t, "coins", units)
            c.issued -= units
        w.emit(n, "currency", f"{n} orders the treasury to {verb} {units} coins.", public=True)
    elif verb == "repair road":
        if p.labor < 2:
            raise Invalid("This needs two free hours.")
        consume(w, n, "wood", 1)
        p.labor -= 2
        w.blocked["road"] = max(w.day, w.blocked.get("road", 0) - 2)
        c.construction[t] += 1
        w.emit(n, "road", f"{n} reinforces the bank by the crossing.", public=True)
    elif verb == "audit":
        found = False
        for suspect, src in c.claims.items():
            if w.people[suspect].town == t and suspect != n:
                c.suspicion.setdefault(n, {})[suspect] = src
                w.emit(n, "audit", f"The book shows a withdrawal by {suspect}.", causes=[src])
                found = True
        if not found:
            w.emit(n, "audit", "No unexplained entries appear in the book.")
    elif verb == "divert":
        transfer(w, t, n, "coins", units)
        c.claims[n] = w.emit(n, "diversion", f"{n} pockets {units} coins from the levy.")
    elif verb in {"arrest", "free", "denounce", "steal"}:
        if target == n or target not in local(w, t):
            raise Invalid("That person is not here.")
        if verb == "steal":
            transfer(w, target, n, item or "food", units)
            observed = draw(w, "theft:" + n, 100) > p.traits.get("risk", 50) // 2
            e = w.emit(
                n,
                "theft",
                f"{n} takes {units} {item} from {target}.",
                audience=[n, target] if observed else [n],
                urgent=observed and target == w.player and w.edition == "E2",
            )
            if observed:
                c.suspicion.setdefault(target, {})[n] = e
                social.react(w, target, n, "theft", e)
            return True
        if verb == "free":
            if target not in c.imprisoned:
                raise Invalid("No such prisoner.")
            del c.imprisoned[target]
        else:
            evidence = c.suspicion.get(n, {}).get(target, 0)
            if not evidence:
                raise Invalid("You lack evidence for this allegation.")
            if verb == "arrest":
                c.imprisoned[target] = w.at + DAY
            elif c.leaders[t]:
                c.suspicion.setdefault(c.leaders[t], {})[target] = evidence
        w.emit(n, "justice", f"{n} acts to {verb} {target}.", public=True, urgent=target == w.player)
    elif verb in {"threaten", "raid"}:
        begin(w, n, target or item, verb == "raid")
    else:
        incident(w, n, verb, target)
    return True


def daily(w: World) -> None:
    c = w.civic
    for n, until in list(c.imprisoned.items()):
        if until <= w.at:
            del c.imprisoned[n]
            w.emit(n, "release", f"{n} is free to go.", public=True)
    if w.day % 7:
        return
    for t in w.towns:
        locals_ = local(w, t)
        if c.leaders[t] not in locals_:
            elect(w, t, 0)
        chair = c.leaders[t]
        if chair not in locals_ or chair in c.imprisoned:
            continue
        if w.edition == "E2" and chair != w.player:
            leader = w.people[chair]
            rate = int(
                w.treasury[t] < 125
                and leader.traits.get("diligence", 50) >= 60
                and w.economy.stock[t + " market"].get("food", 0) > len(locals_) * 3
            )
            if rate != c.toll[t]:
                perform(w, chair, "toll", "" if rate else "abolish", "", 1)
        if w.treasury[t] > 500 and chair != w.player:
            c.rate[t] = max(1, c.rate[t] - 1)
        elif w.treasury[t] < 200 and chair != w.player:
            c.rate[t] = min(9, c.rate[t] + 1)
        collected = 0
        resisted = 0
        for n in locals_:
            p = w.people[n]
            if p.age < 18 or p.coins <= 10:
                continue
            levy = min(c.rate[t] + max(0, p.coins - 150) // 10, p.coins - 10)
            if c.mandate[t] + p.traits.get("loyalty", 50) < 50 or not levy:
                resisted += 1
                continue
            transfer(w, n, t, "coins", levy)
            collected += levy
            if n == w.player:
                w.emit(n, "tax", f"The collector takes {levy} coins from your purse.")
        c.mandate[t] = max(
            0, min(100, c.mandate[t] + int(bool(collected) and c.rate[t] <= 6) - resisted)
        )
        w.emit(
            chair,
            "accounts",
            f"The levy raised {collected} coins in {t}. {resisted} collections failed.",
            public=True,
            changes={"coins": collected, "withheld": resisted},
        )
        holder = c.custody.get("lease", "")
        if (
            holder in locals_
            and t == w.towns[0]
            and w.economy.cash[t + " market"] >= 20
            and w.economy.task_log.get(holder, {}).get("fish")
        ):
            transfer(w, t + " market", holder, "coins", 2)
            w.emit(
                holder,
                "share",
                f"{holder} collects two coins for command of the Sea Lark.",
                causes=[c.service.get("handover", 0)],
                changes={"coins": 2},
            )
        if chair == w.player:
            continue
        if c.mandate[t] < 25 and not c.orders:
            candidates = [n for n in locals_ if w.people[n].age >= 18 and n not in (w.player, chair)]
            if candidates:
                petition(
                    w,
                    max(candidates, key=lambda k: w.people[k].traits.get("ambition", 50)),
                    "election",
                    chair,
                )
        if len(w.towns) == 2 and not c.army and w.day - c.last_war > 180:
            # A commander needs both a perceived wrong and willing, provisioned people.
            rival = next(k for k in w.towns if k != t)
            grievances = c.suspicion.get(chair, {})
            if (
                any(w.people[k].town == rival for k in grievances)
                and w.people[chair].traits.get("risk", 0) > 65
                and len(corps(w, t)) >= 3
            ):
                begin(w, chair, rival, True)
