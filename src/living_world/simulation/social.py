"""Personal responses, attributed reports, invitations and their consequences."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain import Invalid, development
from ..domain.invariants import ADULT, FAMILY
from ..domain.knowledge import Concern, Evidence, learn, observed, withdraw
from ..domain.presence import together
from ..domain.resources import Batch
from ..domain.state import H, Task
from ..domain.ties import Offer, Report, bond, bounded, remember
from ..mechanics import draw
from . import kin, projects
from .proposals import Submit

if TYPE_CHECKING:
    from ..domain.state import World
    from .decisions import Ask


def react(w: World, n: str, other: str, kind: str, event: int) -> None:
    """Only the named observer updates their own view. No shared opinion pool."""
    if not event or event > w.serial or other not in w.people or n == other or n not in w.people:
        raise Invalid("An interpretation needs two people and its evidence")
    if not observed(w, n, event):
        return
    p = w.people[n]
    b = bond(p, other)
    if event <= b.last:
        return
    if b.first_day < 0:
        b.first_day = w.day
    if kind == "conversation":
        # Observation already retained the attributed words. Repetition cannot
        # buy friendship or erase the evidence behind an earlier judgment.
        if p.contacts.get(other, -1) < w.day:
            b.familiarity = min(100, b.familiarity + 1)
        p.contacts[other] = w.day
        return
    routine = (
        kind in {"care", "aid", "repayment", "teaching"} and b.kind == kind and w.day - b.last_day < 7
    )
    b.familiarity = min(100, b.familiarity + 1)
    b.last, b.last_day, b.kind = event, w.day, kind
    b.shared += 1
    p.contacts[other] = w.day
    if routine:
        # The record still identifies the last contact. Daily feeding by the same
        # parent should not create a new obligation or rumour at each meal.
        return
    if n != w.player:
        development.interaction(p, other, event, w.at, kind)
    warmth = p.traits.get("empathy", 50) // 20
    loyalty = p.traits.get("loyalty", 50) // 20
    pride = p.traits.get("pride", 50) // 20
    weight = 0
    if kind in {"aid", "care", "teaching", "repayment", "kept"}:
        weight = 6 + loyalty
        b.gratitude = min(100, b.gratitude + 4 + warmth)
        if kind in {"aid", "care"}:
            b.obligation = min(100, b.obligation + 1)
            b.affection = bounded(b.affection + 3 + warmth)
        if kind == "teaching":
            b.respect = bounded(b.respect + 6)
        b.resentment = max(0, b.resentment - 2 - warmth)
    elif kind == "gift" and b.resentment == 0:
        b.affection = bounded(b.affection + max(1, warmth))
    elif kind in {"harm", "theft", "betrayal", "refusal", "lie"}:
        weight = -(
            3 + pride if kind == "refusal" else 14 + pride + (loyalty if kind == "betrayal" else 0)
        )
        if kind in {"lie", "betrayal", "theft"}:
            weight -= p.customs.get("fairness", 50) // 25
        b.resentment = min(100, b.resentment - weight)
        b.affection = bounded(b.affection + weight // 2)
        b.remembered_harm = event
        if b.hostility_since < 0:
            b.hostility_since = w.day
    elif kind == "impeded":
        # The observer saw an attempt. A disappointed dependent may blame necessity
        # or still hold a grudge. They do not automatically infer a betrayal.
        weight = -max(0, pride - warmth)
        b.resentment = min(100, b.resentment - weight)
    elif kind in {"work", "visit", "gather"}:
        # Mere company cannot erase a betrayal or buy unlimited trust.
        goodwill = 1 + int(p.traits.get("sociability", 50) > 60)
        if b.affection < 45 and b.resentment < 25:
            b.affection += goodwill
        if kind == "work" and b.respect < 40:
            b.respect += 1
        if b.trust < 25 and b.resentment < 10:
            weight = 1
    b.trust = bounded(b.trust + weight)
    if not b.resentment:
        b.hostility_since = -1
    p.reputation[other] = bounded(p.reputation.get(other, 0) + weight)
    text = f"I experienced {kind} from {other}."
    if w.events and w.events[-1].number == event and n in w.events[-1].audience:
        text = w.events[-1].text
    remember(p, w.at, event, kind, text, other, milestone=kind in {"theft", "betrayal", "harm"})
    if kind in {"theft", "harm", "betrayal", "lie"}:
        p.concerns[other] = Concern(
            event=event,
            kind=kind,
            day=w.day,
            due=w.day + 7 + int(p.traits.get("pride", 50) < 50) * 7,
            text=text,
        )
    if kind in {"theft", "harm", "betrayal", "care", "aid", "repayment", "teaching", "kept"}:
        learn(
            p,
            other,
            kind,
            Evidence(
                event=event,
                origin=event,
                at=w.at,
                author=n,
                via="observation",
                statement=text,
                confidence=100,
            ),
        )
        p.hear(
            Report(
                subject=other, kind=kind, source=n, heard=event, origin=event, day=w.day, confidence=100
            )
        )


def check_pair(w: World, n: str, k: str) -> None:
    if not k or k not in w.people or not together(w, n, k) or k in w.civic.imprisoned:
        raise Invalid("The other person must be here and available")


def speak(w: World, t: Task, ask: Ask) -> None:
    """Words belong to the speaker. A listener may decline. Attendance proves contact alone."""
    from .decisions import speech

    n, k = t.actor, t.target
    check_pair(w, n, k)
    if t.participants != [k] or not t.words or k == w.player:
        raise Invalid("An exchange needs two available people and their own words.")
    event = w.emit(n, "speech", f"{n} says to {k}, “{t.words}”", audience=[k, n], counterparty=k)
    answer = speech(w, k, n, t.words, ask, observed=t.observed_reply)
    reply = w.emit(k, "reply", f"{k} says, “{answer}”", audience=[k, n], causes=[event], counterparty=n)
    react(w, k, n, "conversation", event)
    react(w, n, k, "conversation", reply)


def select_report(w: World, n: str, listener: str, subject: str, verb: str) -> Report:
    """The speaker can select only a claim they remember and can still pass on."""
    p = w.people[n]
    claims = [a for a in reversed(p.reports.values()) if a.subject == subject]
    selected = next(
        (
            r
            for r in claims
            if (
                listener in r.passed and not r.corrected and r.invented
                if verb == "correct"
                else (
                    listener in r.passed and listener not in r.updated
                    if r.corrected
                    else listener not in r.passed
                )
            )
        ),
        None,
    )
    if selected is None:
        raise Invalid("No such report available to pass on")
    return selected


def bind_report(w: World, t: Task, *, starting: bool = False) -> None:
    if t.verb not in {"correct", "gossip", "accuse"}:
        return
    if not t.item or t.item not in w.people or t.item in {t.actor, t.target}:
        raise Invalid("Name a third person as the subject")
    if t.verb == "accuse":
        return
    known = select_report(w, t.actor, t.target, t.item, t.verb)
    if starting:
        t.agreement = known.heard
    elif t.agreement != known.heard:
        raise Invalid("The original report is no longer available.")


def _tell(w: World, n: str, listener: str, subject: str, verb: str) -> None:
    p, q = w.people[n], w.people[listener]
    if verb == "accuse":
        # A deliberate unsupported allegation. It never creates a theft or eyewitness.
        event = w.emit(
            n, "allegation", f"{n} alleged that {subject} had stolen something.", audience=[n, listener]
        )
        a = Report(
            subject=subject,
            kind="theft",
            source=n,
            heard=event,
            origin=event,
            day=w.day,
            confidence=65,
            invented=True,
        )
        p.hear(a)
    else:
        a = select_report(w, n, listener, subject, verb)
        if verb == "correct":
            if not any(r.origin == a.origin and not r.corrected for r in q.reports.values()):
                raise Invalid("That accusation is no longer known")
            a.corrected = w.emit(
                n,
                "retraction",
                f"{n} retracted the accusation against {subject}.",
                audience=[n, listener],
                causes=[a.origin],
            )
        if a.corrected:
            prior = next(
                (r for r in q.reports.values() if r.origin == a.origin and not r.corrected), None
            )
            if not prior:
                raise Invalid("That person has no outstanding version of this claim")
            correction = w.emit(
                n,
                "correction",
                f"{n} told {listener} that the claim about {subject} was withdrawn.",
                audience=[n, listener],
                causes=[a.corrected, prior.heard],
            )
            a.updated.append(listener)
            prior.corrected = correction
            withdraw(q, a.origin, correction)
            q.reputation[subject] = bounded(q.reputation.get(subject, 0) - prior.weight)
            if a.invented:
                react(w, listener, n, "lie", correction)
            remember(q, w.at, correction, "correction", f"{n} withdrew a claim about {subject}.", n)
            return
        if any(r.origin == a.origin for r in q.reports.values()):
            raise Invalid("That report is already known")
        event = w.emit(
            n,
            "testimony",
            f"{n} passed on a report of {a.kind} by {subject}.",
            audience=[n, listener],
            causes=[a.heard],
        )
    a.passed.append(listener)
    credibility = q.bonds[n].trust if n in q.bonds else 0
    confidence = max(0, min(a.confidence - 10, 50 + credibility // 2))
    weight = confidence // 12 * (-1 if a.kind in {"harm", "theft", "betrayal"} else 1)
    claim = Report(
        subject=subject,
        kind=a.kind,
        source=n,
        origin=a.origin,
        heard=event,
        day=w.day,
        confidence=confidence,
        weight=weight,
    )
    q.hear(claim)
    q.reputation[subject] = bounded(q.reputation.get(subject, 0) + weight)
    report = f"{n} reported {a.kind} by {subject}."
    learn(
        q,
        subject,
        a.kind,
        Evidence(
            event=event,
            origin=a.origin,
            at=w.at,
            author=n,
            via="report",
            statement=report,
            confidence=confidence,
        ),
    )
    remember(q, w.at, event, "report", report, n, via="report", source=n)


def dispute(w: World, n: str, listener: str, subject: str) -> None:
    """A conflicting account can cause doubt without rewriting the incident."""
    q = w.people[listener]
    subject = subject or n
    view = q.beliefs.get(subject + " / theft")
    if subject not in w.people:
        raise Invalid("Name a person whose conduct you mean to defend.")
    text = f"{n} disputes the accusation against {subject}."
    event = w.emit(n, "denial", text, audience=[n, listener], channel="report")
    if view and any(e.author == n and not e.supports for e in view.evidence):
        return
    trust = q.bonds[n].trust if n in q.bonds else 0
    if view and view.status != "contested":
        for report in q.reports.values():
            if (
                report.subject == subject
                and report.kind == "theft"
                and report.source != listener
                and not report.corrected
            ):
                pending = report.weight
                report.weight = int(pending / 2)
                q.reputation[subject] = bounded(q.reputation.get(subject, 0) - pending + report.weight)
    learn(
        q,
        subject,
        "theft",
        Evidence(
            event=event,
            origin=event,
            at=w.at,
            author=n,
            via="report",
            statement=text,
            supports=False,
            confidence=max(10, min(90, 45 + trust // 2)),
        ),
    )
    remember(q, w.at, event, "denial", text, n, via="report", source=n)


def find(w: World, n: str, k: str) -> Offer | None:
    return next((a for a in w.society.offers if {n, k} == {a.actor, a.target}), None)


def _offer(w: World, n: str, k: str, kind: str, item: str, units: int) -> None:
    from .production import TASKS

    p, q = w.people[n], w.people[k]
    if find(w, n, k) or p.refusal_until.get(k, 0) > w.day:
        raise Invalid("An existing request or refusal still stands")
    if kind in FAMILY and not kin.eligible(w, n, k, kind, item):
        raise Invalid("Not an eligible family arrangement")
    if kind == "pledge" and (not item or item not in p.inventory and item != "coins"):
        raise Invalid("Name the promised goods or coins")
    if kind == "project" and (
        item not in TASKS.union({"supper"}) - {"home", "guard", "service", "trade", "haul"}
        or min(p.age, q.age) < 12
        or units != 1
    ):
        raise Invalid("Choose work that both participants can undertake")
    terms = f"{units} {item}" if kind == "pledge" else item if kind in {"adopt", "project"} else ""
    if kind == "project" and item == "supper":
        if not p.inventory.get("grain"):
            raise Invalid("You need grain to offer a shared supper")
        terms = f"supper with one grain from {n}, one fuel and cooking by {k}, sharing the food"
    plot = owner = beneficiary = ""
    if kind == "project" and item == "till":
        selected = projects.field(w, n, k)
        if not selected:
            raise Invalid("Choose a planted field open to both volunteers.")
        plot, owner, beneficiary = selected
        terms = f"successive unpaid days tending {plot} for {beneficiary}, {n} first"
    elif kind == "project" and item != "supper":
        terms = f"one {item} shift each, pooling and dividing the output equally"
    request = {
        "adopt": f"asked {k} for permission to adopt {item}",
        "partner": f"asked {k} to become partners",
        "family": f"asked {k} to plan for a child",
        "pledge": f"offered to bring {terms} to {k} within three days of acceptance",
        "project": f"proposed {terms} with {k} to be finished within three days of acceptance",
        "gather": f"invited {k} to join a gathering",
        "visit": f"asked {k} for a visit",
    }[kind]
    event = w.emit(
        n,
        "invitation",
        f"{n} {request}. The offer lasts four days.",
        audience=[n, k],
        causes=[p.bonds[k].last if k in p.bonds else 0],
        urgent=True,
    )
    w.society.offers.append(
        Offer(
            actor=n,
            target=k,
            kind=kind,
            item=item,
            units=units,
            event=event,
            expires=w.day + 4,
            town=p.town,
            site=p.site,
            plot=plot,
            landlord=owner,
            beneficiary=beneficiary,
        )
    )


def _ready(w: World, n: str) -> bool:
    p = w.people[n]
    return (
        p.alive
        and not p.away
        and p.labor > 0
        and n not in w.travel
        and n not in w.civic.imprisoned
        and n not in w.tasks
        and n not in w.suspended
    )


def _response(w: World, n: str, k: str, accept: bool, *, submit: Submit) -> None:
    a = find(w, n, k)
    if not a or a.accepted or w.day >= a.expires:
        raise Invalid("No current invitation")
    if n == a.actor and not accept:
        w.society.offers.remove(a)
        w.emit(
            n,
            "withdrawal",
            f"{n} withdrew the {a.kind} proposal to {k}.",
            audience=[n, k],
            causes=[a.event],
        )
        return
    if n != a.target:
        raise Invalid("Only the invited person can agree")
    if accept and not projects.eligibility(w, a):
        raise Invalid("The field is no longer available.")
    if accept and (w.people[n].town != a.town or w.people[n].site != a.site):
        raise Invalid("This was proposed for a different settlement")
    if accept and a.kind in FAMILY and not kin.eligible(w, k, n, a.kind, a.item):
        raise Invalid("Changed circumstances prevent this agreement")
    suffix = " The work is due in three days." if accept and a.kind in {"project", "pledge"} else ""
    outcome = "accepted" if accept else "declined"
    event = w.emit(
        n,
        outcome,
        f"{n} {outcome} {k}'s {a.kind} proposal." + suffix,
        audience=[n, k],
        causes=[a.event],
    )
    if not accept:
        w.people[k].refusal_until[n] = w.day + 90
        w.society.offers.remove(a)
        react(w, k, n, "refusal", event)
        return
    a.accepted = event
    if a.kind in FAMILY:
        w.society.offers.remove(a)
        kin.join(w, a)
    elif a.kind in {"visit", "gather"}:
        w.society.offers.remove(a)
        try:
            submit(w, Task(actor=k, verb="meet", target=n, item=a.kind, agreement=event, cause=event))
        except Invalid as exc:
            w.emit(
                k,
                "meeting deferred",
                f"{n} and {k} were unable to meet. {exc}",
                audience=[n, k],
                causes=[event],
            )
    else:
        a.due = w.day + 3
        if a.kind == "project" and not a.plot:
            a.store = f"joint store {a.event}"
            w.economy.stock[a.store] = {}
        remember(w.people[k], w.at, event, "agreement", f"I owe {a.kind} {a.item} to {n}.", n)
        remember(w.people[n], w.at, event, "agreement", f"{k} agreed to {a.kind} {a.item}.", k)


def give(
    w: World,
    n: str,
    k: str,
    item: str,
    units: int,
    source: int = 0,
    *,
    remaining: int = 0,
    initial: int = 0,
) -> int:
    from ..domain.accounts import transfer

    transfer(w, n, k, item, units)
    text = f"{n} gave {k} {units} {item}." + (f" Still owed {remaining} {item}." if remaining else "")
    actor = bond(w.people[n], k)
    event = w.emit(
        n,
        "part delivery" if remaining else "pledge kept" if source else "aid",
        text,
        movement=w.assistance(n, k, item, units),
        audience=[n, k],
        causes=[source, initial, actor.last],
        changes={item: units},
    )
    from .handoffs import acknowledge

    acknowledge(w, n, k, item, units, event, promised=bool(source), partial=bool(remaining))
    if source and not remaining:
        w.society.kept += 1
    return event


def attendees(w: World, t: Task) -> int:
    n, k = t.actor, t.target
    if not t.agreement or t.item not in {"visit", "gather"}:
        raise Invalid("First agree to a meeting.")
    check_pair(w, n, k)
    t.involve(k, working=False)
    if t.item == "gather":
        for m in w.living():
            if m in {n, k, w.player} or not _ready(w, m) or not together(w, n, m):
                continue
            r = w.people[m]
            if r.age >= 10 and r.traits.get("sociability", 50) + r.reputation.get(n, 0) > 70:
                t.involve(m, working=False)
                if len(t.participants) == 4:
                    break
        return H
    return H // 2


def meet(w: World, t: Task) -> None:
    n, kind, source = t.actor, t.item, t.agreement
    people = [n, *t.participants]
    if not t.participants or t.target not in people or not source:
        raise Invalid("The company has dispersed.")
    activity = w.people[n].pastime
    text = f"{', '.join(people)} met for {activity}."
    event = w.emit(n, kind, text, audience=people, causes=[source])
    for x in people:
        w.people[x].last_exchange = w.day
        for y in people:
            if x != y:
                react(w, x, y, kind, event)
                development.progress(w, x, "companionship", y, event, 1, "We spent time together.")


def _needs_partner(w: World, n: str) -> bool:
    """The person's own supplies, price board and alternatives. No read of a neighbor's purse."""
    p = w.people[n]
    if not p.hunger or p.inventory.get("food"):
        return False
    price = w.economy.markets[p.town].prices.get("food", 1)
    if w.economy.stock[p.town + " market"]["food"] and p.coins >= price:
        return False
    if p.inventory.get("fuel") and any(p.inventory.get(x) for x in ("grain", "fish", "flour")):
        return False
    home = w.economy.homes.get(p.home)
    return not (
        home
        and home.pooled
        and home.town == p.town
        and w.economy.stock[p.home + " pantry"].get("food", 0)
    )


def _contribute(
    w: World,
    n: str,
    k: str,
    verb: str,
    batch: Batch | None,
    charged: int,
    item: str,
    units: int,
    *,
    submit: Submit,
) -> None:

    a = find(w, n, k)
    if not a or not a.accepted or w.day > a.due or n in a.contributions or a.town != w.people[n].town:
        raise Invalid("No outstanding joint work")
    if a.kind == "pledge" and verb == "fulfill" and a.actor == n:
        amount = units if item else a.units - a.delivered
        if item and item != a.item or amount <= 0 or amount + a.delivered > a.units:
            raise Invalid("Deliver only what remains of the agreed item.")
        remaining = a.units - a.delivered - amount
        src = give(
            w,
            n,
            k,
            a.item,
            amount,
            a.accepted,
            remaining=remaining,
            initial=a.receipts[-1] if a.receipts else 0,
        )
        a.delivered += amount
        a.receipts.append(src)
        if remaining:
            return
    elif a.kind == "project" and verb == "contribute":
        before = w.serial
        text = projects.contribute(w, a, batch, charged, n)
        a.contributions[n] = w.emit(
            n,
            "contribution",
            text,
            audience=[n, k],
            causes=[a.accepted, *a.contributions.values(), *range(before + 1, w.serial + 1)],
        )
        if k not in a.contributions:
            if a.item == "supper" and n == a.actor:
                _dispatch(w, a, k, submit=submit)
            return
        output = projects.settle(w, a, success=True)
        details = (" at " + a.plot if a.plot else "") + (
            ". They divided " + ", ".join(f"{qty} {item}" for item, qty in output.items())
            if output
            else ""
        )
        event = w.emit(
            n,
            "joint work",
            f"{k} and {n} finished their {a.item} project{details}.",
            changes=output,
            audience=[n, k] if together(w, n, k) else [n],
            causes=list(a.contributions.values()),
        )
        react(w, k, n, "work", event)
        react(w, n, k, "work", event)
        w.society.kept += 1
        w.society.projects += 1
    else:
        raise Invalid("No such commitment")
    w.society.offers.remove(a)


ADDRESSED = {
    "visit",
    "gather",
    "partner",
    "family",
    "project",
    "pledge",
    "adopt",
    "gossip",
    "separate",
    "deny",
    "accuse",
    "correct",
    "will",
    "forgive",
    "ask about harm",
}

VERBS = ADDRESSED.union(
    {
        "accept",
        "decline",
        "fulfill",
        "contribute",
        "migrate",
        "host",
        "shelter",
        "evacuate",
        "send",
        "relocate",
        "leave",
        "return",
        "contest",
    }
) - {"ask about harm"}


def perform(w: World, t: Task, *, submit: Submit) -> None:
    t.require_completion(w)
    if t.verb not in VERBS:
        raise Invalid("Unknown social activity.")
    n, verb, item, target = t.actor, t.verb, t.item, t.target
    p = w.people[n]
    if verb in {"host", "shelter", "evacuate", "send", "relocate"}:
        kin.lodging(w, n, verb, item, target, submit=submit)
        return
    if verb in {"migrate", "leave", "return"}:
        kin.move(w, n, verb, item, t.units, submit=submit)
    elif verb == "contest":
        kin.contest(w, n, target)
    else:
        if verb != "contribute":
            check_pair(w, n, target)
        if verb == "will":
            kin.bequeath(w, n, target)
        elif verb == "separate":
            kin.separate(w, n, target)
        elif verb in {"gossip", "accuse", "correct"}:
            _tell(w, n, target, item, verb)
        elif verb == "deny":
            dispute(w, n, target, item)
        elif verb == "forgive":
            if target not in p.bonds or not p.bonds[target].resentment:
                raise Invalid("No outstanding resentment")
            b = p.bonds[target]
            event = w.emit(
                n,
                "forgave",
                f"{n} forgave {target}.",
                audience=[n, target],
                causes=[b.remembered_harm, b.last],
            )
            if target in p.concerns:
                p.concerns[target].settled = event
            b.resentment = 0
            b.hostility_since = -1
            b.trust = bounded(b.trust + 3)
            b.last = event
        elif verb in {"fulfill", "contribute"}:
            _contribute(w, n, target, verb, t.batch, t.charged, item, t.units, submit=submit)
        elif verb in {"accept", "decline"}:
            _response(w, n, target, verb == "accept", submit=submit)
        else:
            _offer(w, n, target, verb, item, t.units)


def _family_interest(w: World, n: str) -> int:
    p = w.people[n]
    dependents = sum(x not in p.losses and w.people[x].age < ADULT for x in p.known_children)
    concern = sum(p.debts.values()) - p.coins
    preference = (
        p.traits.get("loyalty", 50)
        + p.traits.get("empathy", 50)
        + p.customs.get("care", 50)
        - p.traits.get("independence", 50)
    ) // 5
    return (
        40
        + preference
        - 19 * dependents
        - 20 * int(concern > 20)
        - p.grief
        - 20 * p.hunger
        - 12 * int(p.age < 21)
        - 30 * int(p.age > 53)
    )


def _willing(w: World, a: Offer) -> bool:
    """Evaluate an invitation from the listener's point of view at response time."""
    p = w.people[a.target]
    k = a.actor
    b = p.bonds.get(k)
    goodwill = (b.trust + b.affection - b.resentment if b else 0) + p.reputation.get(k, 0)
    from .reflection import reserve

    goodwill -= reserve(w, a.target, k)
    if p.danger_since >= 0 or p.town != a.town:
        return False
    if a.kind == "project" and a.item == "supper":
        # A public price and one's own hunger can outweigh a finite personal grudge.
        return bool(
            p.inventory.get("fuel")
            and (goodwill >= 10 or _needs_partner(w, p.name) and goodwill + min(100, p.hunger * 30) > 0)
        )
    if goodwill < -12:
        return False
    if a.kind in FAMILY:
        if not kin.eligible(w, k, p.name, a.kind, a.item):
            return False
        if a.kind == "partner":
            return (
                p.court_after <= w.day
                and p.grief < 25
                and b is not None
                and b.familiarity >= 4
                and w.day - b.first_day >= 90
                and goodwill + p.traits.get("loyalty", 50) // 5 >= 13
                and abs(p.age - w.people[k].age) <= 17
            )
        if a.kind == "family":
            return _family_interest(w, p.name) > 0 and goodwill >= 8
        child = w.people[a.item]
        return (
            child.guardian == p.name
            and goodwill >= 20
            and (p.age > 60 or p.health < 50 or p.hunger > 0 or p.partner == k)
        )
    if a.kind == "pledge":
        return True
    if a.kind == "project":
        if not projects.eligibility(w, a):
            return False
        return (
            p.skills.get(a.item, 0) > 0
            or p.traits.get("curiosity", 50) > 50
            or goodwill + p.customs.get("sharing", 50) >= 60
        )
    return p.traits.get("sociability", 50) + goodwill >= 20 and p.hunger < 3


