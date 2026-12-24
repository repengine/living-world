"""The two founding settlements and their recorded starting circumstances."""

from pydantic import PositiveInt, TypeAdapter

from ..domain import ROOT, Record, Rules
from ..domain.development import Development
from ..domain.resources import Equipment, Implement, RoomOffer, Storage
from ..domain.state import DATA, DAY, TOWNS, Concession, Invalid, Person, Post, Survey, World
from ..domain.traits import Aptitude, Traits
from .layout import Layout, select


def founding(
    seed: int = 42, both: bool = True, *, layout: str | Layout = "compact", day: int = 0
) -> World:
    """Reuse only the audited names, profiles and household groupings of the old fixture."""
    chart = select(layout) if isinstance(layout, str) else layout
    towns = list(TOWNS) if both else [TOWNS[0]]
    if day < 0:
        raise Invalid("The opening day cannot be negative.")
    w = World(
        at=day * DAY,
        seed=seed,
        layout=chart.label,
        reach=chart.reach.model_copy(deep=True),
        towns=towns,
        rules=Rules.model_validate_json((ROOT / "rules/core.json").read_bytes()),
        treasury=dict.fromkeys(towns, 1250),
        weather=dict.fromkeys(towns, "fair"),
    )
    w.economy.familiar = TypeAdapter(list[str]).validate_json(
        (DATA / "familiar.json").read_bytes(), strict=True
    )
    w.economy.equipment = TypeAdapter(dict[str, Equipment]).validate_json(
        (DATA / "equipment.json").read_bytes(), strict=True
    )
    w.economy.implements = TypeAdapter(dict[str, Implement]).validate_json(
        (DATA / "implements.json").read_bytes(), strict=True
    )
    w.economy.storage = TypeAdapter(dict[str, Storage]).validate_json(
        (DATA / "preservation.json").read_bytes(), strict=True
    )
    for town in towns:
        w.services[town] = chart.towns[town].services.copy()
        w.ways[town] = {name: way.model_copy(deep=True) for name, way in chart.ways.items()}
    homes = {
        n: line.split("|")[0]
        for line in (DATA / "homes.txt").read_text().splitlines()[1:]
        for n in line.split("|")[1].split()
    }
    rows = {
        r.split("|")[0]: r.split("|")[1:] for r in (DATA / "traits.txt").read_text().splitlines()[1:]
    }
    for town, path in zip(towns, ["greyhaven.txt", "alderwick.txt"], strict=False):
        for row in (DATA / path).read_text().splitlines()[1:]:
            n, years, job, *_, voice, background, friend, concern = row.split("|")
            traits, aptitude, pastime, value = rows[n]
            # Old secrets are reported concerns. No deed or debt exists by virtue of text.
            w.admit(
                Person(
                    name=n,
                    age=int(years),
                    home=homes[n],
                    site=chart.towns[town].start(homes[n]),
                    work=job,
                    town=town,
                    voice=voice,
                    goal=background.split("wants ")[-1] if "wants " in background else value,
                    traits=dict(zip(Traits.model_fields, map(int, traits.split()), strict=True)),
                    pastime=pastime,
                    development=Development(
                        values=value,
                        faculties=Aptitude.model_validate(
                            dict(zip(Aptitude.model_fields, map(int, aptitude.split()), strict=True))
                        ),
                    ),
                    protected=[concern],
                    background=background,
                )
            )
    for town, capacity in zip(towns, (1, 8), strict=False):
        w.civic.posts.append(
            Post(
                town=town,
                name="watch",
                scope="office",
                skill="guard",
                public=True,
                wage=4,
                capacity=capacity,
                members={
                    n: 0
                    for n, p in w.people.items()
                    if p.town == town
                    and n in {"Maud", "Piers", "Levin", "Wren", "Gret", "Nico", "Jori"}
                },
            )
        )
    return w


class Premises(Record):
    beds: PositiveInt
    sign: str = ""
    nightly: PositiveInt | None = None


def authorities(w: World) -> None:
    """The founding offices, rights, records and old debts belong to this setting."""
    from ..simulation.mandates import founding_terms

    rooms = TypeAdapter(dict[str, Premises]).validate_json(
        (DATA / "rooms.json").read_bytes(), strict=True
    )
    for label, home in w.economy.homes.items():
        spec = rooms[label]
        home.beds = spec.beds
        home.sign = spec.sign
        if spec.nightly:
            home.offer = RoomOffer(host=home.delegate, fee=spec.nightly, source=0)
            for person in w.people.values():
                person.host_directory[home.delegate] = home.town
    c = w.civic
    for town, chair in zip(w.towns, ["Ada", "Hugh"], strict=False):
        c.leaders[town] = chair
        for post in ("chair", "delegate"):
            c.archives[post + " " + town] = town
        # A pair of handcarts and a harvest wagon can be lent at the stalls.
        w.economy.markets[town].carts = {
            town + " barrow": 24,
            town + " handcart": 48,
            town + " wagon": 3600,
        }

        founding_terms(w, town, chair, public=True)
        c.mandate[town] = 65
        c.rate[town] = 6
        c.construction[town] = 0
        c.toll[town] = 0
    if "Giles" in w.people:
        plot = w.economy.fields["Giles plot"]
        if plot.strips >= 3:
            plot.strips -= 2
            w.economy.fields["old pasture"] = plot.model_copy(update={"strips": 2, "owner": "Hugh"})
            c.records["pasture"] = (
                "The survey took two strips of Giles's tenancy into the reeve's holding."
            )
            c.custody["pasture"] = "Hugh"
            c.surveys["pasture"] = Survey(parcel="old pasture", prior="Giles", recorded="Hugh")
    c.records["lease"] = "The Sea Lark is under Ewan's command. Its crew may nominate a successor."
    c.custody["lease"] = "Ewan"
    c.concessions["lease"] = Concession(town=w.towns[0], name="Sea Lark", skill="fish", share=2)
    for debtor, lender in [("Ewan", "Mira"), ("Harri", "Odo")]:
        if debtor in w.people:
            w.people[debtor].debts[lender] = 15


def opening(
    seed: int = 42, both: bool = True, *, layout: str | Layout = "compact", day: int = 0
) -> World:
    """Start on a calendar day before dating lives, contracts and perishable stock."""
    from ..simulation import economy, kin, production

    chart = select(layout) if isinstance(layout, str) else layout
    w = founding(seed, both, layout=chart, day=day)
    kin.initialize(w)
    economy.initialize(w)
    for p in w.people.values():
        p.household_trades = {
            k: trade
            for k, other in w.people.items()
            if other.home == p.home
            and other.town == p.town
            and k != p.name
            and other.age >= 18
            and (trade := production.trade(other.work)) != "home"
        }
    authorities(w)
    for town in w.towns:
        chart.towns[town].place(w, town)
    w.check()
    return w
