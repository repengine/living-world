"""Rights, public decisions and contests. A position never acts in its own name."""

from __future__ import annotations

from ..domain.accounts import consume, endow, transfer
from ..domain.presence import at_service, capable_adult, together
from ..domain.state import DAY, H, Hearing, Invalid, Task, World
from ..domain.ties import remember
from . import freight, geography, mandates, relationships, tenders, timing
from .conflict import begin as begin
from .conflict import corps, incident
from .conflict import in_reach as in_reach
from .decisions import Ask, disabled, weigh
from .offices import elect, eligible, handover, local, officeholder, willing_candidate
from .proposals import Submit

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


def fresh_evidence(w: World, witness: str, suspect: str) -> int:
    """The same incident cannot support consecutive sentences, even via a second witness."""
    incident = w.civic.suspicion.get(witness, {}).get(suspect, 0)
    return 0 if incident in w.civic.adjudicated else incident


def successor(w: World, n: str) -> str:
    """A recorded right passes through successive estates until extinguished."""
    while n in w.people and not w.people[n].alive:
        n = w.society.estates.get(n, "")
    return n


def nominate(w: World, n: str, candidate: str, subject: str = "") -> None:
    p = w.people[n]
    c = w.civic
    eligible_titles = [
        key
        for key, post in c.concessions.items()
        if post.town == p.town
        and (not subject or key == subject)
        and (n == c.custody.get(key) or p.skills.get(post.skill, 0) > 0)
    ]
    if len(eligible_titles) != 1 or not capable_adult(w, p.town, n):
        raise Invalid("Identify a local concession you hold or work on.")
    key = eligible_titles[0]
    post = c.concessions[key]
    holder = c.custody[key]
    if any(o.subject == key for o in c.hearings):
        raise Invalid("A nomination is already open.")
    others = [
        k for k in eligible(w, p.town) if k != holder and w.people[k].skills.get(post.skill, 0) > 0
    ]
    if not candidate and n == holder and others:
        candidate = max(others, key=lambda k: w.people[k].skills[post.skill] + p.reputation.get(k, 0))
    if candidate not in others:
        raise Invalid("Name another experienced local worker.")
    petition(w, n, key, candidate)


def entitled(w: World, o: Hearing, n: str) -> bool:
    return (
        n in o.informed
        and capable_adult(w, o.town, n)
        and at_service(w, n, "council")
        and n not in o.support + o.opposition
    )


def procedure(w: World, t: Task, *, starting: bool = False) -> None:
    """The paper, office and person addressed must still be the same at delivery."""
    n, verb, k = t.actor, t.verb, t.target
    town = w.people[n].town
    if verb in {"arrest", "free", "steal"} and not together(w, n, k):
        raise Invalid("That person is out of reach.")
    if verb in {"arrest", "free", "mint", "retire", "divert"} and n != w.civic.leaders[town]:
        raise Invalid("The mandate belongs to someone else.")
    if verb == "reserve":
        service = geography.venue(w, t)
        if not at_service(w, n, service):
            raise Invalid(f"Go to the {service}'s place of business.")
    if verb == "donate" and not at_service(w, n, "market"):
        raise Invalid("Visit the market to make a contribution.")
    if verb not in geography.FILINGS and verb not in {"tax", "toll"}:
        return
    if verb == "petition" and t.item == "supply":
        if not together(w, n, k) or k in w.tasks or k != freight.authorized(w, town):
            raise Invalid("The serving delegate is unavailable for a direct approach.")
        return
    if not at_service(w, n, "council"):
        raise Invalid("Go to the council's place of business.")
    if verb in {"support", "oppose"}:
        case = next((o for o in w.civic.hearings if o.person == k and entitled(w, o, n)), None)
        from .timing import MINUTES

        remaining = MINUTES[verb] * 60 if starting else t.due if w.suspended.get(n) is t else 0
        if not case or t.agreement and case.source != t.agreement or w.at + remaining > case.due:
            raise Invalid("There is no time to file a new vote here for that claim.")
        t.agreement = case.source
    if verb == "denounce":
        recipient = w.civic.leaders[town]
        if (
            not recipient
            or not capable_adult(w, town, recipient)
            or not at_service(w, recipient, "council")
            or not starting
            and t.proof != recipient
        ):
            raise Invalid("No serving chair here to receive the report.")
        t.proof = recipient
    if verb == "audit" and starting:
        t.locks = ["record:" + town + ":treasury"]


