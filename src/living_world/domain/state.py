"""Local truths, private experience and pending business on one timeline."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from pydantic import Field

from ..domain import DAY as DAY
from ..domain import ROOT, Check, Rules
from ..domain import Conflict as Conflict
from ..domain import Invalid as Invalid
from ..domain import Record as Record
from ..mechanics import draw as draw
from . import knowledge, lots, perception, presence
from .agreements import Agreement
from .calendar import SEASONS as SEASONS
from .calendar import YEAR as YEAR
from .calendar import H as H
from .calendar import timestamp as timestamp
from .claims import Assertion, Channel, Occasion
from .counts import increase
from .credit import Balance
from .deliberation import Comparison, PendingReview
from .development import Development
from .employment import Application as Application
from .employment import Post as Post
from .employment import ShiftProposal
from .expectations import Expectation
from .experience import Note
from .impressions import Influence
from .invariants import check_economy, check_journeys, check_kin
from .making import Design, Workshop
from .participation import MEAL_MINUTES, Attendance, Basis, Delivery, ExpectedDelivery, Role, Tender
from .recovery import Recovery, Rest, SleepSearch
from .requests import Appeal as Appeal
from .resources import (
    Batch,
    Consignment,
    Economy,
    Parcel,
    Quotation,
    Quote,
    Release,
    Settlement,
    StockDates,
    TradeReview,
    WaterClaim,
)
from .shipments import FreightReport
from .ties import Identity, Pickup, Society
from .ways import Directions, Move, Party, Permission, RepairNeed, RoomReport, Way

TOWNS = ("Greyhaven", "Alderwick")
DATA = ROOT / "settings/greyhaven"


class Command(Record):
    kind: str
    text: str = Field(default="", max_length=3000)
    target: str = ""
    until: int = 0
    volume: perception.Volume = "private"
    observed_reply: bool = False


class Movement(Record):
    """Transfer-time facts for the private ledger. Witnesses can include bystanders."""

    sender: str
    recipient: str
    item: str
    amount: int = Field(gt=0)
    sender_home: str = ""
    recipient_home: str = ""
    destination: str = ""
    payer: str = ""


class Engagement(Record):
    """An accepted start. Presence here never establishes completion."""

    operation: str
    decision: int
    trigger: int = Field(default=0, ge=0)
    roles: dict[str, Role] = {}


class Resolution(Engagement):
    """Clock and physical receipts. A completed attempt may have an adverse outcome."""

    attempt: int
    elapsed: int
    participants: list[str]
    declaration: bool = False
    attended: dict[str, int] = {}
    results: list[int]
    completed: bool
    interrupted: bool = False
    journey: int = 0


class JourneyIntent(Record):
    """Private operational links, independent of testimony or earlier reasons to travel."""

    decisions: list[int]
    inquiry: bool
    status: Literal["pending", "blocked", "declined"] = "pending"


JourneyEnd = Literal["completed", "blocked", "declined", "interrupted", "superseded"]


class JourneyResult(Record):
    """Status of the required stops, independent of any optional trip home."""

    journey: int
    decision: int
    elapsed: int
    status: JourneyEnd
    last: int


class Event(Record):
    number: int
    at: int
    actor: str
    actor_id: int = 0
    town: str
    site: str = ""
    kind: str
    text: str
    audience: list[str]
    met: list[str] = []
    observations: list[perception.Observation] = []
    occasion: Occasion | None = None
    channel: Channel = "observation"
    causes: list[int] = []
    changes: dict[str, int] = {}
    check: Check | None = None
    urgent: bool = False
    until: int = 0
    movement: Movement | None = None
    engagement: Engagement | None = None
    resolution: Resolution | None = None
    settlements: list[Settlement] = []
    stock: list[lots.Use] = []
    terms: Agreement | None = None
    journey_intent: JourneyIntent | None = None
    journey_result: JourneyResult | None = None
    choice: str = ""
    comparison: Comparison | None = None
    influences: dict[str, list[Influence]] = {}
    skill: str = ""
    beneficiary: str = ""
    counterparty: str = ""

    def viewers(self) -> list[str]:
        return [*self.audience, *(n for part in self.observations for n in part.viewers)]

    def for_viewer(self, n: str) -> Event | None:
        """A glimpse never discloses the settlement, the parties' private words or other viewers."""
        if n in self.audience:
            # The origin of a seller’s supplies is an accounting record, not a disclosure.
            if self.check and self.check.comparisons:
                return self.model_copy(
                    update={
                        "observations": [],
                        "stock": [],
                        "check": self.check.model_copy(update={"comparisons": {}}),
                    }
                )
            if self.observations or self.stock:
                return self.model_copy(update={"observations": [], "stock": []})
            return self
        for part in self.observations:
            if n in part.viewers:
                return Event(
                    number=self.number,
                    at=self.at,
                    actor=part.actor,
                    town=self.town,
                    site=self.site if part.actor or part.channel == "sight" else "",
                    urgent=self.urgent and self.counterparty == n,
                    kind="overheard" if part.channel == "sound" else "sighting",
                    text=part.text,
                    skill=part.skill,
                    audience=[n],
                    channel=part.channel,
                    occasion=self.occasion,
                )
        return None