def attend_offers(w: World, *, answers_only: bool = False, submit: Submit) -> None:
    for a in list(w.society.offers):
        n, k = a.actor, a.target
        if not a.accepted:
            if w.day >= a.expires:
                w.society.offers.remove(a)
                w.emit(
                    n,
                    "expired",
                    f"The {a.kind} invitation from {n} to {k} lapsed.",
                    audience=[n, k],
                    causes=[a.event],
                )
            elif k != w.player and _ready(w, k) and together(w, n, k) and n not in w.civic.imprisoned:
                if n not in w.tasks and w.people[k].site == a.site and w.people[k].town == a.town:
                    submit(
                        w,
                        Task(
                            actor=k,
                            verb="accept" if _willing(w, a) else "decline",
                            target=n,
                            cause=a.event,
                        ),
                    )
            continue
        if answers_only:
            continue
        if a.plot and not projects.eligibility(w, a):
            field = w.economy.fields.get(a.plot)
            harvested = field.harvest_event if field and field.harvest_event > a.accepted else 0
            projects.settle(w, a)
            w.society.offers.remove(a)
            w.emit(
                n,
                "project displaced",
                f"The crop on {a.plot} has already been harvested. The remaining fieldwork is cancelled."
                if harvested
                else f"The rights or season at {a.plot} changed before the work finished.",
                audience=[n, k],
                causes=[a.accepted, *a.contributions.values(), harvested],
            )
            continue
        participants = [n, k] if a.kind == "project" else [n]
        if w.day > a.due:
            projects.settle(w, a)
            w.society.broken += 1
            w.society.offers.remove(a)
            event = w.emit(
                n,
                "broken commitment",
                f"The {a.kind} between {n} and {k} went unfulfilled.",
                audience=[n, k],
                causes=[a.accepted, *a.contributions.values(), *a.impediments.values(), *a.receipts],
                urgent=True,
            )
            for person in participants:
                if a.kind == "project":
                    w.people[person].retry_work[a.item] = w.day + 30
                # A dependent turn that never opened cannot be a refusal.
                if person not in a.contributions and not (
                    person == k and (a.plot or a.item == "supper") and n not in a.contributions
                ):
                    react(
                        w,
                        k if person == n else n,
                        person,
                        "impeded" if person in a.impediments else "betrayal",
                        event,
                    )
            continue
        for person in participants:
            _dispatch(w, a, person, submit=submit)


