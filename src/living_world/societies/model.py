"""Data carried by a branch. Time is seconds since local midnight on day one."""

from pathlib import Path
from typing import Literal

from pydantic import Field

from ..domain import ROOT, Check, Invalid, Record, Rules


class Memory(Record):
    event: int
    at: int
    source: str
    kind: str
    text: str


class Mind(Record):
    age: int
    work: str
    home: str
    place: str
    voice: str
    history: str
    private: str
    ties: dict[str, str]
    skills: dict[str, int] = {"craft": 2, "social": 1}
    coins: int = 12
    food: int = 10
    alive: bool = True
    conditions: list[str] = []
    debts: dict[str, int] = {}
    promises: dict[str, str] = {}
    opinions: dict[str, str] = {}
    recent: list[Memory] = []
    remembered: list[Memory] = []
    reviews: int = 0
    plan: str = ""
    next_at: int = 0
    wake_on: list[str] = []
    trigger: str = ""
    cause: int = 0
    destination: str = ""
    arrival: int = 0
    busy: int = 0
    partner: str = ""
    guardian: str = ""
    hungry_days: int = 0
    sick_until: int = 0
    last_report: int = -86400
    exchanges: int = 0


class Body(Record):
    members: list[str]
    mandate: str
    funds: int = 20
    next_at: int = 0
    policy: str = ""
    minutes: list[str] = []


class Parcel(Record):
    at: int
    sender: str
    target: str
    claim: str
    cause: int


class Society(Record):
    version: Literal[1] = 1
    setting: str
    seed: int
    rules: Rules
    streams: dict[str, int] = {}
    at: int = 0
    serial: int = 0
    people: dict[str, Mind]
    places: list[str]
    groups: dict[str, Body]
    assets: dict[str, str] = {}
    offers: dict[str, int] = {}
    births: dict[str, int] = {}
    stock: int = 60
    treasury: int = 0
    weather: str = "clear"
    shipment: int = 86400 * 14
    parcels: list[Parcel] = []
    player: str = ""
    facts: dict[str, str] = {}
    routes: dict[str, str] = {}
    supply: str = "grain"
    conditions: list[str] = ["fair", "wind", "rain", "storm"]
    resource: str = "harvest"

    def check(self) -> None:
        for n, a in self.people.items():
            if (
                a.place not in self.places
                or a.home not in self.places
                or (a.destination and a.destination not in self.places)
                or min(a.food, a.coins) < 0
                or not (a.ties.keys() | a.debts.keys() | a.promises.keys()) <= self.people.keys()
                or (a.partner and self.people[a.partner].partner != n)
                or (a.guardian and a.guardian not in self.people)
                or any(m.event > self.serial or m.at > self.at for m in a.recent + a.remembered)
            ):
                raise Invalid(f"Broken resident state for {n}")
        if (
            not set(self.assets.values()) <= self.people.keys()
            or not self.offers.keys() <= self.assets.keys()
            or min(self.stock, self.treasury) < 0
            or any(
                g.funds < 0 or not set(g.members) <= self.people.keys() for g in self.groups.values()
            )
            or (self.player and self.player not in self.people)
        ):
            raise Invalid("Invalid institutional or player state")


class Event(Record):
    number: int
    at: int
    actor: str
    kind: str
    text: str
    audience: list[str]
    causes: list[int] = []
    check: Check | None = None
    changes: dict[str, int] = {}


class Proposal(Record):
    intent: str = Field(min_length=1, max_length=500)
    motive: str = Field(default="", max_length=300)
    plan: str = Field(default="", max_length=400)
    wake_on: list[str] = Field(default=[], max_length=4)
    trigger: str = Field(default="", max_length=180)
    deadline: str = Field(default="", max_length=140)
    hours: int = Field(default=336, ge=1, le=720)
    target: str = ""
    speech: str = Field(default="", max_length=500)
    reflection: str = Field(default="", max_length=200)
    # Optional physical commitments, independent of the open intention.
    travel: str = ""
    give: int = Field(default=0, ge=0, le=10000)
    promise: str = Field(default="", max_length=240)
    item: str = ""
    price: int = Field(default=0, ge=0, le=10000)
    share: int = Field(default=0, ge=0, le=10000)
    bond: Literal["", "partner", "separate", "family"] = ""
    fulfill: bool = False
    vote: bool | None = None
    routine: bool = False


class Ruling(Record):
    ordinary: str = Field(min_length=1, max_length=500)
    uncertain: bool = False
    skill: Literal["craft", "social"] = "craft"
    resistance: int = Field(default=1, ge=0, le=4)
    cost: str = ""
    setback: str = ""
    duration: int = Field(default=3600, ge=60, le=86400)
    condition: str = Field(default="", max_length=120)


