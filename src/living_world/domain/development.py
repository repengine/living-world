"""Private interpretations and evidence for a person's changing intentions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from . import Invalid, Record
from .claims import HELP
from .deliberation import Comparison, Discovery
from .expectations import Assessment
from .experience import History, current
from .impressions import Appraisal, Impression, Trial
from .intentions import Ambition as Ambition
from .intentions import Interest
from .traits import Aptitude

if TYPE_CHECKING:
    from .state import Person, World


class Development(Record):
    values: str = ""
    faculties: Aptitude = Aptitude()
    outlook: dict[str, Impression] = {}
    aims: dict[str, Ambition] = {}
    former: list[Ambition] = []
    priority: str = ""
    due: int = 0
    reviewed: int = -1
    source: int = 0
    trigger: int = 0
    # Duration of continuity alone never tells us whether the person preferred it.
    settled_since: int = -1
    review: Comparison | None = None
    discoveries: dict[str, Discovery] = {}
    last_leisure: int = -1
    choice: str = ""
    local: str = ""

    def openings_to_learn(self, skill: str, level: int, at: int) -> list[Discovery]:
        return [
            lead
            for lead in self.discoveries.values()
            if lead.interested
            and lead.offer.skill == skill
            and level < lead.offer.minimum
            and lead.current(at)
        ]

    def active(self, kind: str) -> Ambition | None:
        a = self.aims.get(kind)
        return a if a and a.stage == "active" else None

    def pause(self, a: Ambition, reason: str, day: int, event: int, until: int) -> None:
        if self.aims.get(a.interest) is not a or until <= day:
            raise Invalid("Suspend an existing aim until it can be reviewed.")
        a.record("suspended", event, day, reason)
        a.obstacle = reason
        a.review_event = self.trigger = event
        if self.priority == a.interest:
            self.priority = ""
        self.due = min(self.due, day + 1)
        a.next_step = until

    def impeded(self, decision: int, subject: str, reason: str, day: int, event: int) -> None:
        """Revisit a purpose dependent on an activity that could not proceed."""
        for a in self.aims.values():
            if decision and a.origin == decision and a.subject == subject:
                # Repeated unsuccessful inquiries with no intervening attempt
                # justify a longer wait. The person cannot read the control clock.
                last = a.attempt_sources[-1] if a.attempt_sources else a.origin
                failures = sum(
                    step.stage == "suspended" and step.event > last for step in a.transitions
                )
                delay = min(7, 2 ** min(failures, 3))
                self.pause(a, reason, day, event, day + delay)

    def feeling(self, day: int) -> list[Impression]:
        return sorted(
            (i for i in self.outlook.values() if day < i.until),
            key=lambda i: (i.evidence[-1].expected, -i.event),
        )

    def inclination(self, issue: str, day: int) -> int:
        a = self.outlook.get(issue)
        if not a:
            return 0
        return a.influence(issue, day).points

    def check(self, w: World, n: str) -> None:
        serial, day = w.serial, w.day
        for key, discovery in self.discoveries.items():
            discovery.check(w, n, key)
        if self.review:
            self.review.check(self.source)
            self.review.grounds(w, n)
            record = w.current_event(self.source)
            if (
                not 0 < self.source <= serial
                or self.choice != self.review.choice
                or record
                and (record.actor != n or record.comparison != self.review or record.audience)
            ):
                raise Invalid("A personal review must preserve the choice actually made.")
        if sum(a.stage == "active" for a in self.aims.values()) > 3:
            raise Invalid("Too many aims in active pursuit at once.")
        if self.priority and not self.active(self.priority):
            raise Invalid("An intention must be active to take precedence.")
        for key, a in self.aims.items():
            if (
                a.interest != key
                or a.end
                or a.proof
                or a.stage not in {"active", "deferred", "suspended"}
            ):
                raise Invalid("An open ambition cannot claim fulfillment.")
        for a in self.former:
            if (
                a.stage not in {"fulfilled", "abandoned"}
                or not a.origin < a.end <= serial
                or not a.started <= a.end_day <= day
            ):
                raise Invalid("An abandoned or fulfilled aim needs a dated decision.")
            if a.stage == "fulfilled":
                if not a.origin < a.proof < a.end or a.latest != a.proof or a.progress < a.target:
                    raise Invalid("Completion needs a later material result.")
            elif a.proof:
                raise Invalid("Abandonment cannot claim performance.")
        for a in [*self.aims.values(), *self.former]:
            a.check(w, n)
            if (
                not 0 < a.origin <= serial
                or a.started > day
                or a.latest
                and not a.origin < a.latest <= serial
                or a.target <= 0
                or a.attempt_sources != sorted(set(a.attempt_sources))
                or any(not a.origin < src <= serial for src in a.attempt_sources)
                or (a.attempt_sources and a.interest not in {"mastery", "companionship"})
                or (a.receipts[-1] if a.receipts else 0) != a.latest
                or a.receipts != sorted(set(a.receipts))
                or (a.receipts and a.receipts[0] <= a.origin)
            ):
                raise Invalid("Missing intention evidence.")
        for impression in self.outlook.values():
            impression.check(w, n)


def interpret(
    w: World,
    n: str,
    event: int,
    issue: str,
    direction: int,
    feeling: str,
    reason: str,
    *,
    lasting: bool = False,
    expected: bool = False,
    result: Assessment | None = None,
) -> None:
    """A person's appraisal needs a current experience of their own."""
    view = current(w, n, event)
    if n == w.player:
        raise Invalid("A resident under player control chooses their own interpretation.")
    p = w.people[n]
    d = p.development
    if result:
        if result.anticipated.concern != issue:
            raise Invalid("An expectation should inform its own concern.")
        result.check(w, n, event)
    impression = d.outlook.setdefault(issue, Impression())
    if impression.evidence and event <= impression.event:
        return
    previous = impression.confidence
    intensity = p.traits.get("pride" if direction < 0 else "ambition", 50)
    duration = 2 + (intensity + p.development.faculties.memory) // 40
    impression.remember(
        Appraisal(
            experience=History.from_view(view, n),
            trial=Trial.experienced(view),
            feeling=feeling,
            reason=reason,
            direction=direction,
            result=result,
            expected=expected,
        ),
        w.day + duration * (3 if lasting else 1),
    )
    # A routine confirmation can reinforce confidence without forcing an early review.
    if lasting or not expected and previous != impression.confidence:
        d.trigger = event
        if d.reviewed >= 0:
            d.due = min(d.due, w.day + 1)


