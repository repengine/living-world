"""Version three. Authored circumstances are data, never resident-specific behavior."""

from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import Field

from ...domain import DAY, ROOT, Invalid, Record
from ...mechanics import draw
from ..model import Memory
from ..region.life import market
from ..region.state import COAST, Asset, H, Office, Region, build


class Contract(Record):
    site: str
    pay: int
    craft: str
    product: str
    equipment: str


class Title(Record):
    condition: int = 100
    capacity: int = 1
    users: list[str] = []
    quality: str = "serviceable"
    kind: str


class Tie(Record):
    relation: str
    impressions: list[Memory] = []
    contact: int = 0
    last: int = 0
    shared: int = 0
    preference: str = ""
    prior: str = ""


class Project(Record):
    aim: str
    reason: str
    since: int
    due: int
    origin: int
    peer: str = ""
    obstacle: str = ""
    stage: str = "open"


class ShiftMemory(Record):
    at: int
    event: int
    trade: str
    outcome: str


class Person(Record):
    values: str
    wish: str
    self_image: str
    mood: str = "settled"
    plans: list[Project] = []
    ties: dict[str, Tie] = {}
    lessons: dict[str, int] = {}
    important: list[Memory] = []
    patterns: dict[str, int] = {}
    beliefs: dict[str, Memory] = {}
    household: str
    budget: int = 2
    reserve: int = 1
    support: str = ""
    anchor: str = ""
    commute: str = ""
    review_contact: int = 0
    last_choice: int = -1
    last_provision: int = -1
    pension: int = 0
    supply: str = ""
    willingness: str = ""
    next_topic: str = ""
    difficulties: list[str] = []
    earnings: int = 0
    spending: int = 0
    contributions: int = 0
    outcome_at: int = 0
    last_result: int = 0
    shifts: list[ShiftMemory] = []
    last_outcome: str = ""
    missed: int = 0
    interpretation: str = ""


class Household(Record):
    members: list[str]
    style: str
    lease: int
    gathering: str
    landlord: str


class Opportunity(Record):
    owner: str
    detail: str
    expires: int
    known: list[str]
    price: int
    available: bool = True
    item: str = ""
    units: int = 1
    site: str = ""
    informed: list[str] = []


class Freight(Record):
    sender: str
    receiver: str
    goods: str
    units: int
    due: int
    price: int
    reason: int
    carrier: str


class Tender(Record):
    seller: str
    buyer: str
    item: str
    units: int = Field(gt=0)
    price: int = Field(ge=0)
    kind: Literal["sale", "exchange", "loan", "hire", "lend", "commission", "help", "lesson"]
    want: str = ""
    return_units: int = 0
    due: int = 0
    status: str = "offered"
    cause: int = 0


class World(Region):
    version: int = Field(default=3, ge=3, le=3)
    policy: Literal["routines", "contact", "full"] = "full"
    lives: dict[str, Person] = {}
    homes: dict[str, Household] = {}
    jobs: dict[str, Contract] = {}
    titles: dict[str, Title] = {}
    inventories: dict[str, dict[str, int]] = {}
    balance: dict[str, int] = {}
    freight: list[Freight] = []
    outside: int = 400000
    hours_delayed: int = 0
    next_ship: int = 7 * DAY
    opportunities: list[Opportunity] = []
    tenders: list[Tender] = []
    progress: dict[str, int] = {}
    harvest: dict[str, int] = {}
    intent_queue: dict[str, int] = {}
    quotes: dict[str, int] = {}
    partners: dict[str, str] = {}

    def cash(self) -> int:
        return super().cash() + self.outside

    def meal_price(self, town: str) -> int:
        return self.quotes[town] + self.offices["Council" if town == COAST else "Guild"].fee

    def quantities(self) -> dict[str, int]:
        totals: Counter[str] = Counter()
        for stock in self.inventories.values():
            totals.update(stock)
        for x in self.freight:
            totals[x.goods] += x.units
        return dict(totals)

    def check(self) -> None:
        super().check()
        if (
            self.lives.keys() != self.people.keys()
            or self.outside < 0
            or self.goods.keys() != self.titles.keys()
        ):
            raise Invalid("Missing economic identity")
        if (
            any(v < 0 for b in self.inventories.values() for v in b.values())
            or self.quantities() != self.balance
        ):
            raise Invalid("Unbalanced stock")
        if any(
            b not in self.people or a == b or self.partners.get(b) != a
            for a, b in self.partners.items()
        ):
            raise Invalid("Broken partnership")
        if any(x.units <= 0 or x.price < 0 for x in self.freight):
            raise Invalid("Invalid shipment")
        for n, life in self.lives.items():
            if (
                self.people[n].work not in self.jobs
                or not life.ties.keys() <= self.people.keys()
                or any(x.origin > self.serial for x in life.plans)
            ):
                raise Invalid("Broken private record")