class Command(Record):
    kind: Literal["advance", "delay", "enter", "action", "say", "direction", "wait", "inquiry"]
    until: int = 0
    actor: str = ""
    target: str = ""
    text: str = Field(default="", max_length=2000)


def create(scenario: str = "village", seed: int = 42) -> Society:
    if scenario not in {"station", "town", "village"}:
        raise Invalid("Unknown society")
    station = scenario == "station"
    homes = ["Boats", "Yard", "Fields", "Exchange", "Inn", "Chapel"]
    people: dict[str, Mind] = {}
    rows = Path(__file__).with_name("greyhaven.txt").read_text().splitlines()[1:]
    for i in range(100 if scenario == "town" else 30):
        name, age, work, voice, story, contact, concern = rows[i % 30].split("|")
        suffix = f" {i // 30 + 1}" if i >= 30 else ""
        dept = sum(i % 30 >= x for x in (6, 11, 17, 21, 26))
        home = homes[dept] + suffix
        if station:
            home = ["Dock", "Fabrication", "Hydroponics", "Supply", "Habitat", "Medical"][
                homes.index(home)
            ]
            work = (
                ["pilot", "technician", "grower", "quartermaster", "steward", "medic"][dept]
                if int(age) >= 18
                else "cadet"
            )
            story = (
                f"Orbital shift {i % 3 + 1}. Trained with {contact}. Wants "
                + [
                    "fair oxygen rations",
                    "transfer to Earth",
                    "safer airlocks",
                    "independent power",
                    "a quiet berth",
                ][i % 5]
            )
            concern = [
                "suspects a faulty gauge",
                "owes a shift",
                "lost a clearance badge",
                "is homesick",
            ][i % 4]
        peers = {contact: "trusted confidant"}
        if suffix:
            peers[name] = "former neighbor"
            story += f". Newly arrived in ward {i // 30 + 1}."
        people[name + suffix] = Mind(
            age=int(age),
            work=work,
            home=home,
            place=home,
            voice=voice,
            history=story,
            private=concern,
            ties=peers,
            next_at=i * 600,
            skills={"craft": min(int(age) // 12, 4), "social": 1 + i % 3},
        )
    for n, a in people.items():
        family = [k for k, p in people.items() if p.home == a.home and n != k]
        for k in family:
            a.ties.setdefault(k, "household")
        if a.age < 18:
            a.guardian = family[0]
    for x, y in [("Ewan", "Iona"), ("Jon", "Vera"), ("Fara", "Dain"), ("Bess", "Corin")]:
        people[x].partner = y
        people[y].partner = x
    people["Ewan"].debts["Mira"] = 6
    people["Kit"].promises["Bess"] = "Ask about a trial shift"
    groups = {}
    for i, (members, goal) in enumerate(
        [
            ("Ada Mira Jon Bess Fara", "allocate common reserves"),
            ("Leo Esme Dain", "care for dependents"),
            ("Ewan Ruan Alys", "manage shared equipment"),
            ("Bess Sela Bran", "finish commissions"),
            ("Mira Nell Cato", "collect debts"),
            ("Fara Dain Ren", "house arrivals"),
        ]
    ):
        title = (
            ["Command", "Clinic", "Pilots", "Engineering", "Logistics", "Habitation"]
            if station
            else ["Council", "Shrine", "Fleet", "Shipyard", "Trading house", "Innkeepers"]
        )[i]
        groups[title] = Body(members=members.split(), mandate=goal, next_at=(i + 1) * 86400)
    for j in range(30, len(people), 10):
        groups[f"Ward {j // 10}"] = Body(
            members=list(people)[j : j + 5], mandate="coordinate neighborhood trade", next_at=j * 3600
        )
    w = Society(
        setting=scenario,
        seed=seed,
        rules=Rules.model_validate_json((ROOT / "rules/core.json").read_text()),
        people=people,
        groups=groups,
        places=sorted({a.home for a in people.values()})
        + (["Concourse", "Airlock"] if station else ["Market", "Quay", "Well"]),
        stock=2 * len(people),
    )
    w.assets = {"service drone" if station else "handcart": "Mira"}
    w.offers = {next(iter(w.assets)): 4}
    if station:
        w.conditions = ["nominal", "radiation watch", "eclipse", "power outage"]
        w.supply = "oxygen"
        w.resource = "recycling"
    w.check()
    return w
