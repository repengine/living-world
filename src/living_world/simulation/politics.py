"""Rights, public decisions and contests. A position never acts in its own name."""

from __future__ import annotations

from ..domain.accounts import consume, endow, transfer
from ..domain.state import DAY, Expedition, H, Hearing, Invalid, World, draw
from ..domain.ties import remember
from ..mechanics import attempt
from . import freight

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
    "resign",
    "purchase",
    "order",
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
        from .livelihoods import founding_terms

        founding_terms(w, town, chair, public=True)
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


def eligible(w: World, town: str) -> list[str]:
    return [n for n in w.living() if freight.present(w, town, n)]


def fresh_evidence(w: World, witness: str, suspect: str) -> int:
    """The same incident cannot support consecutive sentences, even via a second witness."""
    incident = w.civic.suspicion.get(witness, {}).get(suspect, 0)
    return 0 if incident in w.civic.adjudicated else incident


def _office(w: World, town: str, post: str) -> str:
    return w.civic.leaders[town] if post == "chair" else w.economy.markets[town].delegate


def _handover(w: World, town: str, post: str, winner: str, source: int) -> None:
    """The public ledger stays in town. No transfer of private cash, cargo or a personal pledge."""
    c = w.civic
    holder = _office(w, town, post)
    if holder == winner:
        return
    key = post + " " + town
    last = c.service.get(key, 0)
    record = c.records.get(key, "No recent report.")
    event = w.emit(
        winner or holder,
        "handover",
        f"{town} {post}. {holder or 'Vacant'} → {winner or 'vacant'}. "
        f"The books remain in {town}. {record}",
        town=town,
        public=True,
        audience=[],
        causes=[source, last],
    )
    if post == "chair":
        c.leaders[town] = winner
    else:
        freight.handover(w, town, winner, event)
    c.service[key] = event
    c.custody[key] = winner
    if winner:
        p = w.people[winner]
        p.readings[key] = record
        if key not in p.known_docs:
            p.known_docs.append(key)
        if p.focus:
            p.focus.next_review = w.day


def succession(w: World, n: str, event: int) -> None:
    c = w.civic
    for town in w.towns:
        for post in ("chair", "delegate"):
            if _office(w, town, post) == n:
                elect(w, town, event, post)
    for key, k in c.custody.items():
        if k != n:
            continue
        if key == "lease":
            c.custody[key] = ""
            c.records[key] = "The Sea Lark has no commander. Its crew may nominate a successor."
            c.service["handover"] = w.emit(
                n, "vacancy", c.records[key], town=w.towns[0], public=True, causes=[event]
            )
        else:
            c.custody[key] = w.society.estates.get(n, "")
    c.imprisoned.pop(n, None)
    c.sentences.pop(n, None)
    w.appeals.pop(n, None)


def _willing(w: World, n: str, post: str) -> bool:
    """The burden of a second office raises the threshold for accepting it."""
    p = w.people[n]
    other = _office(w, p.town, "chair" if post == "delegate" else "delegate")
    burden = 25 * int(other == n) + 10 * int(p.hunger >= 3)
    return (
        n != w.player
        and p.health >= 30
        and p.traits.get("ambition", 50) + p.traits.get("diligence", 50) >= 90 + burden
    )