class Pursuit(Record):
    aim: str
    obstacle: str = ""
    source: int = 0
    reviewed: int = -1
    next_review: int = 0
    signature: str = ""
    attempts: int = 0
    status: str = "open"
    chosen: str = ""
    awaiting: dict[str, str] = {}

    def check(self, w: World, n: str) -> None:
        for label, other in self.awaiting.items():
            event = w.current_event(self.source)
            if (
                n == other
                or other not in w.people
                or not 0 < self.source <= w.serial
                or event
                and (
                    event.actor != n
                    or not event.comparison
                    or not (option := event.comparison.options.get(label))
                    or option.contact != other
                    or not (
                        option.excluded in {"unavailable", "unreachable"}
                        or event.choice == label
                        and self.obstacle
                    )
                )
            ):
                raise Invalid("Waiting for someone requires an earlier personal obstacle.")


class Routine(Record):
    day: int = -1
    considered: list[str] = []
    choice: str = ""
    reason: str = ""
    authority: str = ""
    source: int = 0
    outcome: int = 0
    last_skill: str = ""
    repetitions: int = 0
    blocked: str = ""
    deliberated: str = ""
    chosen_by: str = ""
    conflicts: dict[str, list[str]] = {}
    unavailable: list[str] = []
    search: int = 0
    reported: int = 0
    eligible: list[str] = []
    disposition: str = ""


class Person(Identity):
    # Names are immutable account handles. The roll also disambiguates lives from
    # non-person accounts, places, objects and display names in external records.
    name: str = Field(frozen=True)
    identity: int = Field(default=0, frozen=True)
    town: str
    age: int = 25
    home: str = ""
    site: str = ""
    directions: dict[str, Directions] = {}
    on_foot: int = Field(default=0, ge=0, lt=H)
    work: str = "traveler"
    preferred_trade: str = ""
    preference_source: int = 0
    routine: Routine = Routine()
    development: Development = Development()
    alive: bool = True
    away: bool = False
    health: int = 100
    hunger: int = 0
    thirst: int = 0
    claim_order: int = 0
    considered: dict[str, str] = {}
    labor: int = 8
    recovery: Recovery = Recovery()
    coins: int = 0
    arrears: int = 0
    debts: dict[str, int] = {}
    balances: dict[str, Balance] = {}

    inventory: dict[str, int] = {}
    skills: dict[str, int] = {}
    goal: str = ""
    known_docs: list[str] = []
    readings: dict[str, str] = {}
    deliveries: dict[str, ExpectedDelivery] = {}
    freight_reports: dict[int, FreightReport] = {}
    pickups: dict[int, Pickup] = {}
    last_book: dict[str, int] = {}
    voice: str = ""
    pastime: str = "walk"
    traits: dict[str, int] = {}
    focus: Pursuit | None = None
    needs: dict[str, int] = {}
    known: list[int] = []
    background: str = ""
    record: dict[int, Note] = {}
    protected: list[str] = []
    contacts: dict[str, int] = {}

    @property
    def expecting(self) -> dict[int, FreightReport]:
        return {key: report for key, report in self.freight_reports.items() if report.status == "sent"}

    @property
    def known_debts(self) -> dict[str, int]:
        """Opening debts are known. A later charge needs a receipt or delivery."""
        if not self.balances:
            return self.debts
        known = dict(self.debts)
        for creditor, entry in self.balances.items():
            if entry.amount:
                known[creditor] = entry.amount
            else:
                known.pop(creditor, None)
        return known

    def debt_receipt(self, creditor: str) -> int:
        entry = self.balances.get(creditor)
        return entry.receipt if entry else 0

    def born_today(self, day: int) -> bool:
        return bool(self.origin and not self.age and self.born == day)


class Hearing(Record):
    person: str
    respondent: str
    town: str
    subject: str
    due: int
    source: int
    informed: dict[str, int] = {}
    support: list[str] = []
    opposition: list[str] = []
    evidence: list[int] = []
    incumbent: str = ""


class Expedition(Record):
    site: str
    origin: int
    commander: str
    town: str
    opponent: str
    cause: int
    due: int
    objective: str
    phase: str = "muster"
    party: list[str] = []
    defenders: list[str] = []
    stores: int = 0
    rounds: int = 0
    withdrawn: list[str] = []
    striker: str = ""
    target: str = ""
    guarded: list[str] = []
    warned: dict[str, int] = {}
    last_parley: int = -1


class Survey(Record):
    parcel: str
    prior: str
    recorded: str
    settled: int = 0