def rows(file: str) -> list[list[str]]:
    return [
        line.split("|")
        for line in (
            (ROOT / "settings/greyhaven/homes.txt")
            if file == "homes"
            else Path(__file__).with_name(file + ".txt")
        )
        .read_text()
        .splitlines()[1:]
    ]


def title(
    w: World,
    name: str,
    owner: str,
    site: str,
    kind: str,
    users: list[str],
    capacity: int = 1,
    quality: str = "serviceable",
) -> None:
    w.goods[name] = Asset(owner=owner, keeper=owner, site=site)
    w.titles[name] = Title(kind=kind, users=users, capacity=capacity, quality=quality)


def opening(seed: int = 42, both: bool = True, policy: str = "full") -> World:
    base = build(seed, both)
    w = World.model_validate(base.model_dump() | dict(version=3, policy=policy))
    w.sites["Mill"] = COAST
    w.titles["handcart"] = Title(kind="transport", users=["Mira"])
    for names, site, pay, craft, product, equipment in rows("occupations"):
        for work in names.split(","):
            w.jobs[work] = Contract(
                site=site, pay=int(pay), craft=craft, product=product, equipment=equipment
            )
    w.offices = {k: g for k, g in w.offices.items() if not k.endswith(" household")}
    for k in w.offices:
        w.inventories[k] = {}
    for home, names, style, rent, gathering in rows("homes"):
        members = names.split()
        if members[0] not in w.people:
            continue
        town = w.people[members[0]].birthplace
        w.sites[home] = town
        landlord = "Ada" if town == COAST else "Hugh"
        group = Household(
            members=members, style=style, lease=int(rent), gathering=gathering, landlord=landlord
        )
        w.homes[home] = group
        w.offices[home] = Office(
            chair=members[0], members=members, site=home, mandate="shared board and lease", funds=0
        )
        w.inventories[home] = {}
        title(w, home, landlord if group.lease else members[0], home, "dwelling", members, len(members))
        for n in members:
            p = w.people[n]
            job = w.jobs[p.work]
            p.ties = {k: ("colleague" if v == "household" else v) for k, v in p.ties.items()}
            for other in members:
                if n != other:
                    p.ties[other] = "partner" if p.partner == other else "housemate"
            p.home = p.place = home
            p.shift = (
                job.site
                if town == COAST
                else {"Fields": "Crofts", "Inn": "Lodge"}.get(job.site, job.site)
            ) or home
            if p.work in {"guard", "sentry"}:
                p.place = p.shift
            p.coins = (
                (draw(w, "savings:" + n, 20) + job.pay * 2) if job.pay else draw(w, "allowance:" + n, 7)
            )
            p.food = 4 + draw(w, "pantry:" + n, 6)
            p.tools = 12 + draw(w, "wear:" + n, 18)
            p.materials = int(
                p.work in {"innkeeper", "shipwright", "carter", "wheelwright", "musician"}
            )
            p.plan = ""
            p.next_at = 0
            life = Person(
                household=home,
                values=p.voice,
                wish=p.ambition,
                self_image=p.history,
                anchor=p.shift,
                support=(p.guardian or members[0]) if not job.pay else "",
                reserve=draw(w, "reserve:" + n, 4),
                willingness="Visit " + gathering + " after chores when free",
                review_contact=draw(w, "contact:" + n, 3) - 1,
            )
            life.ties = {
                k: Tie(relation=v, prior="Known before the opening") for k, v in p.ties.items()
            }
            if not job.pay:
                life.pension = 2 if p.age < 16 else 3
            if job.craft == "build":
                life.supply = "oak"
            w.lives[n] = life
            w.inventories[n] = (
                {"boards": 2}
                if job.craft == "saw"
                else {"parts": 3}
                if job.craft == "smith"
                else {"wool": 2}
                if job.craft == "milk"
                else {}
            )
            if job.craft == "crop":
                title(w, n + " plot", landlord if p.work == "tenant" else n, p.shift, "land", [n], 3)
                w.harvest[n] = 0
                w.inventories[n]["seed"] = 8
    for town in w.stock:
        account = market(w, town)
        w.offices[account].funds = 850
        w.inventories[account] = dict(
            grain=4000,
            flour=700,
            logs=50,
            oak=0,
            boards=6,
            fuel=160,
            iron=70,
            wool=75,
            cloth=6,
            parts=12,
            fish=0,
            loaves=0,
        )
        w.stock[town] = 180
        w.quotes[town] = 1
    w.inventories["Mainland"] = dict(
        logs=3000,
        fuel=30000,
        iron=5000,
        wool=5000,
        oak=400,
        flour=160000,
        parts=5000,
        fish=0,
        cloth=0,
        boards=0,
    )
    for name, owner, site, kind, names, size in [
        ("Sea Lark", "Ewan", "Boats", "vessel", "Ewan Ruan Kit Iona", 3),
        ("slip", "Bess", "Yard", "workshop", "Bess Corin Bran Sela", 1),
        ("millstone", "Luz", "Mill", "mill", "Luz", 1),
        ("coast oven", "Dain", "Inn", "oven", "Dain", 1),
        ("town oven", "Nara", "Lodge", "oven", "Nara", 1),
        ("flock", "Sol", "Fields", "livestock", "Sol", 12),
        ("hill flock", "Ned", "Crofts", "livestock", "Ned", 6),
        ("guest rooms", "Fara", "Inn", "rooms", "Fara Dain", 3),
        ("road rooms", "Bo", "Lodge", "rooms", "Bo", 4),
        ("anvil", "Hal", "Forge", "forge", "Hal Ivo", 1),
        ("wagon", "Rosa", "Fair", "transport", "Rosa", 150),
    ]:
        if owner in w.people:
            title(w, name, owner, site, kind, names.split(), size)
    w.lives["Ewan"].difficulties = ["Tremor while hauling heavy rope"]
    w.lives["Fara"].plans = [
        Project(
            aim="Fix the leak",
            obstacle="Inn/roof",
            reason="Lost room capacity",
            since=0,
            due=8 * H,
            origin=0,
        )
    ]
    w.lives["Kit"].plans = [
        Project(
            aim="Ask about a trial shift",
            reason="Promise to Bess",
            since=0,
            due=17 * H,
            origin=0,
            peer="Bess",
        )
    ]
    w.opportunities = [
        Opportunity(
            owner="Ewan",
            detail="Commission for one hull, two shifts of seasoned oak required",
            site="Yard",
            item="hull",
            expires=21 * DAY,
            known=["Ewan", "Bess"],
            price=14,
        )
    ]
    if both:
        w.inventories["Rosa"]["oak"] = 4
        w.inventories["Alys"]["salted fish"] = 3
        for a, b in [("Harri", "Alys"), ("Alys", "Harri")]:
            w.people[a].ties[b] = "trading contact"
            w.lives[a].ties[b] = Tie(relation="trading contact", prior="Inland fish offer")
        w.titles["Giles plot"].capacity = 1
        w.titles["Giles plot"].quality = "survey removed two of three strips"
        w.lives["Giles"].difficulties = ["Lost pasture under the last survey"]
        w.people["Harri"].debts["Odo"] = 15
        w.lives["Levin"].difficulties = ["An old ankle injury makes long watches painful"]
        w.lives["Levin"].plans = [
            Project(
                aim="Look into better boots",
                reason="Ankle pain after a long watch",
                since=0,
                due=5 * DAY,
                origin=0,
            )
        ]
        w.offices["Garrison"].funds = 70
        w.opportunities.extend(
            [
                Opportunity(
                    owner="Harri",
                    detail="Sell three lots of salted fish inland at the Arcade",
                    site="Arcade",
                    item="salted fish",
                    units=3,
                    price=5,
                    known=["Alys", "Harri"],
                    expires=5 * DAY,
                ),
                Opportunity(
                    owner="Piers",
                    detail="Enlist at the Keep subject to interview",
                    price=4,
                    known=["Piers", "Ari", "Maud"],
                    expires=30 * DAY,
                ),
            ]
        )
    w.initial_food = w.food()
    w.initial_cash = w.cash()
    w.balance = w.quantities()
    w.check()
    return w
