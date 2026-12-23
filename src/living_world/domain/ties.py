"""A person's kin, obligations and point of view outlive individual encounters."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..domain import Record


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


class History(Record):
    at: int
    event: int
    kind: str
    other: str = ""
    text: str = ""


class Pregnancy(Record):
    due: int
    other: str
    event: int
    warned: bool = False


class Report(Record):
    """A claim with its own transmission history, separate from an eyewitness memory."""

    subject: str
    kind: str
    source: str
    heard: int
    origin: int
    day: int
    confidence: int
    weight: int = 0
    corrected: int = 0
    passed: list[str] = []
    invented: bool = False


class Identity(Record):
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
    bonds: dict[str, Bond] = {}
    memories: list[History] = []
    milestones: list[History] = []
    reputation: dict[str, int] = {}
    gossip: list[Report] = []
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
    apprentice: str = ""
    apprentice_since: int = -1
    learned_from: dict[str, int] = {}
    prior_work: str = ""
    household_since: int = 0
    former_home: str = ""
    former_town: str = ""
    seeking_home: str = ""
    next_move: int = 0
    about_move: int = 0
    lodging_retry: dict[str, int] = {}
    lodging_evidence: dict[str, int] = {}
    route_notice: int = 0
    return_day: int = 0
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
    impediments: dict[str, int] = {}
    town: str = ""


class Lodging(Record):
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
    town: str
    owner: str
    source: int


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


class Notice(Record):
    recipient: str
    source: int
    subject: str
    due: int
    kind: str
    text: str


class Society(Record):
    notices: list[Notice] = []
    lodging: dict[str, Lodging] = {}
    inn_register: dict[str, str] = {}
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
    apprenticeships: int = 0
    projects: int = 0
    last_kin: int = -1
    last_social: int = -1


def remember(
    p: Identity, at: int, event: int, kind: str, text: str, other: str = "", *, milestone: bool = False
) -> None:
    """Long and short autobiographical summaries point into the immutable journal."""
    item = History(at=at, event=event, kind=kind, text=text, other=other)
    p.memories = (p.memories + [item])[-10:]
    if milestone:
        p.milestones = (p.milestones + [item])[-20:]


def bond(p: Identity, other: str) -> Bond:
    if other not in p.bonds:
        p.bonds[other] = Bond()
    return p.bonds[other]


def bounded(value: int) -> int:
    return min(100, max(-100, value))
