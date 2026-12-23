"""Persistent regional state. Only people have intentions."""

from pathlib import Path
from typing import Literal

from pydantic import Field

from ...domain import DAY, Invalid, Record, Rules
from ...mechanics import draw
from ..model import Memory, Mind, Proposal, Ruling, create

H = 3600
COAST = "Greyhaven"
TOWN = "Alderwick"
FARMS = {"grower", "gardener", "tenant", "herder", "farmer", "orchardist", "fisher", "skipper"}
MATERIALS = {"smith", "shipwright", "sawyer", "wheelwright", "weaver", "net maker"}


class Species(Record):
    sleep: int
    water: int
    meals: int
    fatigue: int
    adult: int
    elder: int


HUMAN = Species(sleep=8, water=10, meals=3, fatigue=18, adult=18, elder=65)
SPECIES = {"human": HUMAN}


class Choice(Proposal):
    act: Literal[
        "continue",
        "rest",
        "ask",
        "reply",
        "order",
        "delegate",
        "propose",
        "ballot",
        "offer",
        "pay",
        "travel",
        "repair",
        "physical",
        "enlist",
        "lodge",
        "return",
        "work",
        "deliver",
        "resign",
        "routine",
        "letter",
        "fulfill",
    ] = "continue"
    response: Literal["accept", "decline", "ignore", "counter"] | None = None
    office: str = ""
    hour: int = 0
    habit: str = ""
    evidence: list[int] = []
    ambition: str = ""
    concern: str | None = None
    outlook: Literal["content", "steady", "uneasy", "urgent"] | None = None


class Finding(Ruling):
    property: str = "appearance"
    reusable: bool = False


class Activity(Record):
    kind: str
    start: int
    due: int
    origin: int
    site: str
    choice: Choice
    ruling: Finding | None = None
    supplies: int = 0
    remaining: int = 0
    prior: int = 0


class Resident(Mind):
    species: str = "human"
    birthplace: str
    residence: str
    vocation: str
    shift: str
    habits: dict[int, str]
    water: int = 3
    hunger: int = 0
    thirst: int = 0
    fatigue: int = 1
    satisfaction: int = 0
    outlook: str = "steady"
    ambition: str = ""
    signal: str = ""
    signal_source: int = 0
    task: Activity | None = None
    held: Activity | None = None
    focus: str = ""
    observed: dict[str, Memory] = {}
    days_worked: int = 0
    wage_due: int = 0
    commitments: dict[str, int] = {}
    completed_work: int = 0
    decisions_today: int = 0
    terms: dict[str, str] = {}
    rent: int = 0
    shift_since: int = 0
    standing_reason: str = "Prior personal decision"
    recent_messages: dict[str, int] = {}
    shortfalls: int = 0
    current: str = ""
    last_change: int = 0
    last_meal: int = 0
    next_review: int = 0
    watch: str = ""
    standing: bool = True
    materials: int = 2
    tools: int = 30
    employment: str = ""
    bed: str = ""
    previous_home: str = ""
    due_rent: int = 0
    fulfilled: list[int] = []


class Office(Record):
    members: list[str]
    chair: str
    mandate: str
    rights: list[str] = ["order", "delegate", "spend"]
    delegates: dict[str, list[str]] = {}
    quorum: int = 1
    funds: int = 20
    policy: str = ""
    fee: int = 0
    site: str

    def permits(self, n: str, right: str) -> bool:
        return right in self.rights and (self.chair == n or right in self.delegates.get(n, []))


class Exchange(Record):
    sender: str
    recipient: str
    terms: Choice
    cause: int
    delivery: int
    expires: int
    status: str = "sent"
    answered: int = 0
    delivered: int = 0
    motion: int = 0
    channel: str = "letter"


class Fact(Record):
    subject: str
    property: str
    value: str
    since: int
    source: int
    replaces: int = 0


