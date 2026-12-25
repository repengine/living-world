"""A person's kin, obligations and point of view outlive individual encounters."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..domain import Record
from .claims import Dispatch
from .claims import bounded as bounded
from .credit import Advice
from .experience import Letter
from .knowledge import Memory
from .knowledge import remember as remember
from .resources import RoomOffer
from .shipments import FreightReport


class Clothing(Record):
    condition: int = Field(default=180, ge=0)
    original: int = Field(default=180, gt=0)
    maker: str = ""
    source: int = 0
    warning: int = 0
    exposed: int = 0
    fatigue: int = 0
    sheltered: bool = True
    obstacle: str = ""
    nights: int = 0


class Bond(Record):
    first_day: int = -1
    familiarity: int = 0
    trust: int = 0
    affection: int = 0
    respect: int = 0
    resentment: int = 0
    last: int = 0
    last_day: int = -1
    kind: str = ""
    shared: int = 0
    gratitude: int = 0
    obligation: int = 0
    hostility_since: int = -1
    remembered_harm: int = 0

    @property
    def attachment(self) -> int:
        return self.affection + self.trust // 3 + self.gratitude // 4


class Pregnancy(Record):
    due: int
    other: str
    event: int
    warned: bool = False


class Mentorship(Record):
    """Mutual interest after practice, without an appointment or an obligation."""

    teacher: str = Field(min_length=1)
    skill: str = Field(min_length=1)
    since: int = Field(ge=0)
    last: int = Field(ge=0)
    practice: int = Field(gt=0)
    source: int = Field(gt=0)

    def covers(self, teacher: str, skill: str) -> bool:
        return (self.teacher, self.skill) == (teacher, skill)


class Identity(Memory):
    mailbox: list[Letter] = []
    awaiting: dict[str, int] = {}
    addresses: dict[str, str] = {}
    host_directory: dict[str, str] = {}
    last_appeal: int = 0
    appeal_item: str = ""
    appeal_pressure: int = 0
    born: int = 0
    died: int = -1
    origin: int = 0
    partner: str = ""
    union: int = 0
    parents: list[str] = []
    guardian: str = ""
    raised_by: list[str] = []
    children: list[str] = []
    unannounced: list[str] = []

    def received(self, other: str, number: int) -> Letter | None:
        return next(
            (m for m in self.mailbox if m.posting and m.event == number and m.other == other), None
        )

    @property
    def known_children(self) -> list[str]:
        return [n for n in self.children if n not in self.unannounced]

    @property
    def known_partner(self) -> str:
        return self.partner or (self.widowed if self.widowed not in self.losses else "")

    bonds: dict[str, Bond] = {}
    customs: dict[str, int] = {}
    grief: int = 0
    widowed: str = ""
    gestates: bool = False
    pregnancy: Pregnancy | None = None
    recover_until: int = 0
    sick_until: int = 0
    danger_since: int = -1
    danger_event: int = 0
    illness_source: int = 0
    frail: bool = False
    formation: int = 0
    care_root: int = 0
    lineage: list[str] = []
    family_after: int = 0
    court_after: int = 0
    aptitude: dict[str, int] = {}
    mentorship: Mentorship | None = None
    learned_from: dict[str, int] = {}
    prior_work: str = ""
    household_since: int = 0
    former_home: str = ""
    former_host: str = ""
    former_town: str = ""
    seeking_home: str = ""
    next_move: int = 0
    about_move: int = 0
    lodging_retry: dict[str, int] = {}
    lodging_evidence: dict[str, int] = {}
    route_notice: int = 0
    return_at: int = 0
    will: str = ""
    bequest: int = 0
    estate_source: int = 0
    generation: int = 0
    care_day: int = -1
    care_hours: int = 0
    clothing: Clothing = Clothing()
    last_exchange: int = -1
    refusal_until: dict[str, int] = {}
    retry_work: dict[str, int] = {}


class Offer(Record):
    actor: str
    target: str
    kind: str
    item: str = ""
    units: int = Field(default=1, gt=0)
    event: int
    expires: int
    accepted: int = 0
    due: int = 0
    contributions: dict[str, int] = {}
    site: str
    plot: str = ""
    landlord: str = ""
    beneficiary: str = ""
    store: str = ""
    goods: dict[str, dict[str, int]] = {}
    delivered: int = 0
    receipts: list[int] = []
    impediments: dict[str, int] = {}
    town: str = ""

    def terms(self) -> str:
        """What both parties were offered, without later progress or private reasons."""
        n, k = self.actor, self.target
        if self.kind == "pledge":
            return f"{n} will bring {self.units} {self.item} to {k}."
        if self.kind == "project":
            if self.plot:
                return (
                    f"{n} and {k} will work at {self.plot}, for {self.beneficiary}, "
                    f"on different days without pay. {n} goes first."
                )
            if self.item == "supper":
                return f"{n} supplies one grain. {k} supplies one fuel and cooks. {n} gets one portion. {k} keeps the rest."
            return (
                f"{n} and {k} will each work one {self.item} shift and pool the output. "
                f"Each gets half. Any odd unit goes to whoever contributed more of it, or {n} on a tie."
            )
        return {
            "adopt": f"{n} asked {k} for permission to adopt {self.item}.",
            "partner": f"{n} asked {k} to become partners.",
            "family": f"{n} asked {k} to plan for a child.",
            "gather": f"{n} invited {k} to join a gathering.",
            "visit": f"{n} asked {k} for a visit.",
        }[self.kind]


class Stay(Record):
    """A personal right to sleep here, distinct from household membership."""

    home: str
    site: str
    offer: RoomOffer
    source: int = Field(gt=0)
    admitted: int = Field(ge=0)
    until: int = Field(gt=0)


class Lodging(Record):
    posted: int = 0
    return_town: str = ""
    request: int = 0
    continuing: bool = False
    site: str = ""
    host: str
    home: str
    town: str
    source: int
    expires: int
    consent: int = 0
    declined: bool = False
    obstacle: str = ""
    due: int = 0
    guardian: str = ""
    moving: bool = False
    companions: list[str] = []


class Deposit(Record):
    site: str
    town: str
    owner: str
    source: int


class Pickup(Record):
    """A person's report about goods awaiting collection. The parcel can since have moved."""

    deposit: Deposit
    item: str
    amount: int = Field(gt=0)
    evidence: int = Field(gt=0)


