"""Starting circumstances for short physical and decision comparisons."""

from living_world.domain import accounts
from living_world.domain.state import H, World
from living_world.settings.coast import opening
from living_world.simulation import production


def district(*, depleted: bool = False) -> World:
    w = opening(42, False)
    town = w.towns[0]
    w.services[town].update(
        {"work:build": "Yard", "work:hearth": "Mill", "market": "Market", "water": "Ford"}
    )
    pools = w.economy.land[town].resources
    for raw, place in {"wild": "Wood", "wood": "Wood", "fish": "Harbor"}.items():
        pools[raw].location = place
    for f in w.economy.fields.values():
        f.site = "Fields"
    for site in ("Harbor", "Ford", "Wood", "Fields", "Yard"):
        w.ways[town][site].origins = ["Market"]
    if depleted:
        production.withdraw(pools["fish"], pools["fish"].stock)
    w.check()
    return w


def household() -> World:
    w = opening()
    for n in ("Fara", "Una"):
        w.people[n].site = "Inn"
    accounts.transfer(w, "Fara", "outside", "food", w.people["Fara"].inventory["food"])
    accounts.transfer(w, "Una", "outside", "food", w.people["Una"].inventory["food"])
    accounts.transfer(w, "Una", "outside", "coins", w.people["Una"].coins)
    w.at = 4 * H - 1
    return w
