"""E2. Occupied houses weather, residents notice, then rain can reach the stores."""

from ..domain.accounts import consume, increase
from ..domain.resources import Asset
from ..domain.state import DAY, Invalid, World
from .exchange import spot
from .production import can_work, learn


def build(w: World, label: str, n: str) -> None:
    if w.edition != "E2":
        return
    e = w.economy
    home = e.homes[label]
    rank = w.people[n].skills.get("build", 0)
    life = 30 + rank * 5
    e.assets[label + " roof"] = Asset(
        town=home.town,
        owner=home.owner,
        tool="roof",
        maker=n,
        quality=rank,
        original=life,
        condition=12 + sum(map(ord, label)) % (life - 11),
    )


def mend(w: World, n: str, *, members: list[str] | None = None) -> bool:
    p = w.people[n]
    e = w.economy
    roof = e.assets.get(p.home + " roof")
    if (
        w.edition != "E2"
        or roof is None
        or roof.town != p.town
        or roof.condition >= roof.original
        or not can_work(w, n)
        or p.labor < 2
    ):
        raise Invalid("Choose a damaged roof where you live and leave two hours free")
    if p.inventory.get("boards", 0):
        item, qty = "boards", 1
    else:
        item, qty = "wood", 2
        short = max(0, qty - p.inventory.get(item, 0))
        if short and members is not None:
            price = e.markets[p.town].prices[item]
            if p.coins - short * price < 6 or e.stock[p.town + " market"][item] < short:
                return False
            spot(w, n, item, short, True, routine=True)
    consume(w, n, item, qty)
    p.labor -= 2
    skill = max(p.skills.get("build", 0), p.skills.get("repair", 0))
    previous = roof.condition
    roof.quality = skill + (2 if item == "boards" else 0)
    roof.maker = n
    roof.condition = roof.original = max(previous + 1, 20 + 5 * roof.quality)
    increase(e.work, "roof", 2)
    if members is None:
        members = [
            k
            for k in w.living()
            if w.people[k].home == p.home and w.people[k].town == p.town and k not in w.travel
        ]
    roof.source = w.emit(
        n,
        "roof repair",
        f"{n} patched the roof at {p.home} with {qty} {item}.",
        audience=members,
        causes=[roof.source],
        changes={item: -qty, "hours": -2, "condition": roof.condition - previous},
    )
    learn(w, n, "repair", "roof with " + item, 2, cause=roof.source)
    return True


def weather(w: World, groups: dict[str, list[str]]) -> None:
    if w.edition != "E2":
        return
    e = w.economy
    for label, members in groups.items():
        home = e.homes[label]
        sky = w.weather[home.town]
        roof = e.assets[label + " roof"]
        roof.owner = home.owner
        if sky not in {"rain", "storm"} and roof.condition > 4:
            continue
        present = [k for k in members if w.people[k].town == home.town]
        if not present:
            continue
        witness = present[0]
        if roof.condition <= 4:
            for k in present:
                p = w.people[k]
                if (
                    k != w.player
                    and k not in w.tasks
                    and p.age >= 18
                    and can_work(w, k)
                    and p.labor >= 2
                    and (k == home.delegate or e.extra_shift.get(k, False))
                    and p.traits.get("diligence", 50) >= 10 * roof.condition
                    and mend(w, k, members=present)
                ):
                    break
        if sky == "storm" and roof.condition:
            roof.condition -= 1
            if roof.condition in {4, 0}:
                urgent = roof.condition == 0
                message = (
                    "Rain can reach stored meals and disturb rest."
                    if urgent
                    else "Loose shingles could let the rain in."
                )
                roof.source = w.emit(
                    witness,
                    "roof leak" if urgent else "roof warning",
                    f"{label}. {message} Repair the roof with one board or two wood.",
                    audience=present,
                    causes=[roof.source],
                    until=w.at + DAY,
                    urgent=urgent,
                    changes={"condition": roof.condition},
                )
        elif sky in {"storm", "rain"} and not roof.condition:
            pantry = e.stock[label + " pantry"]
            waste = min(pantry.get("food", 0), 2 if sky == "storm" else 1)
            if waste:
                pantry["food"] -= waste
                increase(e.spoiled, "food", waste)
            storage = min(e.cisterns.get(label, 0), 1)
            if storage:
                e.cisterns[label] -= storage
                e.spilled += storage
            hours = 0
            for k in present:
                if w.people[k].labor:
                    w.people[k].labor -= 1
                    hours += 1
            roof.source = w.emit(
                witness,
                "rain damage",
                f"Rain came through at {label}. The household lost rest and {waste} portions.",
                audience=present,
                causes=[roof.source],
                changes={"food": -waste, "water": -storage, "hours": -hours},
            )