class Concession(Record):
    town: str
    name: str
    skill: str
    share: int = Field(ge=1)
    period: int = Field(default=7, ge=1)
    last_period: int = -1
    performance: int = 0
    authority: int = 0


class Civic(Record):
    surveys: dict[str, Survey] = {}
    concessions: dict[str, Concession] = {}
    posts: list[Post] = []
    applications: dict[str, Application] = {}
    shifts: dict[str, ShiftProposal] = {}
    leaders: dict[str, str] = {}
    mandate: dict[str, int] = {}
    rate: dict[str, int] = {}
    records: dict[str, str] = {}
    archives: dict[str, str] = {}
    custody: dict[str, str] = {}
    hearings: list[Hearing] = []
    army: Expedition | None = None
    construction: dict[str, int] = {}
    claims: dict[str, int] = {}
    issued: int = 0
    seized: dict[str, int] = {}
    imprisoned: dict[str, int] = {}
    sentences: dict[str, int] = {}
    suspicion: dict[str, dict[str, int]] = {}
    adjudicated: dict[int, int] = {}
    service: dict[str, int] = {}
    last_war: int = -1
    toll: dict[str, int] = {}
    votes: dict[str, int] = {}


class WorkOrder(Record):
    """Authority and an exact quote accepted before any public work begins."""

    mandate: int
    issuer: str
    payer: str
    worker: str
    operation: str
    station: str
    supplier: str
    delegate: str
    material: str
    quantity: int = Field(gt=0)
    price: int = Field(ge=0)
    wage: int = Field(gt=0)
    expires: int