def elect(w: World, town: str, source: int, post: str = "chair", volunteer: str = "") -> None:
    """Vacancy or successful recall. Only a self-nomination can place the player on a slate."""
    c = w.civic
    residents = eligible(w, town)
    incumbent = _office(w, town, post)
    if not residents and not incumbent:
        # A vacant office cannot call its own election. The weekly review
        # will try again when someone becomes eligible or moves back.
        return
    choices = [n for n in residents if n != incumbent and (n == volunteer or _willing(w, n, post))]
    counts = dict.fromkeys(choices, 0)
    if choices:
        for n in residents:
            if n == w.player:
                if n == volunteer and n in choices:
                    counts[n] += 1
                continue

            def score(k: str, n: str = n) -> int:
                p = w.people[k]
                b = w.people[n].bonds.get(k)
                regard = b.trust + b.respect - b.resentment if b else 0
                return (
                    regard
                    + w.people[n].reputation.get(k, 0)
                    + 8 * p.skills.get("trade" if post == "delegate" else "service", 0)
                    + p.traits.get("diligence", 50) // 4
                    + min(25, p.age // 2)
                    + int(p.home == w.people[n].home) * 6
                )

            counts[max(choices, key=score)] += 1
    winner = max(counts, key=counts.__getitem__) if counts and max(counts.values()) else ""
    if post == "chair":
        c.mandate[town] = min(95, 40 + 50 * counts.get(winner, 0) // max(1, len(residents)))
    result = (
        f"{winner} accepts the {post} post with {counts[winner]} votes in {town}."
        if winner
        else f"No one takes the vacant {post} post in {town}."
    )
    vote = w.emit(
        winner or incumbent,
        "election",
        result,
        town=town,
        public=True,
        audience=[],
        causes=[source],
        changes=counts,
    )
    _handover(w, town, post, winner, vote)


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


def testify(w: World, o: Hearing, n: str, agree: bool) -> None:
    if not freight.present(w, o.town, n) or n in o.support + o.opposition:
        raise Invalid("Only eligible local adults can add a new vote.")
    (o.support if agree else o.opposition).append(n)
    o.evidence.append(
        w.emit(
            n,
            "testimony",
            f"{n} {'supports' if agree else 'opposes'} {o.person}'s {o.subject} claim.",
            causes=[o.source],
            public=True,
        )
    )


def petition(w: World, n: str, subject: str, target: str) -> None:
    town = w.people[n].town
    c = w.civic
    if not freight.present(w, town, n):
        raise Invalid("A local adult in a position to attend must bring the claim.")
    merchant = _office(w, town, "delegate")
    # A direct approach can secure a voluntary order before the hearing. Public
    # motions remain available when consent was denied, missing, or withdrawn.
    if subject == "supply":
        if target != merchant or merchant == n or not freight.present(w, town, merchant):
            raise Invalid("Name the serving local market delegate.")
        key = "grain " + town
        if c.service.get(key):
            raise Invalid("A standing order is already active.")
        src = w.emit(
            n,
            "supply request",
            f"{n} asks {merchant} to order grain from the market purse.",
            audience=[n, merchant],
            causes=[w.people[n].last_appeal],
            urgent=True,
        )
        if merchant != w.player:
            if freight.willing(w, town):
                freight.commission(w, merchant, True, src)
            else:
                declined = w.emit(
                    merchant,
                    "supply refusal",
                    f"{merchant} declines an additional order.",
                    audience=[n, merchant],
                    causes=[src],
                )
                w.people[n].last_appeal = declined
                if focus := w.people[n].focus:
                    focus.next_review = w.day
        return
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
        "accounts",
        "delegate",
        "purchase",
    }:
        raise Invalid(
            "Name a claim about accounts, a delegate, purchase, pasture, relief, water, grain, a road, an election, a levy or a complaint."
        )
    chair = c.leaders[town]
    if subject == "delegate" and (target == merchant or target not in eligible(w, town)):
        raise Invalid("Propose a different eligible adult as market delegate.")
    if subject == "complaint" and target not in w.people:
        raise Invalid("Name the person to answer this complaint.")
    if subject not in {"lease", "complaint", "delegate"}:
        target = ""
    for o in c.orders:
        if (
            o.subject == subject
            and o.town == town
            and o.respondent == target
            and subject not in {"relief", "lease", "pasture"}
        ):
            testify(w, o, n, True)
            return
    if any(o.person == n for o in c.orders):
        raise Invalid("One hearing at a time per petitioner.")
    incumbent = merchant if subject == "delegate" else chair
    due = w.at + 2 * DAY
    text = {
        "lease": f"nominates {target} to command the Sea Lark",
        "delegate": f"nominates {target} to replace {merchant or 'the absent merchant'} as delegate. A refusal leaves the current appointment unchanged",
        "election": "seeks a fresh election. A successful recall removes the chair even if the post remains vacant",
        "purchase": "asks the chair to buy grain from public funds",
        "accounts": "seeks disclosure of the public and market accounts",
    }.get(subject, "requests a hearing about " + subject)
    source = w.emit(
        n,
        "petition",
        causes=[
            w.people[n].last_appeal,
            c.service.get(("delegate " if subject in {"grain", "delegate"} else "chair ") + town, 0),
        ],
        text=f"{n} {text}. Residents may speak for or against it before the hearing in two days.",
        public=True,
        until=due,
        urgent=bool(w.player) and w.player in {target, chair, merchant, c.custody.get(subject, "")},
    )
    c.orders.append(
        Hearing(
            person=n,
            respondent=target,
            town=town,
            subject=subject,
            due=due,
            source=source,
            support=[n],
            incumbent=incumbent,
        )
    )


def _road(w: World, town: str, source: int) -> str:
    workers = [
        k
        for k in eligible(w, town)
        if k != w.player
        and k not in w.tasks
        and w.people[k].labor >= 2
        and w.people[k].health >= 35
        and w.people[k].traits.get("diligence", 50) >= 45
    ]
    if not workers:
        return "No willing worker has two hours free."
    market = town + " market"
    if not freight.active(w, town):
        return "No merchant has authorized the timber sale."
    if not w.economy.stock[market].get("wood", 0):
        return "No wood is available for the road."
    worker = max(workers, key=lambda k: w.people[k].skills.get("build", 0))
    transfer(w, town, market, "coins", 4)
    transfer(w, town, worker, "coins", 8)
    transfer(w, market, worker, "wood", 1)
    _repair(w, worker, source)
    return f"{worker} accepted eight coins for the work. Wood cost four."


def _repair(w: World, n: str, source: int = 0) -> None:
    p = w.people[n]
    if p.labor < 2:
        raise Invalid("This needs two free hours.")
    consume(w, n, "wood", 1)
    p.labor -= 2
    before = w.blocked.get("road", 0)
    w.blocked["road"] = max(w.day, before - 2)
    w.civic.construction[p.town] += 1
    w.emit(
        n,
        "road",
        f"{n} reinforces the bank by the crossing.",
        public=True,
        causes=[source],
        changes={"wood": -1, "hours": 2, "days saved": max(0, before - w.blocked["road"])},
    )


def unfunded_relief(w: World, n: str) -> int:
    """A petitioner can reconsider after the next weekly collection."""
    p = w.people[n]
    for memory in reversed(p.memories):
        if memory.kind == "unfunded relief" and memory.other == p.town:
            if memory.at // (7 * DAY) == w.at // (7 * DAY):
                return memory.event
            break
    return 0


def hearing(w: World, o: Hearing) -> None:
    c = w.civic
    t = o.town
    c.orders.remove(o)
    chair = c.leaders[t]
    subject = o.subject
    residents = eligible(w, t)
    review = subject in {"election", "accounts", "delegate", "complaint"}
    speaker = chair
    conflicted = {o.person, o.respondent, o.incumbent, chair, _office(w, t, "delegate")}
    if review or speaker not in residents or speaker == w.player:
        speaker = next((k for k in residents if k != w.player and k not in conflicted), "")
    causes = [o.source, *o.evidence]
    if not speaker or (o.person not in residents and not any(k in residents for k in o.support)):
        c.votes.pop(o.person, None)
        w.emit(
            o.person,
            "adjourned",
            f"The hearing on {subject} lacks an independent witness or a present sponsor.",
            town=t,
            public=True,
            audience=[],
            causes=causes,
        )
        return
    # A sympathetic witness must not silently sign a contract, accept office or resign.
    principals = {o.respondent, w.player, c.custody.get(subject, "")}
    if subject == "grain":
        principals.add(_office(w, t, "delegate"))
    for k in residents:
        if k in o.support + o.opposition or k in principals:
            continue
        b = w.people[k].bonds.get(o.person)
        if b and (b.trust + b.gratitude > b.resentment + 5 or b.resentment > b.trust + 5):
            testify(w, o, k, b.trust + b.gratitude > b.resentment + 5)
    support = [k for k in o.support if k in residents]
    opposition = [k for k in o.opposition if k in residents]
    backing = len(support) - len(opposition)
    documented = subject in c.records and any(subject in w.people[k].known_docs for k in support)
    granted = backing >= 2 or documented and backing > 0
    consent = chair in residents and chair not in opposition and (chair != w.player or chair in support)
    incidents = sorted(
        {
            incident
            for k in support
            if subject == "complaint" and (incident := fresh_evidence(w, k, o.respondent))
        }
    )
    vote = w.emit(
        speaker,
        "ballot",
        f"{speaker} witnesses the {subject} vote. {len(support)} for, {len(opposition)} against.",
        town=t,
        public=True,
        causes=[o.source, *o.evidence, *incidents],
        changes={k: 1 for k in support} | {k: -1 for k in opposition},
    )
    unfunded = False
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
            or holder in support
            or (
                holder != w.player
                and holder not in o.opposition
                and holder in residents
                and w.people[holder].age >= 60
                and w.people[holder].reputation.get(candidate, 0) >= 0
            )
        )
        willing = candidate in support or (
            candidate != w.player
            and candidate not in o.opposition
            and w.people[candidate].traits.get("risk", 50) >= 35
        )
        if agreed and willing and backing > 0 and candidate in residents:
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
        merchant = _office(w, t, "delegate")
        if c.service.get("grain " + t):
            effect = "A grain order is already open."
        elif (
            merchant in residents
            and merchant not in opposition
            and (merchant in support or merchant != w.player and freight.willing(w, t))
        ):
            try:
                freight.commission(w, merchant, True, vote)
                effect = f"{merchant} signed a grain order."
            except Invalid as exc:
                effect = str(exc)
        else:
            effect = "No merchant agreed to pay for grain."
    elif granted and subject == "accounts":
        market = t + " market"
        effect = (
            f"{t} holds {w.treasury[t]} public coins. The market has "
            f"{w.economy.cash[market]} coins and {w.economy.stock[market].get('grain', 0)} grain."
        )
        for suspect, src in c.claims.items():
            if w.people[suspect].town == t:
                effect += f" An unexplained withdrawal names {suspect}."
                for k in residents:
                    c.suspicion.setdefault(k, {})[suspect] = src
    elif granted and subject == "delegate":
        candidate = o.respondent
        if o.incumbent != _office(w, t, "delegate"):
            effect = "The office has already changed hands. A fresh motion is needed."
        elif (
            candidate in residents
            and candidate not in opposition
            and (candidate in support or _willing(w, candidate, "delegate"))
        ):
            _handover(w, t, "delegate", candidate, vote)
            effect = f"{candidate} accepted the market books."
        else:
            effect = f"{candidate} has not accepted. The appointment stands."
    elif granted and subject == "election":
        if chair == o.incumbent:
            volunteer = o.person if c.votes.get(o.person) else ""
            elect(w, t, vote, volunteer=volunteer)
            effect = "Residents hold a new election."
        else:
            effect = "The chair has already changed hands."
    elif granted and subject == "complaint":
        if incidents and o.respondent in residents:
            hold(w, o.respondent, vote)
            effect = f"The hearing orders {o.respondent} held for a day."
        else:
            effect = "No local evidence supports holding this person."
    elif granted and not consent:
        effect = "The chair has not authorized this action."
    elif granted and subject == "water":
        reserve(w, chair, True, vote)
        effect = "Set drinking water aside before the day's work."
    elif granted and subject == "purchase":
        try:
            freight.purchase(w, chair, vote)
            effect = f"{chair} ordered grain from public funds."
        except Invalid as exc:
            effect = str(exc)
    elif granted and subject == "levy":
        c.rate[t] = max(0, c.rate[t] - 1)
        effect = f"The weekly levy falls to {c.rate[t]} coins."
    elif granted and subject in {"relief", "road"}:
        if w.treasury[t] < 12:
            unfunded = subject == "relief"
            effect = "The treasury cannot cover the proposal."
        elif subject == "road":
            effect = _road(w, t, vote)
        elif o.person in residents:
            transfer(w, t, o.person, "coins", 12)
            effect = f"{o.person} receives twelve coins."
    if subject == "election":
        c.votes.pop(o.person, None)
    report = w.emit(
        speaker,
        "hearing",
        f"{speaker} announces the result on {subject}. {effect}",
        public=True,
        causes=[vote],
        changes={"support": backing},
    )
    if o.respondent in residents:
        for incident in incidents:
            c.adjudicated[incident] = report
    if unfunded and o.person in w.events[-1].audience:
        p = w.people[o.person]
        remember(p, w.at, report, "unfunded relief", w.events[-1].text, t)
        if p.hunger and o.person != w.player:
            w.next_appeal[o.person] = w.day
    for k in support + opposition:
        if focus := w.people[k].focus:
            focus.next_review = w.day
    if subject in {"grain", "water", "accounts", "road", "purchase"}:
        key = ("delegate" if subject == "grain" else "chair") + " " + t
        c.custody[key] = _office(w, t, "delegate" if subject == "grain" else "chair")
        c.records[key] = f"Day {w.day}, {subject}. {effect}"
        c.service[key] = report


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
    # A player's declared attack can claim their side's next opportunity only.
    # It survives the opposing turn and a watch. Nobody swings on the player's behalf.
    if a.striker and (a.striker not in side or a.target and a.target not in side):
        a.striker = a.target = ""
    if a.striker in attacker:
        n = a.striker
        k = a.target or defenders[draw(w, "defence", len(defenders)) - 1]
        a.striker = a.target = ""
    else:
        volunteers = [x for x in attacker if x != w.player]
        if not volunteers:
            a.rounds += 1
            a.due = w.at + (2 * H if raid else 12)
            if a.rounds >= 6:
                finish(w, a, "The fighters draw apart.")
            return
        n = volunteers[draw(w, "attack", len(volunteers)) - 1]
        k = defenders[draw(w, "defence", len(defenders)) - 1]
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
    potential = 34 if check.result == "success" else 15 if check.result == "cost" else 0
    # Only a warning from this confrontation can authorize a fatal consequence.
    if y.health > 35:
        a.warned.pop(k, None)
    hurt = min(potential, max(0, y.health - (0 if k in a.warned else 1)))
    y.health -= hurt
    a.rounds += 1
    a.due = w.at + (2 * H if raid else 12)
    danger = 0 < y.health <= 35
    check.input.update({"health before": y.health + hurt, "potential damage": potential})
    check.delta += f" {k} loses {hurt} health."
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
        a.warned[k] = a.cause
    if hurt:
        social.react(w, k, n, "harm", a.cause)
    if not y.health:
        kin.death(w, k, "wounds", cause=a.cause)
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
        if a.last_parley == a.rounds:
            raise Invalid("Wait for a response before opening another negotiation.")
        if a.commander == w.player and n != w.player:
            raise Invalid("An answer is required.")
        a.last_parley = a.rounds
        a.striker = a.target = ""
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
        if a.striker:
            raise Invalid("An attack is already pending. Wait, defend or withdraw.")
        a.striker = n
        a.target = target
    else:
        if n not in a.party + a.defenders:
            if (verb in {"enlist", "pursue"}) != (w.people[n].town == a.town):
                raise Invalid("You cannot join that side from here.")
            (a.party if verb in {"enlist", "pursue"} else a.defenders).append(n)
        if verb in {"defend", "stand", "resist"}:
            if a.striker == n:
                a.striker = a.target = ""
            if n not in a.guarded:
                a.guarded.append(n)
    w.emit(n, "stance", f"{n} chooses to {verb}.", audience=a.party + a.defenders, causes=[a.cause])


