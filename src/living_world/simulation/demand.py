"""Public calls for labor, including work already in progress."""

from dataclasses import dataclass

from ..domain import DAY
from ..domain.accounts import free_water, spring_water
from ..domain.employment import ShiftProposal
from ..domain.resources import Batch
from ..domain.state import World
from . import freight, sources


@dataclass(frozen=True)
class Opening:
    """Information on a posted shift. It never grants access to a worker's private state."""

    skill: str
    reason: str
    urgency: int


@dataclass
class Outlook:
    """Public kitchen commitments. Tentative outputs are never available to spend."""

    stock: dict[str, int]
    water: int
    spring: int

    def accept(self, b: Batch) -> None:
        if b.account == b.town + " market":
            for item, qty in b.outputs.items():
                self.stock[item] = self.stock.get(item, 0) + qty
            for item, qty in b.supplies().get(b.account, {}).items():
                self.stock[item] = self.stock.get(item, 0) - qty
        self.water -= b.raw.get("water", 0)
        if b.skill not in {"hearth", "bake"}:
            self.spring -= b.raw.get("water", 0)

    def sufficient(self, b: Batch) -> bool:
        needed = b.raw.get("water", 0)
        return not needed or (
            needed <= self.water and (b.skill in {"bake", "hearth"} or needed <= self.spring)
        )


def forecast(w: World, town: str) -> Outlook:
    need = sources.claims(w, town) if sources.priority(w, town) else 0
    view = Outlook(
        w.economy.stock[town + " market"].copy(),
        free_water(w, town) - need,
        spring_water(w, town),
    )
    for t in w.tasks.values():
        if t.town == town and t.batch and not t.batch.container and t.batch.account == town + " market":
            # Reserved inputs have already left the trading floor.
            for k, v in t.batch.outputs.items():
                view.stock[k] = view.stock.get(k, 0) + v
    return view


def notice(w: World, town: str, count: int, view: Outlook) -> list[Opening]:
    """A public shortage creates a bid for work. No resident has yet seen or accepted it."""
    e = w.economy
    stock = view.stock
    board: list[Opening] = []

    def post(skill: str, reason: str, urgency: int) -> None:
        board.append(Opening(skill, reason, urgency))

    food = stock["food"]
    demand = e.markets[town].needs["food"]
    pressure = 35 if food < 3 * count else 16 if food < demand else 0
    if stock["wood"] < 6 or stock["fuel"] < 12:
        post("chop", "wood or fuel is running short", 28)
    if view.water > 0 and (stock["flour"] < 28 or (pressure and stock["flour"] + stock["fish"] < 22)):
        post("grind", "the kitchen needs flour", pressure or 12)
    if pressure:
        if view.water < max(1, count // 4):
            if stock["fish"]:
                post("roast", "the spring is low and fish can be roasted", pressure + 8)
            else:
                post("fish", "the kitchen can roast fresh fish without water", pressure + 4)
        if view.water > 0 and stock["flour"] + stock["fish"]:
            post("bake", "there are fewer prepared meals than usual", pressure)
        if view.water > 0:
            post("hearth", "the public kitchen needs meals", pressure - 4)
        post("gather", "gather food for the market", pressure - 8)
    if stock["parts"] < e.markets[town].needs["parts"] // 2:
        if stock["ore"] < 2 and stock["scrap"] < 2:
            post("mine", "the forge needs ore", 19)
        post("forge", "spare parts are scarce", 21)
        post("repair", "recover parts from scrap", 22 if stock["parts"] < 3 else 17)
    if stock["fish"] < 5 and stock["flour"] < 40:
        post("fish", "few fresh provisions", 17)
    if stock["wool"] >= 4 and stock["cloth"] < 8:
        post("weave", "cloth is in demand", 13)
    if any(f.town == town and f.tended_day != w.day for f in e.fields.values()):
        post("till", "help is wanted on the land", 14)
    return board


def regular(w: World, town: str, role: str, view: Outlook) -> bool:
    e = w.economy
    stock = view.stock
    return not (
        role == "home"
        or role == "fish"
        and stock["fish"] > 36
        or role == "grind"
        and stock["flour"] > 115
        or role == "bake"
        and stock["food"] > e.markets[town].needs["food"]
        or role == "graze"
        and stock["food"] > 2 * e.markets[town].needs["food"]
        or role in {"forge", "repair"}
        and stock["parts"] + freight.assess(w, town + " market", "parts").due_by(w.at, w.at + 3 * DAY)
        >= e.markets[town].needs["parts"]
        or role == "chop"
        and stock["wood"] > 80
        and stock["fuel"] > 30
        or role == "weave"
        and stock["cloth"] >= 24
        or role == "build"
        and (stock["boards"] >= 48 or stock["wood"] < 12)
    )


def requested(w: World, town: str, skill: str, view: Outlook | None = None) -> bool:
    supply = view or forecast(w, town)
    if regular(w, town, skill, supply):
        return True
    count = sum(w.people[n].town == town and n not in w.travel for n in w.living())
    return any(post.skill == skill for post in notice(w, town, count, supply))


def agreed(w: World, n: str, skill: str) -> ShiftProposal | None:
    a = w.civic.shifts.get(n)
    if not a or not a.approved or a.expiry <= w.at or a.role != skill or a.town != w.people[n].town:
        return None
    return a