def closing(o: Hearing) -> int:
    from .timing import MINUTES

    return o.due - 60 * max(MINUTES["support"], MINUTES["oppose"])


def statements(w: World, o: Hearing, ask: Ask, *, submit: Submit) -> None:
    """Only residents who learned of the motion can choose to spend time on it."""

    principals = {o.respondent, w.player, w.civic.custody.get(o.subject, "")}
    if o.subject == "grain":
        principals.add(officeholder(w, o.town, "delegate"))
    for n in o.informed:
        if n in principals or n in w.tasks or n in w.suspended or not entitled(w, o, n):
            continue
        p = w.people[n]
        bond = p.bonds.get(o.person)
        regard = bond.trust + bond.gratitude - bond.resentment if bond else 0
        evidence = fresh_evidence(w, n, o.respondent) if o.subject == "complaint" else 0
        if not regard and not evidence:
            continue
        motive = f"{o.person} seeks a hearing on {o.subject}. "
        motive += (
            "I have evidence against the respondent."
            if evidence
            else ("I trust the sponsor." if regard > 0 else "I resent the sponsor.")
        )
        choice, event = weigh(
            w,
            n,
            motive + " I would need two minutes to testify.",
            {
                "abstain": 5 + p.hunger + p.thirst,
                "support": regard + 12 * bool(evidence),
                "oppose": -regard,
            },
            ask,
            kind="testimony decision",
            causes=(o.source, evidence),
        )
        if choice != "abstain":
            submit(w, Task(actor=n, verb=choice, target=o.person, agreement=o.source, decision=event))