def reserve(w: World, n: str, enabled: bool, source: int = 0) -> None:
    town = w.people[n].town
    if w.civic.leaders[town] != n or n not in eligible(w, town):
        raise Invalid(
            "Only the local chair can change the order of water use. You can petition for water."
        )
    rule = "water " + town
    from .water import priority

    if bool(priority(w, town)) == enabled:
        return
    text = "reserves drinking water ahead of work" if enabled else "restores open access to the spring"
    # The priority queue opens at five. Only unstarted rounds count.
    first_day = w.day + int(w.at % DAY >= 5 * H)
    until = first_day + 30 if enabled else 0
    cost = (
        f" Workshops may lose a shift. The chair can lift the order. It expires on day {until}."
        if enabled
        else ""
    )
    event = w.emit(
        n,
        "water order",
        f"{n} {text} in {town}." + cost,
        public=True,
        causes=[source, w.civic.service.get(rule, 0)],
        until=until * DAY,
    )
    w.civic.service[rule] = event if enabled else 0
    if enabled:
        w.economy.water_until[town] = until
    else:
        w.economy.water_until.pop(town, None)
    w.civic.custody["chair " + town] = n
    w.civic.service["chair " + town] = event
    w.civic.records["chair " + town] = f"Day {w.day}, {n} {text}.{cost}"