class Task(Record):
    move: Move | None = None
    reserved_dates: StockDates = {}
    quotation: Quotation | None = None
    trade: TradeReview | None = None
    room: RoomReport | None = None
    tenders: list[Consignment] = []
    loads: list[Consignment] = []
    parcel: Parcel | None = None
    release: Release | None = None
    water: WaterClaim | None = None
    quote: Quote | None = None
    commission: WorkOrder | None = None
    docket: Batch | None = None
    cart: str = ""
    travel_to: bool = False
    in_return: Tender | None = None
    delivery: Delivery | None = None
    collected: int = Field(default=0, ge=0)
    actor: str
    verb: str
    assertion: Assertion | None = None
    citation: int = Field(default=0, ge=0)
    words: str = Field(default="", max_length=3000)
    volume: perception.Volume = "private"
    observed_reply: bool = False
    address_only: bool = False
    target: str = ""
    item: str = ""
    units: int = 1
    due: int = 0
    started: int = 0
    cause: int = 0
    scheduled: bool = False
    journey: int = 0
    attending: str = ""
    passes: dict[str, int] = {}
    materials: Literal["personal", "market"] = "personal"
    work_for: Literal["", "private", "paid", "voluntary"] = ""
    routine: bool = False
    town: str = ""
    agreement: int = 0
    anchored: bool = False
    trigger: int = Field(default=0, ge=0)
    elapsed: int = 0
    charged: int = 0
    batch: Batch | None = None
    expectation: Expectation | None = None
    obstacle: str = ""
    decision: int = 0
    limit: int = 0
    clients: dict[str, int] = {}
    interrupted: int = 0
    origin: str = ""
    design: Design | None = None
    artifact: int = 0
    pieces: list[int] = []
    equipment: list[str] = []
    rest: Rest | None = None
    roles: dict[str, Attendance] = {}
    handoff: int = Field(default=0, ge=0)

    def paused(self, w: World) -> bool:
        """The initiator owns the interruption even when someone else receives the work."""
        return w.suspended.get(self.actor) is self

    def remaining(self, w: World) -> int:
        """An interrupted clock holds a duration. A running one holds an absolute time."""
        return self.due if self.paused(w) else max(0, self.due - w.at)

    def check_expectation(self, w: World) -> None:
        if self.expectation:
            if (
                self.verb != "work"
                or self.decision != self.expectation.decision
                or (self.batch and self.batch.payer != self.expectation.payer)
            ):
                raise Invalid("The task lost the worker's expected terms.")
            self.expectation.check(w, self.actor, self.item)

    def require_completion(self, w: World) -> None:
        """Material effects belong to the clock's active, due attempt."""
        if (
            not self.cause
            or self.actor not in w.people
            or type(self.units) is not int
            or self.units <= 0
            or self.cause != w.cause
            or self.due != w.at
            or not self.origin
            or self.actor in w.tasks
            or self.obstacle
        ):
            raise Invalid("Only the clock can complete an activity after it falls due.")

    def valid_release(self, serial: int) -> bool:
        if self.verb != "claim":
            return self.release is None
        r = self.release
        store = self.town + " market"
        if (
            not r
            or not 0 < r.approved < self.cause <= serial
            or self.item != "food"
            or self.target
            or not 1 <= self.units <= 4
            or r.donated + r.public != self.units
            or bool(r.donor) != bool(r.donated)
            or bool(r.offer) != bool(r.donated)
            or not 0 <= r.offer < r.approved
            or self.holds.get(store) != {"food": self.units}
        ):
            return False
        q = self.quote
        if not r.public:
            return not (q or r.signed or r.author or r.official) and len(self.holds) == 1
        return bool(
            q
            and r.author
            and r.official
            and 0 <= r.signed < r.approved
            and (r.signed or r.author == r.official)
            and (q.town, q.payer, q.seller, q.buyer) == (self.town, self.town, store, self.actor)
            and q.item == self.item
            and q.requested == q.amount == r.public
            and q.price > 0
            and len(self.holds) == 2
            and self.holds.get(self.town) == {"coins": r.public * q.price}
        )

    @property
    def diner(self) -> str:
        if self.verb == "feed":
            return self.target
        return self.actor if self.verb == "eat" else ""

    def meal_time(self, *, paused: bool = False) -> bool:
        if self.verb not in {"eat", "feed"}:
            return True
        remaining = self.due if paused else self.due - self.started
        return self.elapsed >= 0 and remaining > 0 and self.elapsed + remaining == 60 * MEAL_MINUTES

    def valid_serving(self) -> bool:
        if self.verb not in {"eat", "feed"}:
            return True
        if self.verb == "feed":
            if not self.valid_assistance():
                return False
        elif self.roles or self.target:
            return False
        return bool(
            1 <= self.units <= 4
            and self.holds
            and (
                not self.proof
                or self.proof not in {self.actor, self.diner}
                and self.proof in self.holds
            )
            and self.holds.keys() <= {self.actor, self.diner, self.proof}
            and all(
                k and goods.keys() == {"food"} and goods["food"] > 0 for k, goods in self.holds.items()
            )
            and sum(goods["food"] for goods in self.holds.values()) == self.units
        )

    def valid_rest(self, at: int, *, paused: bool = False) -> bool:
        if self.verb != "rest":
            return self.rest is None
        if not self.rest or self.effort or self.roles or not 1 <= self.units <= 24:
            return False
        pending = self.due if paused else self.due - at
        spent = self.elapsed if paused else self.elapsed + at - self.started
        return (
            spent + pending == self.units * H
            and 0 <= self.rest.seconds <= (0 if paused else spent)
            and (bool(self.rest.seconds) or not self.rest.healing)
        )

    def engagement(self) -> Engagement:
        return Engagement(
            operation=self.verb,
            trigger=self.trigger,
            decision=self.decision,
            roles={k: self.roles[k].role for k in self.participants},
        )

    def involve(self, n: str, *, working: bool = True) -> None:
        if n in self.roles or n == self.actor:
            raise Invalid("Repeated participant.")
        self.roles[n] = Attendance(role="worker" if working else "attendee")

    def patient_role(self) -> Attendance:
        if self.verb not in {"care", "supervise", "feed"}:
            raise Invalid("Choose a kind of care.")
        return Attendance(role="patient", basis="provision" if self.verb == "feed" else "care")

    def assist(self) -> None:
        if self.roles or not self.target or self.target == self.actor:
            raise Invalid("Choose one person to assist.")
        self.roles[self.target] = self.patient_role()

    def valid_assistance(self) -> bool:
        if self.verb in {"care", "supervise", "feed"}:
            return bool(
                self.target
                and self.target != self.actor
                and self.roles == {self.target: self.patient_role()}
            )
        return all(role.role != "patient" for role in self.roles.values())

    def receive(self, n: str, basis: Basis, *, optional: bool = False) -> None:
        if n == self.actor:
            return
        if n in self.roles or not basis:
            raise Invalid("Choose one role per participant.")
        self.roles[n] = Attendance(role="recipient", basis=basis, optional=optional)

    @property
    def participants(self) -> list[str]:
        return [n for n, r in self.roles.items() if r.state == "present"]

    @property
    def passive(self) -> list[str]:
        return [n for n in self.participants if self.roles[n].role != "worker"]

    def share(self, n: str) -> int:
        """Only work or practice costs the contributor an effort budget."""
        return self.effort if n == self.actor or self.roles[n].role == "worker" else 0

    @property
    def handoff_units(self) -> int:
        if self.delivery and self.delivery.product:
            return self.delivery.product.units
        return self.units

    def limit_delivery(self, amount: int) -> None:
        if not 0 < amount <= self.handoff_units:
            raise Invalid("Only a smaller delivery can be substituted.")
        if self.delivery and self.delivery.product:
            self.delivery.product.units = amount
        else:
            self.units = amount

    @property
    def handoff_item(self) -> str:
        """Recipients expect the result of the operation, independent of its method."""
        if self.delivery and self.delivery.product:
            return self.delivery.product.item
        if self.verb == "prepare":
            return "food"
        if self.verb == "salvage":
            return self.target
        if self.verb in {"carry", "fetch"}:
            return "water"
        if self.verb in {"repay", "lodge"}:
            return "coins"
        return self.item

    @property
    def requested_work(self) -> str:
        """The other party leads this work only if they accept the request."""
        return "teach" if self.verb == "study" else ""

    def answers(self, request: Task) -> bool:
        return bool(
            request.requested_work
            and self.verb == "attend"
            and self.actor == request.actor
            and self.target == request.target
            and self.item == request.item
            and self.attending == request.requested_work
        )

    @property
    def walking(self) -> bool:
        return self.verb == "move" or self.verb == "attend" and self.attending == "move"

    @property
    def destination(self) -> str:
        if self.verb != "travel":
            raise Invalid("Only a crossing has a destination.")
        return self.town if self.interrupted else self.item

    def next_attendance(self) -> int:
        if not self.roles:
            return self.due
        return min(
            (
                self.started + r.after - self.elapsed
                for r in self.roles.values()
                if r.state == "expected"
            ),
            default=self.due,
        )

    holds: dict[str, dict[str, int]] = {}
    locks: list[str] = []
    effort: int = 0
    proof: str = ""


