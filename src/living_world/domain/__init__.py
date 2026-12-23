"""The durable language of a campaign. No client or database dependencies."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[3]
DAY = 86400
MODES = Literal["Action", "Dialogue", "Direction", "Time", "Inquiry"]
ROLES = (
    "Architect",
    "Character Author",
    "Interpreter",
    "Character",
    "Faction",
    "Adjudicator",
    "Director",
    "Narrator",
    "Critic",
    "Guide",
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def digest(obj: Record) -> str:
    return content_digest(obj.model_dump())


def content_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Rules(Record):
    version: Literal["1", "2", "3"]
    sides: int
    success: int
    mixed: int
    min_modifier: int
    max_modifier: int
    recovery_days: dict[str, int]
    training_days: list[int]


class Place(Record):
    detail: str
    routes: dict[str, int] = {}
    district: str = ""
    restricted: bool = False
    shore: bool = False


class Report(Record):
    claim: str
    source: str
    when: int
    status: Literal["witnessed", "reported", "suspected", "disputed", "established", "false"] = (
        "witnessed"
    )


class Tie(Record):
    feelings: dict[str, str] = {}
    memories: list[str] = []
    promises: list[str] = []


class Wound(Record):
    cause: str
    severity: Literal["minor", "significant", "severe", "critical", "permanent", "fatal"]
    due: int | None = None
    treated: bool = False


class Pursuit(Record):
    site: str
    activity: str
    change: str
    recollection: str
    efforts: int = Field(default=0, ge=0, le=4)


class Person(Record):
    occupation: str
    place: str
    home: str
    work: str
    voice: str
    goal: str
    greeting: str
    history: str = ""
    household: str = ""
    appearance: str = ""
    age: int = Field(default=26, ge=0)
    alive: bool = True
    principal: bool = False
    coins: int = Field(default=12, ge=0)
    skills: dict[str, int] = {}
    lessons: dict[str, list[int]] = {}
    achievements: list[str] = []
    wounds: list[Wound] = []
    ties: dict[str, Tie] = {}
    beliefs: list[Report] = []
    known: list[str] = []
    visited: list[str] = []
    plan: str = ""
    experiences: list[str] = []
    recent_details: list[str] = Field(default_factory=list, max_length=4)
    projects: dict[str, int] = {}
    kin: dict[str, str] = {}
    partner: str = ""
    personal_progress: int = 0
    pursuit: Pursuit | None = None
    milestones: list[str] = []
    calendar: dict[str, int] = {}
    court_release: int | None = None
    reputation: dict[str, list[str]] = {}
    allegations: list[str] = []
    business: str = ""
    membership: str = ""
    debts: dict[str, int] = {}

    @property
    def needs_rest(self) -> bool:
        return any(x.severity in ("critical", "severe") for x in self.wounds)

    def tie(self, name: str) -> Tie:
        return self.ties.setdefault(name, Tie())


class Group(Record):
    leader: str
    agenda: str
    funds: int = Field(default=120, ge=0)
    progress: int = Field(default=0, ge=0)
    site: str
    project: str
    finished: bool = False
    supply: int = Field(default=2, ge=0)
    morale: int = Field(default=2, ge=0, le=4)
    strength: int = Field(default=4, ge=0)
    truces: list[str] = []
    decision: str = ""
    vacancy: int = 0

    def hiring(self, at: int) -> bool:
        return self.vacancy >= at + 8 * 3600 and self.funds >= 5


class Item(Record):
    owner: str
    holder: str
    price: int = Field(default=1, gt=0)
    detail: str


class Letter(Record):
    sender: str
    recipient: str
    body: str
    due: int
    response: bool = False
    status: Literal["in transit", "delivered", "intercepted"] = "in transit"


class Mystery(Record):
    truth: str
    clue: str
    witness: str
    rumour: str
    site: str


class Culture(Record):
    technology: str = ""
    power_limits: str = ""
    requires_shore: bool = False
    customs: list[str] = Field(default_factory=list, max_length=8)


class Dispute(Record):
    sponsor: str
    opponent: str
    notice: str
    finding: str
    old_detail: str
    mediated: bool = False


class Setting(Record):
    title: str
    premise: str
    start: str
    currency: str
    craft: str
    power: str
    effect: str
    people: dict[str, Person]
    places: dict[str, Place]
    groups: dict[str, Group]
    items: dict[str, Item]
    mystery: Mystery
    festival: str
    culture: Culture = Culture()
    dispute: Dispute | None = None

    @model_validator(mode="after")
    def validate_graph(self) -> Self:
        if (
            self.start not in self.places
            or self.mystery.site not in self.places
            or self.mystery.witness not in self.people
            or not self.groups
        ):
            raise ValueError("Missing origin, witness, evidence site or institution")
        for table in (self.people, self.places, self.groups, self.items):
            if len({n.strip().casefold() for n in table if n.strip()}) != len(table):
                raise ValueError("Ambiguous names")
        seen: set[str] = set()
        todo = [self.start]
        while todo:
            site = todo.pop()
            if site in seen:
                continue
            seen.add(site)
            for dest, cost in self.places[site].routes.items():
                if dest not in self.places or cost < 1 or dest == site:
                    raise ValueError("Invalid travel route")
                todo.append(dest)
        if seen != set(self.places):
            raise ValueError("Unreachable site")
        for name, p in self.people.items():
            if (
                not {p.place, p.home, p.work} <= seen
                or (p.pursuit and p.pursuit.site not in seen)
                or name in p.ties
                or name in p.debts
                or not p.debts.keys() <= self.people.keys()
                or any(v <= 0 for v in p.debts.values())
                or not p.ties.keys() <= self.people.keys()
                or not set(p.known) <= self.people.keys()
                or name in p.known
                or not p.kin.keys() <= self.people.keys()
                or (
                    p.partner
                    and (
                        p.partner == name
                        or p.partner not in self.people
                        or self.people[p.partner].partner != name
                    )
                )
                or any(not 0 <= v <= 4 for v in p.skills.values())
            ):
                raise ValueError("Invalid resident")
        for g in self.groups.values():
            if g.leader not in self.people or g.site not in seen:
                raise ValueError("Invalid institution")
        if self.dispute:
            d = self.dispute
            if d.sponsor == d.opponent or d.sponsor not in self.groups or d.opponent not in self.groups:
                raise ValueError("Invalid parties to a dispute")
            group = self.groups[d.sponsor]
            if not group.finished and d.old_detail not in self.places[group.site].detail:
                raise ValueError("Dispute refers to a missing condition")
        for item in self.items.values():
            if item.owner not in self.people or item.holder not in self.people:
                raise ValueError("Invalid custody")
        return self


class World(Setting):
    narration_version: Literal[1, 2, 3, 4] = 1
    player: str
    seed: int
    rules: Rules
    at: int = 9 * 3600
    streams: dict[str, int] = {}
    letters: list[Letter] = []
    news: list[Report] = []
    models: dict[str, str] = {}
    creation_brief: str = ""
    lived_days: int = 0
    ended: bool = False
    year_days: int = Field(default=365, ge=30, le=1000)
    season_names: list[str] = ["Spring", "Summer", "Autumn", "Winter"]
    births: dict[str, int] = {}
    stock: int = 20
    inquiry: bool = False
    prices: dict[str, int] = {"treatment": 2, "rent": 5, "shift": 3}

    @property
    def pc(self) -> Person:
        return self.people[self.player]

    @property
    def day(self) -> int:
        return self.at // DAY + 1

    def has_evidence(self) -> bool:
        return any(
            r.claim == self.mystery.clue
            and (self.rules.version != "3" or r.status == "witnessed" and r.source == self.mystery.site)
            for r in self.pc.beliefs
        )

    def has_testimony(self) -> bool:
        return any(
            r.claim == self.mystery.truth
            and (
                self.rules.version != "3"
                or r.status == "established"
                and r.source == self.mystery.witness
            )
            for r in self.pc.beliefs
        )

    def can_mediate(self) -> bool:
        d = self.dispute
        return bool(
            d
            and not self.groups[d.sponsor].finished
            and self.groups[d.sponsor].site == self.pc.place
            and any(
                r.claim == d.finding
                and r.source == self.groups[d.sponsor].site
                and r.status == "witnessed"
                for r in self.pc.beliefs
            )
        )


class Check(Record):
    marker: Literal["resolved-by-engine"] = "resolved-by-engine"
    expression: str
    trigger: str
    input: dict[str, int]
    seed: int
    dice: list[int]
    total: int
    result: Literal["success", "cost", "setback"]
    delta: str

    def summary(self) -> dict[str, object]:
        return self.model_dump(include={"marker", "trigger", "total", "result", "delta"})


class Event(Record):
    kind: str
    at: int
    actor: str
    text: str
    audience: list[str]
    check: Check | None = None


class Command(Record):
    key: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=0)
    mode: MODES = "Action"
    text: str = Field(min_length=1, max_length=4000)
    target: str = ""
    pace: Literal["Moment", "Conversation", "Scene", "Routine", "Until needed"] = "Scene"
    models: dict[str, str] | None = None


class Premise(Record):
    setting: Literal["Veyra", "Far Lantern", "Custom"] = "Veyra"
    name: str = Field(min_length=1, max_length=60)
    background: str = Field(default="Apprentice", min_length=1, max_length=1400)
    premise: str = Field(default="", max_length=6000)
    seed: int = Field(ge=0, le=2**53 - 1, default=42)
    models: dict[str, str] = {}


class Turn(Record):
    events: list[Event] = []
    line: str = ""

    def emit(
        self,
        w: World,
        kind: str,
        text: str,
        actor: str = "",
        audience: list[str] | None = None,
        check: Check | None = None,
    ) -> None:
        self.events.append(
            Event(
                kind=kind,
                at=w.at,
                actor=actor or w.player,
                text=text,
                audience=[w.player] if audience is None else audience,
                check=check,
            )
        )

    def visible(self, w: World) -> list[Event]:
        return [e for e in self.events if w.player in e.audience]


class Invalid(ValueError):
    """A choice cannot be carried out. Keep the prior revision."""


class Conflict(RuntimeError):
    pass