def interaction(w: World, n: str, other: str, event: int, kind: str) -> None:
    p = w.people[n]
    t = p.traits
    if kind in HELP:
        feels = "relieved" if p.hunger or p.arrears else "grateful"
        if kind == "teaching":
            feels = "inspired" if t.get("curiosity", 50) >= 60 else "encouraged"
        interpret(w, n, event, "relationship with " + other, 1, feels, kind + " from " + other)
    elif kind == "separation":
        interpret(
            w,
            n,
            event,
            "relationship with " + other,
            -1,
            "sad",
            "My partnership with " + other + " ended.",
            lasting=True,
        )
    elif kind in {"lie", "theft", "harm", "betrayal", "refusal"}:
        feels = "angry" if t.get("pride", 50) > t.get("risk", 50) else "wary"
        if kind == "refusal":
            feels = "embarrassed" if t.get("pride", 50) > 65 else "disappointed"
        interpret(
            w,
            n,
            event,
            "relationship with " + other,
            -1,
            feels,
            kind + " from " + other,
            lasting=kind != "refusal",
        )


def end(w: World, p: Person, a: Ambition, reason: str, *, proof: int = 0) -> None:
    d = p.development
    if d.aims.get(a.interest) is not a or a.end:
        raise Invalid("Only an open intention can end.")
    if proof and (proof != a.latest or proof <= a.origin or a.progress < a.target):
        raise Invalid("A desired outcome needs evidence from performance.")
    stage: Literal["fulfilled", "abandoned"] = "fulfilled" if proof else "abandoned"
    a.proof = proof
    a.end_day = w.day
    a.end = w.emit(
        p.name,
        "ambition " + stage,
        f"{p.name} {'achieved' if proof else 'gave up'} a personal aim to {a.wish}. {reason}",
        audience=[],
        channel="inference",
        causes=[
            a.origin,
            a.reconsidered,
            *a.attempt_sources,
            *a.receipts,
            proof,
            a.review_event,
            d.trigger,
        ],
    )
    a.record(stage, a.end, w.day, reason)
    if proof:
        interpret(w, p.name, a.end, "achievement", 1, "proud", a.wish, lasting=True)
    d.former = [*d.former, a][-16:]
    del d.aims[a.interest]
    if d.priority == a.interest:
        d.priority = ""
    d.due = min(d.due, w.day + 1)
    d.trigger = a.end