class Crossing(Task):
    """One crossing occupies the traveler. A stop on it can have its own receipt."""

    stopover: Task | None = None

    def valid_stop(self, at: int, serial: int) -> bool:
        task = self.stopover
        if not task:
            return True
        if (
            self.interrupted
            or (task.actor, task.town, task.origin) != (self.actor, self.town, self.origin)
            or not self.started <= task.started <= at < task.due <= self.due
            or not self.cause < task.cause <= serial
            or task.trigger != self.cause
            or task.journey
            or task.agreement
            or task.batch
            or task.roles
            or task.locks
            or task.target
            or task.units != 1
            or task.routine
            or task.effort
            or task.water
            or task.release
            or task.quote
            or task.rest
        ):
            return False
        if task.verb == "eat":
            return task.item == "food" and not task.proof and task.valid_serving() and task.meal_time()
        return (
            task.verb == "drink"
            and task.item == "water"
            and task.proof == self.actor
            and not task.holds
        )


class Meeting(Record):
    """A reason for seeking someone at a remembered site. No right to their time."""

    person: str
    purpose: Literal["promise", "care"]
    source: int = Field(gt=0)


class Stop(Record):
    """A believed destination and an unbound proposal. Holds start on arrival."""

    destination: str
    review: Literal[
        "",
        "work",
        "provisions",
        "household",
        "relief",
        "trade",
        "materials",
        "shelter",
        "personal",
        "meeting",
    ] = ""
    meeting: Meeting | None = None
    sleep: SleepSearch | None = None
    mending: RepairNeed | None = None
    seeks: Need | None = None
    task: Task | None = None
    seconds: int = Field(default=0, ge=0)
    effort: int = Field(default=0, ge=0)
    optional: bool = False
    recipients: list[str] = []


class Appointment(Record):
    """A proposed presence at a known place and time. No reservation or authority."""

    town: str
    destination: str
    by: int


Need = Literal["drink", "food"]


ReviewTopic = Need | Literal["household", "care", "trade", "appeal", "departures", "promise"]


class Revisit(Record):
    topic: ReviewTopic
    waiting_for: str = ""
    appointment: Appointment | None = None
    person: str
    actor: str
    due: int
    source: int

    def key(self) -> tuple[str, str, str]:
        """Several people can promise the same recipient help independently."""
        return self.topic, self.person, self.actor if self.topic == "promise" else ""


class Inquiry(Record):
    """The reason to visit a directory, without claiming any future opportunity."""

    purpose: str
    stops: list[Stop] = Field(min_length=1)
    value: int
    alternatives: int
    reason: str


class Journey(Record):
    party: Party | None = None
    onward: Stop | None = None
    town: str
    started: int
    result: JourneyResult | None = None
    purpose: str
    source: int
    decision: int = 0
    stops: list[Stop] = Field(min_length=1)
    expected: list[str] = []
    due: int = 0
    unwilling: list[str] = []
    directed: bool = False
    household: bool = False
    reconsiderations: int = 0
    inquiry: Inquiry | None = None

    def matches_errand(self, leg: Task) -> bool:
        """A purchase has fixed terms. A requested handoff can shrink to the remaining need."""
        plan = self.stops[0].task
        return bool(
            plan
            and plan.actor == leg.actor
            and plan.agreement == leg.agreement
            and plan.verb == leg.verb
            and plan.item == leg.item
            and plan.target == leg.target
            and plan.work_for == leg.work_for
            and plan.delivery == leg.delivery
            and plan.collected == leg.collected
            and (plan.units == leg.units or leg.collected and 0 < leg.units <= plan.units)
        )

    def intended(self) -> list[Stop]:
        if self.inquiry:
            return self.inquiry.stops
        return [*self.stops, self.onward] if self.onward else self.stops