def testify(w: World, o: Hearing, n: str, agree: bool) -> None:
    if not entitled(w, o, n) or w.at > o.due:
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
    if not capable_adult(w, town, n):
        raise Invalid("A local adult in a position to attend must bring the claim.")
    merchant = officeholder(w, town, "delegate")
    # A direct approach can secure a voluntary order before the hearing. Public
    # motions remain available when consent was denied, missing, or withdrawn.
    if subject == "supply":
        if target != merchant or merchant == n or not capable_adult(w, town, merchant):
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
    survey = c.surveys.get(subject)
    grant = c.concessions.get(subject)
    if survey and (
        survey.settled or subject not in c.records or w.economy.fields[survey.parcel].town != town
    ):
        raise Invalid("There is no open local survey on file.")
    if grant and (
        town != grant.town
        or target not in eligible(w, town)
        or not w.people[target].skills.get(grant.skill, 0)
    ):
        raise Invalid("A local worker is required.")
    if (
        not survey
        and not grant
        and subject
        not in {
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
        }
    ):
        raise Invalid(
            "Name a claim about accounts, a delegate, purchase, pasture, relief, water, grain, a road, an election, a levy or a complaint."
        )
    chair = c.leaders[town]
    if subject == "delegate" and (target == merchant or target not in eligible(w, town)):
        raise Invalid("Propose a different eligible adult as market delegate.")
    if subject == "complaint" and target not in w.people:
        raise Invalid("Name the person to answer this complaint.")
    if not grant and subject not in {"complaint", "delegate"}:
        target = ""
    for o in c.hearings:
        if (
            o.subject == subject
            and o.town == town
            and o.respondent == target
            and subject != "relief"
            and not grant
            and not survey
        ):
            testify(w, o, n, True)
            return
    if any(o.person == n for o in c.hearings):
        raise Invalid("One hearing at a time per petitioner.")
    incumbent = c.custody[subject] if grant else merchant if subject == "delegate" else chair
    due = w.at + 2 * DAY
    text = {
        "delegate": f"nominates {target} to replace {merchant or 'the absent merchant'} as delegate. A refusal leaves the current appointment unchanged",
        "election": "seeks a fresh election. A successful recall removes the chair even if the post remains vacant",
        "purchase": "asks the chair to buy grain from public funds",
        "accounts": "seeks disclosure of the public and market accounts",
    }.get(subject, "requests a hearing about " + subject)
    if grant:
        text = f"nominates {target} to command the {grant.name}"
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
    c.hearings.append(
        Hearing(
            person=n,
            respondent=target,
            town=town,
            subject=subject,
            due=due,
            source=source,
            informed=list(w.events[-1].audience),
            support=[n],
            incumbent=incumbent,
        )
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


def hearing(w: World, o: Hearing, ask: Ask = disabled, *, submit: Submit) -> None:
    c = w.civic
    t = o.town
    c.hearings.remove(o)
    chair = c.leaders[t]
    subject = o.subject
    residents = eligible(w, t)
    attending = [k for k in residents if at_service(w, k, "council") and k not in w.tasks]
    review = subject in {"election", "accounts", "delegate", "complaint"}
    speaker = chair
    conflicted = {o.person, o.respondent, o.incumbent, chair, officeholder(w, t, "delegate")}
    if review or speaker not in attending or speaker == w.player:
        speaker = next((k for k in attending if k != w.player and k not in conflicted), "")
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
    support = [k for k in o.support if k in residents]
    opposition = [k for k in o.opposition if k in residents]
    backing = len(support) - len(opposition)
    documented = subject in c.records and any(
        w.people[k].readings.get(subject) == c.records[subject] for k in support
    )
    granted = backing >= 2 or documented and backing > 0
    consent = chair in attending and chair not in opposition and (chair != w.player or chair in support)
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
    if survey := c.surveys.get(subject):
        field = w.economy.fields[survey.parcel]
        if (
            granted
            and documented
            and not survey.settled
            and field.town == t
            and successor(w, survey.prior) == o.person
            and successor(w, survey.recorded) == field.owner
        ):
            field.owner = o.person
            survey.settled = vote
            effect = f"The disputed strips pass to {o.person}."
    elif grant := c.concessions.get(subject):
        holder = c.custody[subject]
        candidate = o.respondent
        agreed = (
            not holder
            or holder in support
            or (
                holder != w.player
                and holder not in o.opposition
                and holder in attending
                and w.people[holder].age >= 60
                and w.people[holder].reputation.get(candidate, 0) >= 0
            )
        )
        willing = candidate in support or (
            candidate != w.player
            and candidate not in o.opposition
            and candidate in attending
            and w.people[candidate].traits.get("risk", 50) >= 35
        )
        if (
            agreed
            and willing
            and backing > 0
            and candidate in residents
            and holder == o.incumbent
            and grant.town == t
            and w.people[candidate].skills.get(grant.skill, 0)
        ):
            c.custody[subject] = candidate
            grant.authority = vote
            c.records[subject] = (
                f"The {grant.name} is under {candidate}'s command. Its crew may nominate a successor."
            )
            effect = f"{candidate} takes command of the {grant.name} and can earn a share for completed work."
        else:
            effect = "The nomination lacks consent or support."
    elif granted and subject == "grain":
        merchant = officeholder(w, t, "delegate")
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
        if o.incumbent != officeholder(w, t, "delegate"):
            effect = "The office has already changed hands. A fresh motion is needed."
        elif (
            candidate in residents
            and candidate not in opposition
            and (candidate in support or willing_candidate(w, candidate, "delegate"))
        ):
            handover(w, t, "delegate", candidate, vote)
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
            freight.purchase(w, chair, vote, submit=submit)
            effect = f"{chair} began arranging a grain shipment from public funds."
        except Invalid as exc:
            effect = str(exc)
    elif granted and subject == "levy":
        c.rate[t] = max(0, c.rate[t] - 1)
        effect = f"The weekly levy falls to {c.rate[t]} coins."
    elif granted and subject == "road":
        from .publicworks import commission

        effect = commission(w, chair, vote, "repair road", ask, submit=submit)
    elif granted and subject == "relief":
        if w.treasury[t] < 12:
            unfunded = subject == "relief"
            effect = "The treasury cannot cover the proposal."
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
        c.custody[key] = officeholder(w, t, "delegate" if subject == "grain" else "chair")
        c.records[key] = f"Day {w.day}, {subject}. {effect}"
        c.service[key] = report


def reserve(w: World, n: str, enabled: bool, source: int = 0) -> None:
    town = w.people[n].town
    if w.civic.leaders[town] != n or n not in eligible(w, town) or not at_service(w, n, "council"):
        raise Invalid(
            "Only the local chair can change the order of water use. You can petition for water."
        )
    rule = "water " + town
    from .sources import priority

    if bool(priority(w, town)) == enabled:
        return
    text = "reserves drinking water ahead of work" if enabled else "restores open access to the spring"
    # Only unstarted rounds count.
    first_day = w.day + int(w.at % DAY >= timing.DRINKS[0] * H)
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
    if item in geography.BOOKS:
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


def perform(w: World, task: Task, *, submit: Submit) -> None:
    from .timing import POSTURES

    if task.verb not in POSTURES:
        task.require_completion(w)
    n, verb, item, target, units = task.actor, task.verb, task.item, task.target, task.units
    if verb not in VERBS:
        raise Invalid("Unknown civic activity.")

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
    } and n not in eligible(w, t):
        raise Invalid("The official is unable to act.")
    if verb == "resign":
        if item not in {"chair", "delegate"} or officeholder(w, t, item) != n:
            raise Invalid("You can resign only from an office you hold.")
        source = w.emit(n, "resignation", f"{n} resigns as {item}.", public=True)
        elect(w, t, source, item)
    elif verb == "reserve" and item in {"relief", "freeze relief"}:
        mandates.meals(w, t, n, target, units, withdraw=item == "freeze relief")
    elif verb == "reserve" and item in {"payroll", "staff", "freeze payroll", "freeze staff"}:
        public = item.endswith("staff")
        if item.startswith("freeze"):
            mandates.revoke(w, t, n, public)
        else:
            mandates.renew(w, t, n, days=units, public=public)
    elif verb == "reserve" and item in {"share", "hold"}:
        if w.economy.markets[t].delegate != n or not capable_adult(w, t, n):
            raise Invalid("Only the serving delegate may offer market meals.")
        if item == "hold":
            w.economy.markets[t].meal_offer = 0
        w.signatures["meal offer " + t] = n if item == "share" else "-" + n
        action = (
            "offers up to one portion in eight to residents who cannot pay"
            if item == "share"
            else "withdraws the offer of market meals"
        )
        w.emit(n, "meal offer", f"{n} {action} in {t}.", public=True)
    elif verb == "reserve" and item in {"trade", "suspend"}:
        tenders.mandate(w, n, item == "trade")
    elif verb == "reserve" and item in {"grain", "cancel"}:
        freight.commission(w, n, item == "grain")
    elif verb == "reserve":
        if item not in {"water", "abolish"}:
            raise Invalid("Choose reserve water or reserve abolish.")
        reserve(w, n, item == "water")
    elif verb == "nominate":
        nominate(w, n, target, item)
    elif verb == "inspect" and item in geography.BOOKS:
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
        if item in c.concessions:
            raise Invalid("Use a crew nomination for the lease.")
        petition(w, n, item, target)
        if verb == "challenge" and any(o.person == n and o.subject == "election" for o in c.hearings):
            c.votes[n] = 1
    elif verb in {"support", "oppose"}:
        case = next((o for o in c.hearings if o.town == t and o.person == target), None)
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
        raise Invalid("Schedule the work at the crossing before claiming its result.")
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
        if (
            target == n
            or target not in local(w, t)
            or (verb != "denounce" and not together(w, n, target))
        ):
            raise Invalid("That person is not here.")
        if verb == "steal":
            transfer(w, target, n, item or "food", units)
            from ..mechanics import attempt

            check = attempt(
                w,
                "conceal a taking",
                p.skills.get("stealth", 0),
                w.people[target].skills.get("watch", 0),
                ("The owner does not notice.", "The owner notices.", "The owner identifies the thief."),
                int(target in w.tasks),
                stream="theft:" + n,
            )
            observed = check.result != "success"
            check.delta = f"{units} {item or 'food'} transferred. " + check.delta
            e = w.emit(
                n,
                "theft",
                f"{n} takes {units} {item} from {target}.",
                audience=[n, target] if observed else [n],
                check=check,
                changes={item or "food": units},
                urgent=observed and target == w.player and w.edition == "E2",
            )
            if observed:
                c.suspicion.setdefault(target, {})[n] = e
                relationships.react(w, target, n, "theft", e)
            return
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
        incident(w, n, verb, target, submit=submit)


