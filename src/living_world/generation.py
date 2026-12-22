"""Compile authored and generated packs into the same validated world."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import Field

from .domain import (
    ROOT,
    Culture,
    Group,
    Invalid,
    Item,
    Mystery,
    Person,
    Place,
    Premise,
    Pursuit,
    Record,
    Report,
    Rules,
    Tie,
    World,
)
from .mechanics import draw
from .providers import Brain, Line
from .society import Traditions, initialize


class Atlas(Record):
    title: str
    premise: str
    currency: str
    craft: str
    power: str
    effect: str
    festival: str
    locations: dict[str, str] = Field(min_length=20, max_length=34)
    shores: list[str] = []
    culture: Culture = Culture()


class Resident(Record):
    role: str
    home: str
    work: str
    household: str
    voice: str
    goal: str
    greeting: str
    biography: str
    appearance: str = ""
    pursuit: Pursuit | None = None


class Cast(Record):
    people: dict[str, Resident] = Field(min_length=20, max_length=26)


class Politics(Record):
    groups: dict[str, Group] = Field(min_length=3, max_length=5)
    mystery: Mystery


class Correction(Record):
    resident: str
    field: Literal[
        "role", "home", "work", "household", "goal", "voice", "greeting", "biography", "appearance"
    ]
    replacement: str = Field(min_length=1, max_length=1000)


class HistoryReview(Record):
    corrections: list[Correction] = Field(default_factory=list, max_length=8)
    conflicts: list[
        Literal[
            "era",
            "technology",
            "culture",
            "chronology",
            "geography",
            "identity",
            "disclosure",
            "premise",
        ]
    ]


def review_history(
    p: Premise, b: Brain, atlas: Atlas, cast: Cast, politics: Politics, *, revised: bool = False
) -> None:
    # The creator checks the candidate setting before approval. The solution stays out of the review.
    packet = {
        "requested": p.premise,
        "player": {"name": p.name, "background": p.background},
        "atlas": atlas.model_dump(),
        "cast": cast.model_dump(),
        "institutions": {
            name: {
                "leader": group.leader,
                "site": group.site,
                "agenda": group.agenda,
                "project": group.project,
            }
            for name, group in politics.groups.items()
        },
        "public_claim": politics.mystery.rumour,
    }
    review = b.ask(
        "Architect",
        "Independently check the draft for definite contradictions. Compare the requested era, technology, customs, geography, personal histories, households and institutions with one another and the player's premise. Check for a private explanation exposed in introductory material. Disputed claims and intentions are not facts. Flag only concrete conflicts, not missing detail or creative choices. Return empty lists on success. For a concrete inconsistency fixable in resident fields, include a minimal correction with an exact resident name, field and replacement text. Never change names, plot, or the player.",
        json.dumps(packet),
        HistoryReview(conflicts=[]),
    )
    if review.conflicts and review.corrections and not revised:
        touched: set[tuple[str, str]] = set()
        for change in review.corrections:
            key = (change.resident, change.field)
            if key in touched or change.resident not in cast.people or not change.replacement.strip():
                raise Invalid("The proposed history correction has an ambiguous target.")
            touched.add(key)
            values = cast.people[change.resident].model_dump()
            values[change.field] = change.replacement
            cast.people[change.resident] = Resident.model_validate(values)
        validate_history(atlas, cast, politics)
        review_history(p, b, atlas, cast, politics, revised=True)
        return
    if review.conflicts:
        raise Invalid(
            "The draft conflicts with its own history or the requested setting ("
            + ", ".join(sorted(set(review.conflicts)))
            + "). Revise or regenerate before playing."
        )


def validate_history(atlas: Atlas, cast: Cast, politics: Politics) -> None:
    if atlas.culture.requires_shore and not atlas.shores:
        raise Invalid("The setting needs a shoreline for this ability.")
    households = {person.household.strip().casefold() for person in cast.people.values()}
    if "" in households or len(households) < 3:
        raise Invalid("The setting needs at least three distinct households.")
    mystery = politics.mystery
    if mystery.witness not in cast.people or mystery.site not in atlas.locations:
        raise Invalid("The evidence or its witness is missing from the setting.")
    if any(
        g.leader not in cast.people or g.site not in atlas.locations for g in politics.groups.values()
    ):
        raise Invalid("An institution has no known leader or workplace.")
    if any(
        a.home not in atlas.locations
        or a.work not in atlas.locations
        or a.pursuit
        and a.pursuit.site not in atlas.locations
        for a in cast.people.values()
    ):
        raise Invalid("A resident depends on a place outside the setting.")
    public = [
        atlas.currency,
        atlas.craft,
        atlas.power,
        atlas.festival,
        *atlas.locations,
        *cast.people,
        *politics.groups,
        atlas.premise,
        atlas.title,
        atlas.effect,
        atlas.culture.technology,
        atlas.culture.power_limits,
        *atlas.culture.customs,
        *atlas.locations.values(),
        mystery.rumour,
        *(a.greeting for a in cast.people.values()),
        *(a.appearance for a in cast.people.values()),
        *(a.role for a in cast.people.values()),
        *(a.goal for a in cast.people.values()),
        *(a.biography for a in cast.people.values()),
        *(a.voice for a in cast.people.values()),
        *(a.household for a in cast.people.values()),
        *(a.pursuit.change for a in cast.people.values() if a.pursuit),
        *(a.pursuit.activity for a in cast.people.values() if a.pursuit),
        *(a.pursuit.recollection for a in cast.people.values() if a.pursuit),
        *(g.agenda for g in politics.groups.values()),
        *(g.project for g in politics.groups.values()),
    ]
    secret = " ".join(mystery.truth.casefold().split())
    if (
        not secret
        or not mystery.clue.strip()
        or not mystery.rumour.strip()
        or any(secret in " ".join(text.casefold().split()) for text in public)
    ):
        raise Invalid("The public story must leave the hidden explanation to be discovered.")
    if any(
        g.truces or g.vacancy or g.finished or g.decision or g.progress
        for g in politics.groups.values()
    ):
        raise Invalid("New institutions must start with an open project.")
    if any(a.pursuit and a.pursuit.efforts for a in cast.people.values()):
        raise Invalid("Personal projects must start uncompleted.")


def compile_pack(p: Premise, b: Brain) -> World:
    custom = p.setting == "Custom"
    if custom and (not p.premise.strip() or b.route("Architect") == "local"):
        raise Invalid(
            "Enter a premise and choose a subscription model for the Architect or Default role."
        )
    station = p.setting == "Far Lantern"
    pack = "station" if station else "veyra"
    sections = (ROOT / "settings" / f"{pack}.txt").read_text().strip().split("\n--\n")
    header, *locations = sections[0].splitlines()
    title, premise, currency, craft, power, effect, festival = header.split("|")
    details = dict(row.split("|", 1) for row in locations)
    if custom:
        brief = json.dumps(
            {"request": p.premise, "player": {"name": p.name, "background": p.background}}
        )
        atlas = b.ask(
            "Architect",
            "Build a setting faithful to this premise. Include culture with public customs, technology and limits on powers. Provide 24 named locations with physical descriptions in connected walking order, starting at the opening. List only actual shore locations in shores. Public premise must contain no spoilers. Power may be a technical skill. Give a short craft name and one plural currency unit suitable after a numeric amount.",
            brief,
            Atlas(
                title=title,
                premise=premise,
                currency=currency,
                craft=craft,
                power=power,
                effect=effect,
                festival=festival,
                locations=details,
            ),
        )
        title, premise, currency, craft, power, effect, festival, details = (
            atlas.title,
            atlas.premise,
            atlas.currency,
            atlas.craft,
            atlas.power,
            atlas.effect,
            atlas.festival,
            atlas.locations,
        )
    sites = list(details)
    places = {
        n: Place(detail=d, district=sites[(i // 5) * 5]) for i, (n, d) in enumerate(details.items())
    }
    shores = atlas.shores if custom else ([] if station else ["Red Quay", "Outer Mole", "North Ferry"])
    for shore in shores:
        if shore not in places:
            raise Invalid("A shoreline lies outside the supplied map.")
        places[shore].shore = True
    for i, n in enumerate(sites):
        for dest, minutes in [(sites[(i + 1) % len(sites)], 10), (sites[(i + 5) % len(sites)], 25)]:
            places[n].routes[dest] = minutes
            places[dest].routes[n] = minutes
    people: dict[str, Person] = {}
    groups: dict[str, Group] = {}
    if custom:
        # Validation is performed on the actual provider result before binding.
        role = "Character Author" if b.route("Character Author") != "local" else "Architect"
        cast = b.ask(
            role,
            "Create 20 distinct residents from three or more interconnected households. Use exact location names for home, work and pursuit sites. Give each a personal ambition and the first six a pursuit with an observable activity, a lasting visible change to the site and a first-person recollection on completion. Start efforts at zero. Exclude the player.",
            brief + "\n" + atlas.model_dump_json(),
            Cast.model_construct(people={}),
        )
        politics = b.ask(
            "Architect",
            "Establish institutions and one hidden mystery. Choose leaders and a witness from the existing cast with matching occupations and histories. Use exact existing names for leader, witness and sites. A project describes a visible change when complete. Leave optional fields at defaults. Keep the truth out of public material.",
            brief + "\n" + atlas.model_dump_json() + "\n" + cast.model_dump_json(),
            Politics.model_construct(),
        )
        validate_history(atlas, cast, politics)
        review_history(p, b, atlas, cast, politics)
        for name, entry in cast.people.items():
            people[name] = Person(
                occupation=entry.role,
                place=entry.work,
                work=entry.work,
                home=entry.home,
                household=entry.household,
                goal=entry.goal,
                voice=entry.voice,
                greeting=entry.greeting,
                history=entry.biography,
                appearance=entry.appearance,
                pursuit=entry.pursuit
                or Pursuit(
                    site=entry.work,
                    activity=f"{name} works on a personal commission.",
                    change=f"A small dedication to {name} marks the finished commission.",
                    recollection=f"I finished that commission at {entry.work}.",
                ),
            )
        groups, mystery = politics.groups, politics.mystery
    else:
        for row in sections[1].splitlines():
            name, job, start, work, family, voice, goal, hello = row.split("|")
            people[name] = Person(
                occupation=job,
                place=sites[int(start)],
                home=sites[int(start)],
                work=sites[int(work)],
                household=family,
                voice=voice,
                goal=goal,
                greeting=hello,
                history=f"Of the {family} household, working at {sites[int(work)]}.",
            )
        for entry_line in (ROOT / "settings" / f"{pack}-appearances.txt").read_text().splitlines():
            resident, appearance = entry_line.split("|", 1)
            people[resident].appearance = appearance
        for row in (ROOT / "settings" / f"{pack}-pursuits.txt").read_text().splitlines():
            resident, site, activity, change, recollection = row.split("|")
            if people[resident].pursuit:
                raise Invalid("Duplicate personal project.")
            people[resident].pursuit = Pursuit(
                site=site, activity=activity, change=change, recollection=recollection
            )
        if any(not a.pursuit for a in people.values()):
            raise Invalid("Missing personal project.")
        for row in sections[2].splitlines():
            group, leader, agenda, site, project = row.split("|")
            groups[group] = Group(leader=leader, agenda=agenda, site=sites[int(site)], project=project)
        truth, clue, witness, rumour, where = sections[3].split("|")
        mystery = Mystery(
            truth=truth, clue=clue, witness=witness, rumour=rumour, site=sites[int(where)]
        )
    name = p.name.strip()
    if not name or name.casefold() in {s.casefold() for s in people}:
        raise Invalid("Choose a distinct name.")
    for i, (n, a) in enumerate(people.items()):
        a.principal = i < 6 or n in {g.leader for g in groups.values()}
        a.age = 20 + i * 7 % 43
        if i < 3:
            a.place = sites[0]
        a.skills = {a.occupation: 2}
        a.visited = list(dict.fromkeys([a.home, a.place, a.work]))
        a.known = [other for other, x in people.items() if other != n and x.household == a.household]
        a.ties = {other: Tie(feelings={"familiarity": "household"}) for other in a.known}
    if mystery.witness not in people:
        raise Invalid("Unknown witness in the generated history.")
    people[mystery.witness].beliefs.append(
        Report(claim=mystery.truth, source="personal knowledge", when=0)
    )
    people[name] = Person(
        occupation=p.background,
        place=sites[0],
        home=sites[1],
        work=sites[3],
        voice="player",
        goal="",
        greeting="",
        principal=True,
        skills={
            craft: 1,
            "Fighting": 2 if "soldier" in p.background.casefold() else 1,
            "Persuasion": 1,
        },
        visited=[sites[0]],
        known=[n for n, a in people.items() if a.place == sites[0]],
    )
    tools = "Toolkit" if station or custom else "Cedar mallet"
    vendor = list(people)[1]
    w = World(
        narration_version=4,
        title=title,
        premise=premise,
        start=sites[0],
        currency=currency,
        craft=craft,
        power=power,
        effect=effect,
        festival=festival,
        places=places,
        people=people,
        groups=groups,
        mystery=mystery,
        player=name,
        items={
            tools: Item(owner=name, holder=name, detail="An old tool, worn smooth by years of use."),
            "Keepsake": Item(
                owner=vendor, holder=vendor, price=4, detail="A small painted portrait in a worn case."
            ),
        },
        seed=p.seed,
        rules=Rules.model_validate_json((ROOT / "rules/core.json").read_text()),
        models=p.models,
        creation_brief=p.premise if custom else "",
        culture=atlas.culture if custom else Culture(),
    )
    if not custom:
        initialize(
            w, Traditions.model_validate_json((ROOT / "settings" / f"{pack}-life.json").read_text())
        )
    for a in w.people.values():
        a.coins += draw(w, "creation", 6)
        a.beliefs.append(
            Report(claim=mystery.rumour, source="public account", when=0, status="reported")
        )
    w.news.append(w.pc.beliefs[0])
    return w


def expand(w: World, b: Brain, destination: str) -> None:
    if (
        not destination
        or destination.casefold() in {s.casefold() for s in w.places}
        or len(destination) > 80
    ):
        raise Invalid("Choose a new nearby landmark.")
    origin = w.pc.place
    line = b.ask(
        "Architect",
        "Describe this new walkable site in two sentences. Respect the original setting limits. No encounters or revelations.",
        f"{w.creation_brief}\n{w.premise} Near {origin}: {destination}",
        Line(
            text=f"The path curls around the edge of {origin}. From here you can still make out the way back."
        ),
    )
    if w.mystery.truth.casefold() in line.text.casefold():
        raise Invalid("The proposed site would disclose private history.")
    w.places[destination] = Place(detail=line.text, routes={origin: 30}, district=origin)
    w.places[origin].routes[destination] = 30