def progress(
    w: World, n: str, interest: Interest, subject: str, event: int, amount: int, detail: str
) -> None:
    """Called only by the rule that performed the transfer, skill gain or shared act."""
    p = w.people[n]
    a = p.development.aims.get(interest)
    if n == w.player or not a or subject != a.subject or event <= max(a.origin, a.latest):
        return
    if not (e := w.current_event(event)) or e.at != w.at:
        raise Invalid("Use a current performance record.")
    if n not in e.audience:
        raise Invalid("No evidence of personal performance.")
    if interest == "mastery" and (
        e.kind != "learned"
        or e.actor != n
        or e.skill != subject
        or e.changes.get("proficiency") != amount
        or p.skills[subject] != amount
    ):
        raise Invalid("Mastery needs a new skill level.")
    if interest == "solvency" and (
        e.kind != "repayment"
        or e.actor != n
        or e.counterparty != subject
        or not {n, subject}.issubset(e.met)
        or e.changes.get("debt") != -amount
    ):
        raise Invalid("Only repayment reduces a personal debt.")
    if interest == "independence" and (
        e.kind != "work"
        or e.actor != n
        or e.beneficiary != n
        or e.skill != subject
        or amount != 1
        or e.changes.get("hours", 0) >= 0
        or not p.practice.get(subject)
        or p.practice[subject].latest != event
    ):
        raise Invalid("Independent work needs a completed shift.")
    if interest == "savings" and (
        e.kind not in {"wage", "service", "paid arrears", "sale", "public payment"}
        or e.actor != n
        or e.changes.get("coins", 0) <= 0
        or amount != p.coins
    ):
        raise Invalid("Savings require received income.")
    if interest == "companionship":
        letter = p.received(subject, event)
        if letter and letter.answers and letter.answers not in a.attempt_sources:
            return
        exchange = letter and letter.answers and letter.answers in e.causes
        meeting = e.kind in {"visit", "gather"} and {n, subject}.issubset(e.met)
        if amount != 1 or not (exchange or meeting):
            raise Invalid("The aim needs shared attendance or a reply to my letter.")
    a.latest = event
    a.receipts = [*a.receipts, event][-16:]
    a.obstacle = ""
    a.progress = amount if interest in {"savings", "mastery"} else a.progress + amount
    if a.progress >= a.target and (interest != "solvency" or subject not in p.debts):
        end(w, p, a, detail, proof=event)


def attempted(w: World, n: str, event: int) -> None:
    """Keep an overture or trial distinct from progress toward the underlying wish."""
    e = w.current_event(event)
    if not e or e.actor != n or e.kind not in {"invitation", "letter sent", "trial"}:
        raise Invalid("An attempt needs a personal action.")
    trial = e.kind == "trial"
    interest = "mastery" if trial else "companionship"
    subject = e.skill if trial else e.counterparty
    a = w.people[n].development.active(interest)
    if n == w.player or not a or a.subject != subject:
        return
    if event <= (a.attempt_sources[-1] if a.attempt_sources else a.origin):
        raise Invalid("An attempt needs a new event.")
    # Trial intervals grow to 90 days after 13 tries. Two unanswered approaches
    # prompt reconsideration. Keep the sources required for each decision.
    limit = 13 if trial else 2
    a.attempt_sources = [*a.attempt_sources, event][-limit:]
    a.next_step = w.day + (min(90, 7 * a.attempts) if trial else 21)
    a.obstacle = ""
