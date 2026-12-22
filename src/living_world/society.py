"""Kinship and life events. Keep the actor's experience separate from public history."""

from pydantic import Field

from .domain import DAY, Culture, Dispute, Invalid, Person, Record, Report, Turn, World
from .mechanics import draw
from .providers import Brain, Decision


class Traditions(Record):
    dispute: Dispute | None = None
    culture: Culture
    seasons: list[str] = Field(min_length=1)
    year: int
    marriages: list[tuple[str, str]]
    births: dict[str, int]
    siblings: list[tuple[str, str]]


def connect(w: World, x: str, y: str) -> None:
    for n, other in ((x, y), (y, x)):
        if other not in w.people[n].known:
            w.people[n].known.append(other)


def marry(w: World, x: str, y: str) -> None:
    connect(w, x, y)
    for n, other in ((x, y), (y, x)):
        a = w.people[n]
        a.partner = other
        a.tie(other).feelings.update(affection="married", loyalty="family")


def initialize(w: World, data: Traditions) -> None:
    w.dispute = data.dispute
    w.culture = data.culture
    w.year_days = data.year
    w.season_names = data.seasons
    for x, y in data.marriages:
        marry(w, x, y)
    for x, y in data.siblings:
        connect(w, x, y)
        w.people[x].kin[y] = "sibling"
        w.people[y].kin[x] = "sibling"
    w.births = {k: w.at + d * DAY for k, d in data.births.items()}


def family_event(w: World, t: Turn, parent: str) -> None:
    del w.births[parent]
    a = w.people[parent]
    if not a.alive:
        return
    base = ("Ari", "Val", "Emri", "Sol", "Dani", "Lo")[draw(w, "background", 6) - 1]
    name = base
    index = 1
    while name in w.people:
        index += 1
        name = f"{base} {index}"
    child = Person(
        age=0,
        occupation="child",
        place=a.home,
        home=a.home,
        work=a.home,
        household=a.household,
        voice="young",
        goal="Learn about home",
        greeting="Hello.",
        coins=0,
    )
    w.people[name] = child
    for k in [parent, a.partner]:
        if not k:
            continue
        child.kin[k] = "parent"
        w.people[k].kin[name] = "child"
        connect(w, k, name)
    audience = [n for n, p in w.people.items() if p.place == a.home or n in child.kin]
    t.emit(w, "Birth", f"{parent} welcomes a child named {name}.", parent, audience)
    w.news.append(
        Report(
            when=w.at,
            source=parent,
            claim=f"The {a.household} household welcomes {name}.",
            status="reported",
        )
    )


def time_label(w: World) -> str:
    day = w.at // DAY
    season = w.season_names[(day % w.year_days) * len(w.season_names) // w.year_days]
    return f"{season} · Year {day // w.year_days + 1}"


def bond(w: World, t: Turn, b: Brain, name: str, verb: str) -> None:
    a = w.people[name]
    theirs = a.tie(w.player)
    mine = w.pc.tie(name)
    if verb == "visit":
        if w.pc.coins < 1:
            raise Invalid("A shared meal costs one currency unit.")
        w.pc.coins -= 1
        day = f"A meal at {w.pc.place} on day {w.day}"
        for tie in (theirs, mine):
            tie.memories.append(day)
            tie.feelings["familiarity"] = "shared a meal"
        answer = a.milestones[-1] if a.milestones else a.goal
        t.emit(
            w,
            "SharedMeal",
            f"You share a meal with {name}. The conversation turns to a personal concern. “{answer}”",
        )
        return
    if verb == "separate":
        if w.pc.partner != name:
            raise Invalid("You have no such partnership.")
        w.pc.partner = a.partner = ""
        for tie in (theirs, mine):
            tie.feelings.update(affection="separated", loyalty="estranged")
        t.emit(w, "Separation", f"You and {name} separate.")
        return
    if w.pc.age < 18 or a.age < 18 or name in w.pc.kin or a.partner or w.pc.partner:
        raise Invalid("A marriage proposal isn't available here.")
    shared = {s for s in theirs.memories if s.startswith("A meal at ")}
    if len(shared) < 3 or "trust" not in theirs.feelings or theirs.feelings["trust"] == "wary":
        t.emit(w, "Proposal", f"“We hardly know one another,” {name} says.")
        return
    default = 1 if theirs.feelings.get("affection") and not theirs.promises else 0
    choice = b.ask(
        "Character",
        "Respond freely to a marriage proposal. 1 accepts, any other choice declines.",
        str([a.goal, theirs.model_dump()]),
        Decision(choice=default),
    )
    if choice.choice == 1:
        marry(w, w.player, name)
        t.emit(w, "Marriage", f"{name} accepts. You join your households.")
    else:
        t.emit(w, "Proposal", f"{name} declines.")


def remembrance(w: World, t: Turn, name: str) -> None:
    a = w.people[name]
    a.personal_progress += 1
    if a.personal_progress == 6:
        detail = f"I finally found someone willing to help with my plans. We met at {a.work}."
        a.milestones.append(detail)
        a.skills[a.occupation] = min(4, a.skills.get(a.occupation, 0) + 1)
        t.emit(w, "PersonalMilestone", detail, name, [name])
    elif a.personal_progress == 15:
        a.milestones.append(f"I have been working toward this for weeks. {a.goal}.")
        if w.player in a.known:
            a.tie(w.player).feelings.setdefault("respect", "recognizes shared experience")
        t.emit(w, "AmbitionAdvanced", a.goal, name, [name])


def personal_project(w: World, t: Turn, title: str) -> None:
    if not title or len(title) > 100:
        raise Invalid("Give the project a short name.")
    p = w.pc
    if p.projects.get(title) == 3:
        raise Invalid("That project is already complete.")
    p.projects[title] = p.projects.get(title, 0) + 1
    if p.projects[title] == 3:
        p.milestones.append("Completed " + title)
        t.emit(w, "ProjectCompleted", f"You finish your project, {title}.")
    else:
        t.emit(w, "ProjectWork", f"You devote the afternoon to {title}.")