class Estate(Record):
    event: int
    heir: str
    at: int
    claimants: list[str] = []
    debt: int = 0
    coin: int = 0
    contested_by: str = ""
    resolved: int = 0
    review: int = 0
    ruling: Literal["open", "held", "adjusted", "upheld"] = "open"


class Registration(Record):
    destination: str
    filing: int = Field(gt=0)
    receipt: int = Field(gt=0)


class Postmark(Record):
    registration: int = Field(gt=0)
    town: str
    destination: str
    sent: int = Field(ge=0)
    event: int = Field(gt=0)


class Notice(Record):
    town: str
    posted: int
    address: str = ""
    expires: int = 0
    reply_to: int = 0
    answers: int = 0
    account: Dispatch | None = None
    statement: Advice | None = None
    shipment: int = 0
    loss: FreightReport | None = None
    pickup: Pickup | None = None
    attempted: list[str] = []
    collection: str = ""
    relays: list[Postmark] = []
    at_desk: int | None = None
    recipient: str
    source: int
    subject: str
    due: int
    kind: str
    text: str

    @property
    def departure(self) -> str:
        return self.relays[-1].town if self.relays else self.town

    @property
    def sent(self) -> int:
        return self.relays[-1].sent if self.relays else self.posted

    @property
    def destination(self) -> str:
        return self.relays[-1].destination if self.relays else self.address

    def evidence(self) -> list[int]:
        return [self.source, *(leg.event for leg in self.relays)]


class Society(Record):
    forwarding: dict[str, dict[str, Registration]] = {}
    notices: list[Notice] = []
    lodging: dict[str, Lodging] = {}
    stays: dict[str, Stay] = {}
    deposits: dict[str, Deposit] = {}
    offers: list[Offer] = []
    estates: dict[str, str] = {}
    probate: dict[str, Estate] = {}
    births: int = 0
    arrivals: int = 0
    departures: int = 0
    journeys: int = 0
    broken: int = 0
    kept: int = 0
    unions: int = 0
    separations: int = 0
    adoptions: int = 0
    mentorships: int = 0
    projects: int = 0
    last_kin: int = -1
    last_social: int = -1


def bond(p: Identity, other: str) -> Bond:
    if other not in p.bonds:
        p.bonds[other] = Bond()
    return p.bonds[other]