def hold(w: World, n: str, source: int) -> None:
    """One day from the actual ruling, independent of the time of day."""
    c = w.civic
    c.imprisoned[n] = w.at + DAY
    c.sentences[n] = source
    if n in w.tasks:
        from .occupation import stop

        stop(w, n, reason=f"Custody stops {n}'s {w.tasks[n].verb}.", source=source)


def release(w: World) -> None:
    c = w.civic
    for n, until in sorted(c.imprisoned.items()):
        if until <= w.at:
            del c.imprisoned[n]
            w.emit(n, "release", f"{n} is free to go.", public=True, causes=[c.sentences.pop(n, 0)])


def daily(w: World, ask: Ask = disabled, *, submit: Submit) -> None:

    c = w.civic
    if w.day % 7:
        return
    for t in w.towns:
        locals_ = local(w, t)
        for post in ("chair", "delegate"):
            if officeholder(w, t, post) not in eligible(w, t):
                elect(w, t, c.service.get(post + " " + t, 0), post)
        chair = c.leaders[t]
        if chair not in locals_ or chair in c.imprisoned:
            continue
        deciding = (
            chair != w.player
            and chair not in w.tasks
            and chair not in w.suspended
            and at_service(w, chair, "council")
        )
        if deciding:
            if w.edition == "E2":
                leader = w.people[chair]
                rate = int(
                    w.treasury[t] < 125
                    and leader.traits.get("diligence", 50) >= 60
                    and w.economy.stock[t + " market"].get("food", 0) > len(locals_) * 3
                )
                if rate != c.toll[t]:
                    submit(w, Task(actor=chair, verb="toll", item="" if rate else "abolish"))
            levy = c.rate[t]
            if w.treasury[t] > 500:
                levy = max(1, levy - 1)
            elif w.treasury[t] < 200:
                levy = min(9, levy + 1)
            if levy != c.rate[t]:
                submit(w, Task(actor=chair, verb="tax", units=levy))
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
                w.emit(
                    n,
                    "tax",
                    f"The collector takes {levy} coins from your purse.",
                    changes={"coins": -levy},
                    audience=[n],
                )
        c.mandate[t] = max(
            0, min(100, c.mandate[t] + int(bool(collected) and c.rate[t] <= 6) - resisted)
        )
        statement = w.emit(
            chair,
            "accounts",
            f"The levy raised {collected} coins in {t}. {resisted} collections failed.",
            public=True,
            changes={"coins": collected, "withheld": resisted},
        )
        if c.mandate[t] < 25 and not any(o.town == t for o in c.hearings):
            for k in eligible(w, t):
                if (
                    k in (w.player, chair)
                    or k in w.tasks
                    or k in w.suspended
                    or not at_service(w, k, "council")
                ):
                    continue
                person = w.people[k]
                ambition = person.traits.get("ambition", 50)
                loyalty = person.traits.get("loyalty", 50)
                choice, basis = weigh(
                    w,
                    k,
                    f"The accounts show {resisted} resisted payments under {chair}.",
                    {
                        "keep the chair": loyalty + person.reputation.get(chair, 0),
                        "petition for an election": ambition + resisted,
                    },
                    ask,
                    kind="recall decision",
                    causes=(statement,),
                )
                if choice == "petition for an election":
                    submit(w, Task(actor=k, verb="petition", item="election", decision=basis))
                    break
        if not deciding:
            continue
        if len(w.towns) == 2 and not c.army and w.day - c.last_war > 180:
            # A commander needs both a perceived wrong and willing, provisioned people.
            rival = next(k for k in w.towns if k != t)
            grievances = c.suspicion.get(chair, {})
            if (
                any(w.people[k].town == rival for k in grievances)
                and w.people[chair].traits.get("risk", 0) > 65
                and len(corps(w, t)) >= 3
            ):
                submit(
                    w,
                    Task(actor=chair, verb="raid", target=rival, cause=c.service.get("chair " + t, 0)),
                )