def _dispatch(w: World, a: Offer, person: str, *, submit: Submit) -> None:
    n, k = a.actor, a.target
    if (
        person == w.player
        or not _ready(w, person)
        or not projects.ready(w, a, person)
        or person in a.contributions
        or a.kind == "pledge"
        and not together(w, n, k)
    ):
        return
    recipient = k if person == n else n
    if (b := w.people[person].bonds.get(recipient)) and b.resentment > 35:
        return
    try:
        from ..domain.state import Task

        submit(
            w,
            Task(
                actor=person,
                verb="contribute" if a.kind == "project" else "fulfill",
                target=recipient,
                cause=a.accepted,
            ),
        )
    except Invalid as exc:
        if person not in a.impediments:
            a.impediments[person] = w.emit(
                person,
                "impediment",
                f"{person} tried to keep their {a.kind}. {exc}",
                audience=[n, k],
                causes=[a.accepted],
            )


def _start(w: World, n: str, verb: str, item: str, target: str, units: int, *, submit: Submit) -> None:

    try:
        submit(w, Task(actor=n, verb=verb, item=item, target=target, units=units))
    except Invalid as exc:
        w.emit(n, "obstacle", f"I could not {verb} with {target}. {exc}")


def _initiative(w: World, n: str, circle: list[str], *, submit: Submit) -> None:
    """A periodic opportunity. Hunger, duty, unresolved injury and taste can all displace it."""
    p = w.people[n]
    neighbors = [
        k for k in circle if together(w, n, k) and k not in w.civic.imprisoned and k not in w.tasks
    ]
    if not neighbors:
        return
    contact = p.traits.get("sociability", 50)
    if (
        p.inventory.get("grain")
        and p.retry_work.get("supper", 0) <= w.day
        and _needs_partner(w, n)
        and not any(a.actor == n and a.item == "supper" for a in w.society.offers)
    ):
        known = [
            k
            for k in neighbors
            if w.people[k].age >= 12
            and (p.home == w.people[k].home or k in p.bonds)
            and not find(w, n, k)
            and p.refusal_until.get(k, 0) <= w.day
            and p.reputation.get(k, 0) + min(100, p.hunger * 30) > 0
        ]
        if known:
            partner = max(known, key=lambda k: p.reputation.get(k, 0))
            _start(w, n, "project", "supper", partner, 1, submit=submit)
            return
    for k in neighbors:
        q = w.people[k]
        if q.home != p.home and k not in p.bonds:
            continue
        b = p.bonds.get(k)
        obligation = b.obligation if b else 0
        benefit = (
            p.customs.get("sharing", 50)
            + p.traits.get("empathy", 50)
            + p.reputation.get(k, 0)
            + 15 * obligation
        )
        if (
            q.home == p.home
            and q.hunger > 0
            and not p.hunger
            and p.inventory.get("food", 0) >= 2
            and benefit >= 85
        ):
            _start(w, n, "aid", "food", k, 1, submit=submit)
            return
        if (
            b
            and b.resentment
            and w.day - b.last_day >= 30
            and b.gratitude + p.traits.get("empathy", 50) > b.resentment + p.traits.get("pride", 50)
        ):
            _start(w, n, "forgive", "", k, 1, submit=submit)
            return
    if p.hunger >= 2 or p.grief >= 30:
        return
    if p.partner and p.partner in neighbors:
        b = p.bonds.get(p.partner)
        if (
            b
            and b.trust > 25
            and p.refusal_until.get(p.partner, 0) <= w.day
            and not find(w, n, p.partner)
        ):
            for ward in w.people[p.partner].children:
                if kin.eligible(w, n, p.partner, "adopt", ward) and p.traits.get("empathy", 50) > 65:
                    _start(w, n, "adopt", ward, p.partner, 1, submit=submit)
                    return
        if b and b.resentment > 35 and b.hostility_since >= 0 and w.day - b.hostility_since >= 30:
            _start(w, n, "separate", "", p.partner, 1, submit=submit)
            return
        if (
            kin.eligible(w, n, p.partner, "family")
            and _family_interest(w, n) > 0
            and p.refusal_until.get(p.partner, 0) <= w.day
            and not find(w, n, p.partner)
            and draw(w, "family plans", 100) <= _family_interest(w, n)
        ):
            _start(w, n, "family", "", p.partner, 1, submit=submit)
            return
    available = [
        k
        for k in neighbors
        if w.people[k].age >= 12
        and p.refusal_until.get(k, 0) <= w.day
        and not find(w, n, k)
        and p.reputation.get(k, 0) >= -10
    ]
    if not available:
        return
    if p.age >= ADULT and not p.known_partner and p.court_after <= w.day:
        partners = [
            k
            for k in available
            if k in p.bonds
            and p.bonds[k].familiarity >= 4
            and w.day - p.bonds[k].first_day >= 120
            and p.bonds[k].affection >= 2
            and kin.eligible(w, n, k, "partner")
            and abs(w.people[k].age - p.age) <= 14
        ]
        if partners and p.traits.get("independence", 50) < 90:

            def appeal(k: str) -> int:
                q = w.people[k]
                return (
                    p.bonds[k].affection
                    + p.reputation.get(k, 0)
                    + int(p.gestates != q.gestates) * 15
                    - abs(p.age - q.age)
                )

            _start(w, n, "partner", "", max(partners, key=appeal), 1, submit=submit)
            return
    if contact < 20 and not p.bonds:
        return
    # A small sample of the local company avoids comparing every life to a global optimum.
    start = draw(w, "visiting", len(available)) - 1
    sample = (available[start:] + available[:start])[:5]

    def interest(k: str) -> int:
        q = w.people[k]
        prior = p.bonds.get(k)
        return (
            int(p.home == q.home) * 5
            + int(p.pastime == q.pastime) * 6
            + int(p.work == q.work) * 5
            + int(p.gestates != q.gestates and not p.known_partner and not q.known_partner) * 9
            + int(abs(p.age - q.age) <= 10) * 6
            + p.reputation.get(k, 0) // 4
            - int(bool(prior and w.day - prior.last_day < 30)) * 10
        )

    k = max(sample, key=interest)
    if p.gossip and p.traits.get("sociability", 50) > 45 and w.day - p.last_exchange < 30:
        for r in reversed(p.gossip):
            if (
                k == r.subject
                or r.corrected
                and (k not in r.passed or k in r.updated)
                or not r.corrected
                and (k in r.passed or r.confidence <= 25)
                or w.day - r.day > 60
            ):
                continue
            try:
                _start(w, n, "gossip", r.subject, k, 1, submit=submit)
            except Invalid:
                continue
            return
    if (
        p.age >= ADULT
        and p.skills.get("till", 0)
        and p.labor >= 2
        and p.retry_work.get("till", 0) <= w.day
        and w.season in {"summer", "autumn"}
        and projects.field(w, n, k)
    ):
        _start(w, n, "project", "till", k, 1, submit=submit)
    elif (
        w.people[k].home == p.home
        and (
            w.people[k].hunger
            or (
                p.customs.get("care", 50) >= 55
                and any(
                    w.people[child].alive and w.people[child].guardian == n and w.people[child].age < 8
                    for child in p.children
                )
            )
        )
        and p.inventory.get("food", 0) < 2
        and p.retry_work.get("gather", 0) <= w.day
        and p.labor >= 2
        and w.economy.land[p.town].resources["wild"].stock >= 64
    ):
        _start(w, n, "project", "gather", k, 1, submit=submit)
    elif (
        w.people[k].home == p.home
        and w.people[k].hunger
        and p.inventory.get("food", 0) > 1
        and p.customs.get("sharing", 50) > 50
    ):
        _start(w, n, "pledge", "food", k, 1, submit=submit)
    elif p.last_exchange + 10 < w.day and contact >= 20:
        _start(
            w,
            n,
            "gather" if contact >= 70 and w.day - p.last_exchange > 60 else "visit",
            "",
            k,
            1,
            submit=submit,
        )


def daily(w: World, *, submit: Submit) -> None:
    if w.society.last_social == w.day:
        return
    w.society.last_social = w.day
    attend_offers(w, submit=submit)
    circles: dict[str, list[str]] = {t: [] for t in w.towns}
    for n in w.living():
        if n not in w.travel and n not in w.civic.imprisoned:
            circles[w.people[n].town].append(n)
    for circle in circles.values():
        for n in circle:
            p = w.people[n]
            if n == w.player or p.age < 12 or not _ready(w, n):
                continue
            interval = max(10, 48 - p.traits.get("sociability", 50) // 3)
            if p.hunger >= 2 and p.inventory.get("grain") or (w.day - p.born) % interval == 0:
                _initiative(w, n, circle, submit=submit)
