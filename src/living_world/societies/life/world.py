"""A fresh D opening reuses regional authoring, never prior campaigns."""

from typing import Literal

from pydantic import Field

from ...domain import ROOT, Check, Invalid, Record, content_digest, digest
from ..living.world import Person
from ..living.world import World as Village
from ..living.world import opening as villages
from ..model import Event
from ..region.events import Chronicle
from ..region.state import COAST, Resident, schedule
from . import material, people
from .contracts import Activity
from .material_types import Material
from .social import Social


class LifeRules(Record):
    edition: Literal[4, 5]
    local_walk: int = Field(gt=0)
    road_journey: int = Field(gt=0)
    memory_days: int = Field(gt=0)
    journal_hours: int = Field(gt=0)
    rain_wear: int = Field(gt=0)
    ordinary_wear: int = Field(gt=0)
    weather: list[str] = Field(min_length=1)


class Belief(Record):
    about: str
    claim: str
    source: str
    via: str
    event: int
    at: int
    confidence: int = Field(ge=0, le=100)
    disputed: bool = False


class Page(Record):
    title: str
    author: str
    owner: str
    place: str
    language: str
    claim: str
    about: str
    source: int
    written: int
    original: int
    condition: int = 100
    public: bool = False
    attributed: str = ""
    technical: bool = False


def no_confidences(values: dict[str, dict[int, str]]) -> bool:
    # Preserve the serialized form and digest of histories predating this field.
    return not values


class World(Village):
    version: int = Field(default=4, ge=4, le=4)
    config: LifeRules
    edition: str = ""
    minds: dict[str, people.Individual] = {}
    social: Social = Social()
    material: Material = Material()
    activities: dict[str, Activity] = {}
    suspended: dict[str, Activity] = {}
    beliefs: dict[str, list[Belief]] = {}
    confidences: dict[str, dict[int, str]] = Field(default_factory=dict, exclude_if=no_confidences)
    literacy: dict[str, list[str]] = {}
    pages: list[Page] = []
    consulted: dict[str, int] = {}
    reservations: dict[str, str] = {}
    ended: bool = False
    events: list[Event] = Field(default_factory=list, exclude=True)
    cause: int = Field(default=0, exclude=True)

    def emit(
        self,
        n: str,
        kind: str,
        text: str,
        audience: list[str] | None = None,
        causes: list[int] | None = None,
        changes: dict[str, int] | None = None,
        check: Check | None = None,
    ) -> int:
        seen = ([n] if n in self.people else []) if audience is None else audience
        if not set(seen) <= self.people.keys():
            raise Invalid("Unknown witness")
        log = Chronicle(self)
        log.events = self.events
        return log.emit(
            n,
            kind,
            text,
            self.cause,
            *(causes or []),
            seen=seen,
            check=check,
            remember=kind
            not in {
                "decision",
                "started",
                "completed",
                "travel",
                "arrived",
                "continued",
                "routine",
                "interrupted",
                "resumed",
                "scored",
                "scheduled",
                "planned",
                "accepted intent",
            },
            **(changes or {}),
        )

    def check(self) -> None:
        super().check()
        if (
            self.edition != rules_id(self)
            or self.people.keys() != self.minds.keys()
            or self.people.keys() != self.beliefs.keys()
        ):
            raise Invalid("Different rule package or missing individual")
        for n, a in self.activities.items():
            if (
                not self.people[n].alive
                or a.start > self.at
                or a.due <= self.at
                or a.site not in self.sites
                or not 0 < a.origin <= self.serial
            ):
                raise Invalid(f"Inconsistent activity for {n}")
        if any(
            p.written > self.at or p.source > self.serial or p.place not in self.sites
            for p in self.pages
        ):
            raise Invalid("Unanchored written evidence")
        if any(n not in self.activities for n in self.reservations.values()):
            raise Invalid("Orphan reservation")
        for recipient, claims in self.confidences.items():
            if recipient not in self.people or any(
                not 0 < source <= self.serial or not phrase.strip() for source, phrase in claims.items()
            ):
                raise Invalid("Missing source or recipient for a confidence")
        material.check(self)


def rules_id(w: World) -> str:
    return content_digest([digest(w.rules), digest(w.config), "D1"])


def opening(seed: int = 42, both: bool = True) -> World:
    if seed != 42:
        raise Invalid("This experiment uses fresh seed 42 only")
    config = LifeRules.model_validate_json((ROOT / "rules" / "life.json").read_bytes())
    w = World.model_validate(villages(seed, both).model_dump() | dict(version=4, config=config))
    w.edition = rules_id(w)
    w.beliefs = {n: [] for n in w.people}
    w.literacy = {n: ["common"] if p.age >= 12 else [] for n, p in w.people.items()}
    people.initialize(w)
    material.initialize(w)
    w.check()
    return w


def validate_name(w: World, n: str) -> None:
    if (
        not n.isalpha()
        or len(n) > 32
        or n.casefold() in {x.casefold() for x in (*w.people, *w.offices, *w.sites, "Mainland")}
    ):
        raise Invalid("Choose a unique given name")


def newcomer(w: World, n: str) -> None:
    validate_name(w, n)
    w.people[n] = Resident(
        age=25,
        work="traveler",
        home="Inn",
        place="Inn",
        voice="",
        history="Arrived today",
        private="",
        ties={},
        birthplace="Mainland",
        residence=COAST,
        vocation="traveler",
        shift="Inn",
        habits=schedule("traveler", 25),
        food=2,
        coins=12,
        standing=False,
    )
    w.initial_cash += 12
    w.initial_food += 2
    w.lives[n] = Person(household="", values="", wish="", self_image="A new arrival")
    w.beliefs[n] = []
    w.literacy[n] = ["common"]
    w.inventories[n] = {}
    people.enroll(w, n)
    material.enroll(w, n)
    w.emit(
        n,
        "arrival",
        f"{n} enters the inn carrying two meals and twelve coins.",
        changes={"food": 2, "coins": 12},
    )