class Asset(Record):
    owner: str
    keeper: str
    site: str
    price: int = 0


class Region(Record):
    version: int = Field(default=2, ge=2, le=2)
    seed: int
    rules: Rules
    streams: dict[str, int] = {}
    at: int = 0
    serial: int = 0
    routes: dict[str, str] = {}
    player: str = ""
    people: dict[str, Resident]
    sites: dict[str, str]
    offices: dict[str, Office]
    stock: dict[str, int]
    weather: dict[str, str]
    goods: dict[str, Asset]
    letters: list[Exchange] = []
    facts: dict[str, Fact] = {}
    precedents: dict[str, Finding] = {}
    ballots: dict[int, dict[str, bool]] = {}
    production: int = 0
    consumption: int = 0
    lost: int = 0
    initial_food: int = 0
    initial_cash: int = 0
    next_tick: int = 0

    def cash(self) -> int:
        return sum(a.coins for a in self.people.values()) + sum(g.funds for g in self.offices.values())

    def food(self) -> int:
        return sum(
            a.food + sum(t.supplies for t in (a.task, a.held) if t and t.kind == "deliver")
            for a in self.people.values()
        ) + sum(self.stock.values())

    def check(self) -> None:
        if (
            self.cash() != self.initial_cash
            or self.food() != self.initial_food + self.production - self.consumption - self.lost
        ):
            raise Invalid("Unbalanced ledger")
        if min(self.stock.values()) < 0 or any(
            g.funds < 0
            or g.chair not in g.members
            or not set(g.members) <= self.people.keys()
            or not g.delegates.keys() <= set(g.members)
            or any(not set(rights) <= set(g.rights) for rights in g.delegates.values())
            for g in self.offices.values()
        ):
            raise Invalid("Invalid office")
        if any(
            x.keeper not in self.people or x.owner not in self.people or x.site not in self.sites
            for x in self.goods.values()
        ):
            raise Invalid("Invalid custody")
        if self.player and self.player not in self.people:
            raise Invalid("Missing player")
        for x in self.letters:
            if x.sender not in self.people or x.recipient not in self.people or x.cause > self.serial:
                raise Invalid("Broken correspondence")
        for n, p in self.people.items():
            if (
                p.home not in self.sites
                or p.place not in self.sites
                or p.species not in SPECIES
                or min(p.food, p.coins, p.materials, p.water, p.tools) < 0
                or p.task
                and (p.task.due <= self.at or p.task.start > self.at or p.task.site != p.place)
                or not p.ties.keys() <= self.people.keys()
                or any(m.at > self.at or m.event > self.serial for m in p.recent)
            ):
                raise Invalid(f"Invalid resident {n}")


def schedule(work: str, age: int) -> dict[int, str]:
    h = {
        0: "sleep",
        6: "wash",
        7: "breakfast",
        8: "work",
        12: "lunch",
        13: "work",
        17: "chores",
        18: "supper",
        19: "leisure",
        22: "sleep",
    }
    if age < 16 or work.startswith("retired"):
        h.update({8: "study" if age < 16 else "leisure", 13: "chores", 21: "sleep"})
    elif work in {"guard", "sentry"}:
        h.update(
            {
                0: "work",
                6: "breakfast",
                7: "sleep",
                8: "sleep",
                12: "sleep",
                13: "sleep",
                15: "lunch",
                22: "work",
            }
        )
    elif work in {"skipper", "fisher", "baker", "herder"}:
        h.update({5: "wash", 6: "breakfast", 7: "work", 21: "sleep"})
    return h