class MealReport(Record):
    """What a carer has actually seen or heard, possibly before the last delivery."""

    source: int
    at: int
    missing: int
    hunger: int
    received: int
    consumed: int


class CarePlan(Record):
    carer: str
    ward: str
    day: int
    need: int
    source: int
    report: MealReport | None = None
    options: list[str] = []
    choice: str = ""
    decision: int = 0
    delivery: int = 0
    delivered: int = 0
    attempts: int = 0
    obstacle: str = ""
    eaten: int = 0
    missed: int = 0
    settled: int = 0

    @property
    def short(self) -> int:
        return self.report.missing if self.report else self.need


class World(Record):
    version: int = 212
    workshop: Workshop = Workshop()
    suggestion: str = ""
    services: dict[str, dict[str, str]] = {}
    reach: perception.Reach
    ways: dict[str, dict[str, Way]] = {}
    permits: list[Permission] = []
    edition: str = "E2"
    setting: str = "Greyhaven"
    layout: str = ""
    roll: list[str] = []
    seed: int
    streams: dict[str, int] = {}
    rules: Rules
    at: int = 0
    towns: list[str]
    people: dict[str, Person] = {}
    weather: dict[str, str] = {}
    economy: Economy = Economy()
    society: Society = Society()
    civic: Civic = Civic()
    treasury: dict[str, int] = {}
    blocked: dict[str, int] = {}
    # A crossing occupies the traveler until arrival. Its origin, party,
    # evidence and timeline stay together even when reversed.
    travel: dict[str, Crossing] = {}
    tasks: dict[str, Task] = {}
    journeys: dict[str, Journey] = {}
    revisit: list[Revisit] = []
    reconsider: dict[str, PendingReview] = {}
    suspended: dict[str, Task] = {}
    watches: list[str] = []
    orders: list[Task] = []
    player: str = ""
    routines: bool = False
    provisions: bool = False

    def during_crossing(self, t: Task) -> bool:
        trip = self.travel.get(t.actor)
        return bool(trip and trip.stopover is t and t.verb in {"eat", "drink"})

    def manages_needs(self, n: str) -> bool:
        return n != self.player or self.routines or self.provisions

    ended: bool = False
    serial: int = 0
    events: list[Event] = Field(default_factory=list, exclude=True)
    stopping: int = 0
    cause: int = Field(default=0, exclude=True)
    issuing: StockDates = Field(default_factory=dict, exclude=True)
    local: bool = False
    model: str = ""
    next_turn: int = 0
    counters: dict[str, int] = {}
    signatures: dict[str, str] = {}
    counsel: dict[str, str] = {}
    waiting: int = 0
    waiting_watch: str = ""
    player_notices: dict[str, str] = {}
    warned_intake: int = -1
    appeals: dict[str, Appeal] = {}
    care_plans: dict[str, CarePlan] = {}
    next_appeal: dict[str, int] = {}
    stop_reason: str = ""
    attendance: dict[str, int] = {}
    missed: list[str] = []
    interrupted_at: int = 0
    replies: dict[str, str] = {}
    until_watch: str = ""
    trail: list[str] = []

    @property
    def day(self) -> int:
        return self.at // DAY

    @property
    def season(self) -> str:
        return SEASONS[min(3, (self.day % YEAR) // 91)]

    def current_event(self, number: int) -> Event | None:
        """Look up a current occurrence without treating an old reference as new evidence."""
        if self.events:
            offset = number - self.events[0].number
            if 0 <= offset < len(self.events) and self.events[offset].number == number:
                return self.events[offset]
        return None

    def living(self) -> list[str]:
        return sorted(n for n, p in self.people.items() if p.alive and not p.away)

    def admit(self, entrant: Person) -> Person:
        """Allocate a permanent life number. Death and departure never free a slot."""
        n = entrant.name
        occupied = (*self.people, *self.towns, *self.economy.cash, *self.economy.stock, "outside")
        if entrant.identity or not n.strip() or n.casefold() in {k.casefold() for k in occupied}:
            raise Invalid("A person needs a distinct name and a new identity.")
        self.roll.append(n)
        p = entrant.model_copy(update={"identity": len(self.roll)})
        self.people[n] = p
        return p

    def individual(self, identity: int) -> Person:
        if not 1 <= identity <= len(self.roll):
            raise Invalid("No such person.")
        return self.people[self.roll[identity - 1]]

    def population(self) -> dict[str, int]:
        """Use one residence convention for losses, endpoint and annual counts."""
        from .presence import in_town

        result = dict.fromkeys(self.towns, 0)
        for n, p in self.people.items():
            if in_town(self, n, p.town):
                result[p.town] += 1
        return result

    def assistance(self, giver: str, recipient: str, item: str, amount: int) -> Movement:
        return Movement(
            sender=giver,
            recipient=recipient,
            item=item,
            amount=amount,
            sender_home=self.people[giver].home,
            recipient_home=self.people[recipient].home,
            destination=self.people[recipient].town,
        )

    def watching(self, kind: str, text: str) -> bool:
        return any(
            term and term.casefold() in (kind + " " + text).casefold()
            for term in [*self.watches, self.until_watch]
        )

    def emit(
        self,
        actor: str,
        kind: str,
        text: str,
        *,
        audience: list[str] | None = None,
        causes: list[int] | None = None,
        changes: dict[str, int] | None = None,
        town: str = "",
        site: str = "",
        public: bool = False,
        company: list[str] | None = None,
        signal: perception.Signal | None = None,
        urgent: bool = False,
        until: int = 0,
        check: Check | None = None,
        movement: Movement | None = None,
        engagement: Engagement | None = None,
        journey_intent: JourneyIntent | None = None,
        settlements: list[Settlement] | None = None,
        stock: Iterable[lots.Flow | None] = (),
        terms: Agreement | None = None,
        choice: str = "",
        comparison: Comparison | None = None,
        influences: dict[str, list[Influence]] | None = None,
        channel: Channel = "observation",
        practice: str = "",
        skill: str = "",
        beneficiary: str = "",
        counterparty: str = "",
    ) -> int:
        place = town or (self.people[actor].town if actor in self.people else "")
        if (
            not site
            and actor in self.people
            and self.people[actor].town == place
            and (not public or presence.present(self, actor, place))
        ):
            site = self.people[actor].site
        seen = perception.audience(self, actor, place, audience, public, site)
        prior: list[int] = []
        if comparison:
            comparison.check(self.serial + 1)
            if (
                actor not in self.people
                or seen
                or signal
                or public
                or channel != "inference"
                or choice != comparison.choice
                or changes != comparison.scores
            ):
                raise Invalid("A private comparison must match the decision made.")
            comparison.verify(self, actor)
            prior.extend(comparison.grounds(self, actor))
        if influences:
            if (
                actor not in self.people
                or seen
                or signal
                or not influences.keys() <= (changes or {}).keys()
            ):
                raise Invalid("Only a private comparison can record personal influences.")
            for effects in influences.values():
                for effect in effects:
                    learned = self.people[actor].development.outlook.get(effect.issue)
                    if not learned or effect != learned.influence(
                        effect.issue, self.day, effect.factor
                    ):
                        raise Invalid("A choice must refer to the person's own expectation.")
                    prior.extend(effect.sources)
        sources = list(dict.fromkeys(i for i in [self.cause, *(causes or []), *prior] if i))
        if any(i > self.serial or i < 1 for i in sources):
            raise Invalid("Missing source or witness")
        self.serial += 1
        event = Event(
            number=self.serial,
            at=self.at,
            actor=actor,
            actor_id=self.people[actor].identity if actor in self.people else 0,
            kind=kind,
            text=text,
            town=place,
            site=site,
            audience=seen,
            channel="notice" if public else channel,
            causes=sources,
            changes=changes or {},
            check=check,
            movement=movement,
            engagement=engagement,
            journey_intent=journey_intent,
            settlements=settlements or [],
            stock=lots.record(self, stock, self.serial) if stock else [],
            terms=terms,
            choice=choice,
            comparison=comparison,
            influences=influences or {},
            skill=skill or practice,
            beneficiary=beneficiary,
            counterparty=counterparty,
            urgent=urgent,
            until=until,
        )
        event.met = perception.encounter(self, event, company)
        if signal:
            event.occasion = signal.occasion(self.at, place, site)
        if signal or movement:
            event.observations = perception.observe(self, event, signal)
        self.events.append(event)
        knowledge.observe(self, event, practice, public=public)
        increase(self.counters, kind, 1)
        view = event.for_viewer(self.player) if self.player else None
        if view and view.kind not in {
            "instruction",
            "question",
            "inquiry",
            "choice",
            "watch",
            "direction",
        }:
            self.trail = (self.trail + [view.text])[-18:]
            matches = self.watching(view.kind, view.text)
            if (view.urgent or matches) and not self.stopping:
                self.stopping = event.number
                self.stop_reason = view.text
                self.interrupted_at = self.at
        return self.serial

    def check(self) -> None:
        for worker, proposal in self.civic.shifts.items():
            proposal.check(self, worker)
        for applicant, paper in self.civic.applications.items():
            paper.check(self, applicant)
        for person, pending in self.reconsider.items():
            pending.check(self, person)

        if (
            self.version != type(self).model_fields["version"].default
            or self.edition not in {"E1", "E2"}
            or set(self.ways) != set(self.towns)
            or set(self.services) != set(self.towns)
            or any(
                not {"water", "market", "landing", "council", "crossing", "post", "rooms"}
                <= places.keys()
                or not set(places.values()) <= self.ways[town].keys()
                for town, places in self.services.items()
            )
            or any(
                home.site not in self.ways.get(home.town, {}) for home in self.economy.homes.values()
            )
            or any(
                parcel.site not in self.ways.get(parcel.town, {})
                for parcel in self.economy.fields.values()
            )
            or any(
                asset.site and asset.site not in self.ways.get(asset.town, {})
                for asset in self.economy.assets.values()
            )
            or any(
                (bool(pool.location) == bool(pool.service))
                or (pool.location or self.services[town].get(pool.service)) not in self.ways[town]
                for town, territory in self.economy.land.items()
                for pool in territory.resources.values()
            )
            or any(
                not set(way.origins) <= places.keys()
                or any(
                    other == name or other not in places or name in places[other].lines
                    for other in way.lines
                )
                for places in self.ways.values()
                for name, way in places.items()
            )
            or any(
                g.town not in self.towns
                or g.person not in self.people
                or g.authority not in self.people
                or not 0 < g.source <= self.serial
                or g.revoked
                and not g.source < g.revoked <= self.serial
                or g.use == "enter"
                and g.subject not in self.ways[g.town]
                or g.use == "mend"
                and g.subject not in self.economy.homes
                for g in self.permits
            )
            or self.at < 0
            or len(self.roll) != len(self.people)
            or any(
                n not in self.people or self.people[n].identity != i for i, n in enumerate(self.roll, 1)
            )
            or self.towns not in ([TOWNS[0]], list(TOWNS))
            or (self.player and self.player not in self.people)
            or any(
                n not in self.people or not self.people[n].alive or due <= self.at
                for n, due in self.civic.imprisoned.items()
            )
            or not self.civic.sentences.keys() <= self.civic.imprisoned.keys()
            or any(not 0 < event <= self.serial for event in self.civic.sentences.values())
            or (
                self.civic.army is not None
                and (
                    self.civic.army.due <= self.at
                    or len(set(self.civic.army.party + self.civic.army.defenders))
                    != len(self.civic.army.party) + len(self.civic.army.defenders)
                    or not 0 < self.civic.army.origin <= self.civic.army.cause <= self.serial
                )
            )
            or any(
                p.return_at and (not p.alive or not p.away or p.return_at < 0)
                for p in self.people.values()
            )
            or any(
                not t.scheduled
                or not self.player
                or t.actor != self.player
                or t.due <= self.at
                or not 0 < t.cause <= self.serial
                or t.anchored
                and not 0 <= t.agreement < t.cause
                or t.holds
                or t.locks
                or t.roles
                or t.batch
                or t.rest
                for t in self.orders
            )
            or bool(self.tasks.keys() & self.travel.keys())
            or any(
                t.verb != "travel"
                or t.actor != n
                or n not in self.people
                or not self.people[n].alive
                or self.people[n].away
                or self.people[n].town != t.town
                or self.people[n].site != t.origin
                or not t.valid_stop(self.at, self.serial)
                or t.item not in self.towns
                or t.item == t.town
                or not 0 <= t.started <= self.at < t.due
                or not 0 < t.cause <= self.serial
                or not 0 <= t.agreement < t.cause
                or not 0 <= t.interrupted <= self.serial
                or t.interrupted
                and t.interrupted <= t.cause
                for n, t in self.travel.items()
            )
            or any(
                t.actor != n
                or n not in self.people
                or not self.people[n].alive
                or t.due <= self.at
                or not 0 <= t.started <= self.at
                or t.town != self.people[n].town
                or not 0 < t.cause <= self.serial
                or not t.valid_release(self.serial)
                or not t.valid_assistance()
                or not t.valid_serving()
                or not t.meal_time()
                or not t.valid_rest(self.at)
                for n, t in self.tasks.items()
            )
            or any(
                t.actor != n
                or not 0 < t.cause <= self.serial
                or t.due <= 0
                or t.elapsed < 0
                or not t.valid_release(self.serial)
                or not t.valid_assistance()
                or not t.valid_serving()
                or not t.meal_time(paused=True)
                or not t.valid_rest(self.at, paused=True)
                for n, t in self.suspended.items()
            )
            or any(
                p.name != n
                or p.town not in self.towns
                or p.site not in self.ways[p.town]
                or p.coins < 0
                or min(p.inventory.values(), default=0) < 0
                or p.age < 0
                or not 0 <= p.health <= 100
                or not p.recovery.valid(self.serial)
                or any(not notice.valid(self, carrier, n) for carrier, notice in p.deliveries.items())
                for n, p in self.people.items()
            )
        ):
            raise Invalid("Inconsistent community checkpoint")
        self.workshop.check(self)

        check_journeys(self)
        check_economy(self)
        check_kin(self)
