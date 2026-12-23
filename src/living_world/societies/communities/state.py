"""E2. Local truths, private experience and pending business on one timeline."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field

from ...domain import DAY as DAY
from ...domain import ROOT, Check, Rules
from ...domain import Invalid as Invalid
from ...domain import Record as Record
from ...mechanics import draw as draw
from ...persistence import Conflict as Conflict
from ..life.people import Traits
from .resources import Economy
from .ties import Identity, Society

TOWNS = ("Greyhaven", "Alderwick")
H = 3600
YEAR = 365
SEASONS = ("spring", "summer", "autumn", "winter")
DATA = Path(__file__).resolve().parent.parent


def timestamp(seconds: int) -> str:
    day, t = divmod(seconds, DAY)
    return f"Year {day // YEAR + 1}, day {day % YEAR + 1} · {t // H:02}:{t // 60 % 60:02}"


class Command(Record):
    kind: str
    text: str = Field(default="", max_length=3000)
    target: str = ""
    until: int = 0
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


class Event(Record):
    number: int
    at: int
    actor: str
    town: str
    kind: str
    text: str
    audience: list[str]
    causes: list[int] = []
    changes: dict[str, int] = {}
    check: Check | None = None
    urgent: bool = False
    until: int = 0
    movement: Movement | None = None
    choice: str = ""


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


class Person(Identity):
    name: str
    town: str
    age: int = 25
    home: str = ""
    site: str = "Square"
    work: str = "traveler"
    alive: bool = True
    away: bool = False
    health: int = 100
    hunger: int = 0
    thirst: int = 0
    claim_order: int = 0
    considered: dict[str, str] = {}
    labor: int = 8
    coins: int = 0
    arrears: int = 0
    debts: dict[str, int] = {}
    inventory: dict[str, int] = {}
    skills: dict[str, int] = {}
    goal: str = ""
    known_docs: list[str] = []
    readings: dict[str, str] = {}
    voice: str = ""
    pastime: str = "walk"
    traits: dict[str, int] = {}
    focus: Pursuit | None = None
    needs: dict[str, int] = {}
    known: list[int] = []
    record: list[str] = []
    protected: list[str] = []
    contacts: dict[str, int] = {}
    pending_harm: int = 0


class Hearing(Record):
    person: str
    respondent: str
    town: str
    subject: str
    due: int
    source: int
    support: list[str] = []
    opposition: list[str] = []
    evidence: list[int] = []
    incumbent: str = ""


class Expedition(Record):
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


class Civic(Record):
    leaders: dict[str, str] = {}
    mandate: dict[str, int] = {}
    rate: dict[str, int] = {}
    records: dict[str, str] = {}
    custody: dict[str, str] = {}
    orders: list[Hearing] = []
    army: Expedition | None = None
    construction: dict[str, int] = {}
    claims: dict[str, int] = {}
    issued: int = 0
    seized: dict[str, int] = {}
    imprisoned: dict[str, int] = {}
    suspicion: dict[str, dict[str, int]] = {}
    adjudicated: dict[int, int] = {}
    service: dict[str, int] = {}
    last_war: int = -1
    toll: dict[str, int] = {}
    votes: dict[str, int] = {}


class Task(Record):
    actor: str
    verb: str
    target: str = ""
    item: str = ""
    units: int = 1
    due: int = 0
    started: int = 0
    cause: int = 0
    scheduled: bool = False


class Appeal(Record):
    person: str
    item: str
    amount: int
    source: int
    town: str
    due: int
    witnesses: list[str]
    peer: str = ""
    refused: list[str] = []
    pledged: list[str] = []
    causes: list[int] = []
    attempts: dict[str, int] = {}
    blocked: dict[str, int] = {}
    revised: bool = False


class World(Record):
    version: int = 7
    edition: str = "E2"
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
    travel: dict[str, int] = {}
    destinations: dict[str, str] = {}
    tasks: dict[str, Task] = {}
    suspended: dict[str, Task] = {}
    watches: list[str] = []
    orders: list[Task] = []
    player: str = ""
    routines: bool = False
    ended: bool = False
    serial: int = 0
    events: list[Event] = Field(default_factory=list, exclude=True)
    stopping: int = 0
    cause: int = Field(default=0, exclude=True)
    local: bool = False
    model: str = ""
    next_turn: int = 0
    counters: dict[str, int] = {}
    signatures: dict[str, str] = {}
    counsel: dict[str, str] = {}
    waiting: int = 0
    waiting_watch: str = ""
    player_notices: dict[str, str] = {}
    appeals: dict[str, Appeal] = {}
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

    def living(self) -> list[str]:
        return sorted(n for n, p in self.people.items() if p.alive and not p.away)

    def population(self) -> dict[str, int]:
        """Use one residence convention for losses, endpoint and annual counts."""
        result = dict.fromkeys(self.towns, 0)
        for n, p in self.people.items():
            if p.alive and not p.away and n not in self.travel:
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
        public: bool = False,
        urgent: bool = False,
        until: int = 0,
        check: Check | None = None,
        movement: Movement | None = None,
        choice: str = "",
    ) -> int:
        place = town or (self.people[actor].town if actor in self.people else "")
        seen = set(audience if audience is not None else ([actor] if actor in self.people else []))
        if public and place:
            seen.update(
                n
                for n, p in self.people.items()
                if p.town == place and p.alive and not p.away and n not in self.travel
            )
        sources = list(dict.fromkeys(i for i in [self.cause, *(causes or [])] if i))
        if any(i > self.serial or i < 1 for i in sources) or any(n not in self.people for n in seen):
            raise Invalid("Missing source or witness")
        self.serial += 1
        event = Event(
            number=self.serial,
            at=self.at,
            actor=actor,
            kind=kind,
            text=text,
            town=place,
            audience=sorted(seen),
            causes=sources,
            changes=changes or {},
            check=check,
            movement=movement,
            choice=choice,
            urgent=urgent,
            until=until,
        )
        self.events.append(event)
        self.counters[kind] = self.counters.get(kind, 0) + 1
        if self.player in seen and kind not in {
            "instruction",
            "question",
            "inquiry",
            "choice",
            "watch",
            "direction",
        }:
            self.trail = (self.trail + [text])[-18:]
            matches = any(
                w and w.casefold() in (kind + " " + text).casefold()
                for w in [*self.watches, self.until_watch]
            )
            if (urgent or matches) and not self.stopping:
                self.stopping = event.number
                self.stop_reason = text
                self.interrupted_at = self.at
        return self.serial

    def check(self) -> None:
        from . import economy, kin

        if (
            self.version != type(self).model_fields["version"].default
            or self.edition not in {"E1", "E2"}
            or self.at < 0
            or self.towns not in ([TOWNS[0]], list(TOWNS))
            or (self.player and self.player not in self.people)
            or self.travel.keys() != self.destinations.keys()
            or any(t <= self.at for t in self.travel.values())
            or any(t.actor != n or t.due <= self.at for n, t in self.tasks.items())
            or any(
                p.name != n
                or p.town not in self.towns
                or p.coins < 0
                or min(p.inventory.values(), default=0) < 0
                or p.age < 0
                or not 0 <= p.health <= 100
                for n, p in self.people.items()
            )
        ):
            raise Invalid("Inconsistent community checkpoint")
        economy.check(self)
        kin.check(self)


def founding(seed: int = 42, both: bool = True) -> World:
    """Reuse only the audited names, profiles and household groupings of the old fixture."""
    towns = list(TOWNS) if both else [TOWNS[0]]
    w = World(
        seed=seed,
        towns=towns,
        rules=Rules.model_validate_json((ROOT / "rules/core.json").read_bytes()),
        treasury=dict.fromkeys(towns, 1250),
        weather=dict.fromkeys(towns, "fair"),
    )
    homes = {
        n: line.split("|")[0]
        for line in (DATA / "living/homes.txt").read_text().splitlines()[1:]
        for n in line.split("|")[1].split()
    }
    rows = {
        r.split("|")[0]: r.split("|")[1:]
        for r in (DATA / "life/traits.txt").read_text().splitlines()[1:]
    }
    for town, path in zip(towns, ["greyhaven.txt", "region/alderwick.txt"], strict=False):
        for row in (DATA / path).read_text().splitlines()[1:]:
            n, years, job, *_, voice, background, friend, concern = row.split("|")
            traits, aptitude, pastime, value = rows[n]
            # Old secrets are reported concerns. No deed or debt exists by virtue of text.
            w.people[n] = Person(
                name=n,
                age=int(years),
                home=homes[n],
                work=job,
                town=town,
                voice=voice,
                goal=background.split("wants ")[-1] if "wants " in background else value,
                traits=dict(zip(Traits.model_fields, map(int, traits.split()), strict=True)),
                pastime=pastime,
                protected=[concern],
                record=[f"My recollection · {background}"],
            )
    return w


def opening(seed: int = 42, both: bool = True) -> World:
    from . import economy, kin, politics

    w = founding(seed, both)
    kin.initialize(w)
    economy.initialize(w)
    politics.initialize(w)
    w.check()
    return w