def document(w: World, n: str, item: str) -> str:
    from ..domain.presence import together

    if item in {"market books", "sales", "sales slips"}:
        if freight.authorized(w, w.people[n].town) != n:
            raise Invalid("Only the serving delegate may consult the books.")
        return n
    owner = w.civic.custody.get(item, "")
    if (
        item not in w.civic.records
        or not owner
        or owner in w.civic.imprisoned
        or owner != n
        and not together(w, n, owner)
    ):
        raise Invalid("That record is not available here.")
    return owner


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
    if verb in {
        "mint",
        "tax",
        "toll",
        "retire",
        "divert",
        "free",
        "arrest",
        "resign",
        "purchase",
    } and n not in eligible(w, t):
        raise Invalid("The official is unable to act.")
    if verb == "resign":
        if item not in {"chair", "delegate"} or _office(w, t, item) != n:
            raise Invalid("You can resign only from an office you hold.")
        source = w.emit(n, "resignation", f"{n} resigns as {item}.", public=True)
        elect(w, t, source, item)
    elif verb == "purchase":
        if item != "grain" or not authority:
            raise Invalid("Only the chair can order grain from public funds.")
        freight.purchase(w, n, 0)
    elif verb == "order":
        if item != "grain":
            raise Invalid("Specify grain and the quantity.")
        freight.private_order(w, n, units)
    elif verb == "reserve" and item in {"payroll", "staff", "freeze payroll", "freeze staff"}:
        from . import livelihoods

        public = item.endswith("staff")
        if item.startswith("freeze"):
            livelihoods.revoke(w, t, n, public)
        else:
            livelihoods.renew(w, t, n, days=units, public=public)
    elif verb == "reserve" and item in {"share", "hold"}:
        if w.economy.markets[t].delegate != n or not freight.present(w, t, n):
            raise Invalid("Only the serving delegate may offer market meals.")
        w.signatures["meal offer " + t] = n if item == "share" else "-" + n
        action = (
            "offers up to one portion in eight to residents who cannot pay"
            if item == "share"
            else "withdraws the offer of market meals"
        )
        w.emit(n, "meal offer", f"{n} {action} in {t}.", public=True)
    elif verb == "reserve" and item in {"trade", "suspend"}:
        freight.mandate(w, n, item == "trade")
    elif verb == "reserve" and item in {"grain", "cancel"}:
        freight.commission(w, n, item == "grain")
    elif verb == "reserve":
        if item not in {"water", "abolish"}:
            raise Invalid("Choose reserve water or reserve abolish.")
        reserve(w, n, item == "water")
    elif verb == "nominate":
        nominate(w, n, target)
    elif verb == "inspect" and item in {"market books", "sales", "sales slips"}:
        from .exchange import books

        books(w, n)
    elif verb == "inspect":
        document(w, n, item)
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
        if verb == "challenge" and any(o.person == n and o.subject == "election" for o in c.orders):
            c.votes[n] = 1
    elif verb in {"support", "oppose"}:
        case = next((o for o in c.orders if o.town == t and o.person == target), None)
        if not case or n in case.support + case.opposition:
            raise Invalid("There is no new vote here for that claim.")
        testify(w, case, n, verb == "support")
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
        _repair(w, n)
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
        evidence = 0
        if verb == "free":
            if target not in c.imprisoned:
                raise Invalid("No such prisoner.")
            del c.imprisoned[target]
            evidence = c.sentences.pop(target, 0)
        else:
            evidence = fresh_evidence(w, n, target)
            if not evidence:
                raise Invalid("You lack new evidence for this allegation.")
            if verb != "arrest" and c.leaders[t]:
                c.suspicion.setdefault(c.leaders[t], {})[target] = evidence
        source = w.emit(
            n,
            "justice",
            f"{n} acts to {verb} {target}.",
            public=True,
            urgent=target == w.player,
            causes=[evidence],
        )
        if verb == "arrest":
            hold(w, target, source)
            c.adjudicated[evidence] = source
    elif verb in {"threaten", "raid"}:
        begin(w, n, target or item, verb == "raid")
    else:
        incident(w, n, verb, target)
    return True


def hold(w: World, n: str, source: int) -> None:
    """One day from the actual ruling, independent of the time of day."""
    c = w.civic
    c.imprisoned[n] = w.at + DAY
    c.sentences[n] = source
    if n in w.tasks:
        from .activities import stop

        task = stop(w, n)
        w.emit(
            n,
            "interruption",
            f"Custody stops {n}'s {task.verb}.",
            causes=[source, task.cause],
            urgent=True,
        )


def release(w: World) -> None:
    c = w.civic
    for n, until in sorted(c.imprisoned.items()):
        if until <= w.at:
            del c.imprisoned[n]
            w.emit(n, "release", f"{n} is free to go.", public=True, causes=[c.sentences.pop(n, 0)])


def daily(w: World) -> None:
    c = w.civic
    if w.day % 7:
        return
    for t in w.towns:
        locals_ = local(w, t)
        for post in ("chair", "delegate"):
            if _office(w, t, post) not in eligible(w, t):
                elect(w, t, c.service.get(post + " " + t, 0), post)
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
            candidates = [n for n in eligible(w, t) if n not in (w.player, chair)]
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
