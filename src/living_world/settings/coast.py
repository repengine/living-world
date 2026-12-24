"""The two founding settlements and their recorded starting circumstances."""

from ..domain import ROOT, Rules
from ..domain.development import Development
from ..domain.state import DATA, TOWNS, Concession, Person, Post, Survey, World
from ..domain.traits import Aptitude, Traits
from ..domain.ways import Way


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
    for town in towns:
        w.services[town] = {
            "water": "Square",
            "landing": "Square",
            "crossing": "Square",
            "market": "Square",
            "post": "Square",
            "council": "Square",
        }
        w.ways[town] = {
            name: Way()
            for name in (
                "Square",
                "Harbor",
                "Mill",
                "Yard",
                "Inn",
                "Market",
                "Ford",
                "Fields",
                "Forge",
                "Hall",
                "Wood",
            )
        }
        w.ways[town]["Square"].directory = True
        w.ways[town]["Keep"] = Way(
            minutes=30,
            protected=True,
            approach="bridge",
            risk=1,
            description="A watchman checks passes at the narrow bridge. Several planks have split.",
        )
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
                    record=[f"My recollection · {background}"],
                )
            )
    for town, capacity in zip(towns, (1, 8), strict=False):
        w.civic.posts.append(
            Post(
                town=town,
                name="watch",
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


def authorities(w: World) -> None:
    """The founding offices, rights, records and old debts belong to this setting."""
    from ..simulation.livelihoods import founding_terms

    c = w.civic
    for town, chair in zip(w.towns, ["Ada", "Hugh"], strict=False):
        c.leaders[town] = chair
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


def opening(seed: int = 42, both: bool = True) -> World:
    from ..simulation import economy, kin

    w = founding(seed, both)
    kin.initialize(w)
    economy.initialize(w)
    authorities(w)
    w.check()
    return w