def build(seed: int = 42, both: bool = True) -> Region:
    v = create("village", seed)
    sites = dict.fromkeys(v.places, COAST)
    offices = {
        name: Office(
            chair=g.members[0],
            members=g.members,
            mandate=g.mandate,
            site=v.people[g.members[0]].home,
            quorum=3 if name == "Council" else 1,
        )
        for name, g in v.groups.items()
    }
    sites["Market"] = COAST
    area = [COAST]
    if both:
        area.append(TOWN)
        sites.update(
            dict.fromkeys(["Keep", "Crofts", "Arcade", "Lodge", "Forge", "Hall", "Fair"], TOWN)
        )
        for row in Path(__file__).with_name("alderwick.txt").read_text().splitlines()[1:]:
            n, age, work, home, voice, story, peer, concern = row.split("|")
            v.people[n] = Mind(
                age=int(age),
                work=work,
                home=home,
                place=home,
                voice=voice,
                history=story,
                private=concern,
                ties={peer: "trusted contact"},
                guardian={"Sil": "May", "Jo": "Elin"}.get(n, ""),
            )
        for n, newcomer in list(v.people.items())[30:]:
            v.people[next(iter(newcomer.ties))].ties.setdefault(n, "old acquaintance")
        offices.update(
            {
                "Garrison": Office(
                    chair="Maud",
                    members=[n for n, p in v.people.items() if p.home == "Keep"],
                    delegates={"Piers": ["recruit"], "Gret": ["spend"]},
                    rights=["order", "delegate", "spend", "recruit"],
                    funds=140,
                    site="Keep",
                    mandate="guard the road and recruit",
                ),
                "Guild": Office(
                    chair="Odo",
                    members="Odo Clare Tove Harri Linn Bo".split(),
                    site="Arcade",
                    mandate="weigh goods",
                    quorum=4,
                ),
                "Court": Office(
                    chair="Hugh",
                    members="Hugh Fenn Rose Olin".split(),
                    site="Hall",
                    mandate="hear petitions",
                ),
            }
        )
    people = {}
    for n, a in v.people.items():
        town = sites[a.home]
        members = [k for k, b in v.people.items() if b.home == a.home]
        offices.setdefault(
            a.home + " household",
            Office(chair=members[0], members=members, site=a.home, mandate="household stores", funds=0),
        )
        for k in members:
            if k != n:
                a.ties.setdefault(k, "household")
        p = Resident(
            **a.model_dump(),
            birthplace=town,
            residence=town,
            vocation=a.work,
            shift=a.home,
            habits=schedule(a.work, a.age),
            ambition=a.history.split("wants ")[-1],
            standing_reason=f"My usual duties as {a.work}",
            employment="Garrison" if a.home == "Keep" else "",
        )
        p.outlook = (
            "uneasy"
            if a.debts
            or a.promises
            or n in {"Ari", "Giles", "Fara", "Bess", "Maud", "Gret", "Odo", "Jon", "Orla", "Alys"}
            else "steady"
        )
        if n == "Willa":
            p.outlook = "content"
        p.satisfaction = {"uneasy": -2, "content": 4}.get(p.outlook, 0)
        p.plan = f"Keep up my {a.work} routine" if n != "Fara" else "Get the roof leak repaired"
        if n == "Fara":
            p.focus = "Inn/roof"
        people[n] = p
    w = Region(
        seed=seed,
        rules=v.rules,
        sites=sites,
        people=people,
        offices=offices,
        stock=dict.fromkeys(area, 60),
        weather=dict.fromkeys(area, "fair"),
        goods={"handcart": Asset(owner="Mira", keeper="Mira", site="Exchange", price=4)},
    )
    for n, p in people.items():
        p.next_review = (
            draw(w, "review:" + n, {"uneasy": 2, "steady": 14, "content": 28}[p.outlook]) - 1
        ) * DAY + (7 + draw(w, "hour:" + n, 10)) * H
    w.facts["Inn/roof"] = Fact(
        subject="Inn", property="roof", value="leaking over best room", since=0, source=0
    )
    for account in ("Trading house", "Guild"):
        if account in offices:
            offices[account].funds = 240
    w.initial_food = w.food()
    w.initial_cash = w.cash()
    w.check()
    return w
