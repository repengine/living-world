"""Fitted tools are property. Changing jobs neither refits a tool nor erases a skill."""

from ..domain.resources import Asset, Batch, Equipment
from ..domain.state import World

type Selection = tuple[str, dict[str, int], Asset | None]


def endow(w: World, n: str, skill: str) -> None:
    """Founders start with partly worn tools of their initial trade."""
    p = w.people[n]
    spec = w.economy.equipment.get(skill)
    if not spec or n in w.economy.tools:
        return
    name = n + " " + (spec.label or spec.tool)
    grade = 2 + p.skills.get(skill, 0)
    life = 14 + grade * 4
    w.economy.assets[name] = Asset(
        town=p.town,
        owner=n,
        tool=spec.tool,
        maker=n,
        quality=grade,
        condition=6 + sum(map(ord, n)) % (life - 6),
        original=life,
    )
    w.economy.tools[n] = name


def fits(tool: Asset | None, spec: Equipment, town: str, owner: str) -> bool:
    return bool(
        tool and not tool.depot and tool.town == town and tool.owner == owner and tool.tool == spec.tool
    )


def personal(w: World, n: str, skill: str) -> str:
    """An inheritance can leave the holder with more than one kind of tool."""
    e = w.economy
    spec = e.equipment.get(skill)
    if not spec:
        return ""
    town = w.people[n].town
    primary = e.tools.get(n, "")
    if (tool := e.assets.get(primary)) and tool.condition and fits(tool, spec, town, n):
        return primary
    return next(
        (
            key
            for key, asset in e.assets.items()
            if asset.owner == n and asset.condition and fits(asset, spec, town, n)
        ),
        "",
    )


def select(
    w: World,
    n: str,
    skill: str,
    rank: int,
    account: str,
    *,
    projected: dict[str, int] | None,
    volunteer: bool,
) -> Selection | None:
    """Choose a particular asset, the supplies to fit one, or a hand method."""
    e = w.economy
    town = w.people[n].town
    if station := personal(w, n, skill):
        return None if station in e.occupied else (station, {}, e.assets[station])
    spec = e.equipment.get(skill)
    hand: Selection = ("", {}, None)
    if not spec or not spec.shared or rank < 1 or account != town + " market":
        return hand
    key = town + " " + skill
    tool = e.assets.get(key)
    if tool and not fits(tool, spec, town, town):
        return hand
    if key in e.occupied:
        return hand if volunteer else None
    if tool and tool.condition:
        return key, {}, tool
    if volunteer:
        return hand
    stock = projected if projected is not None else e.stock[account]
    if stock.get("parts", 0) >= 2 and stock.get("wood", 0) >= 2:
        return key, {"parts": 2, "wood": 2}, tool
    if stock.get("wood", 0) >= 5:
        return key, {"wood": 5}, tool
    return hand


def required(w: World, skill: str) -> dict[str, int]:
    return {
        item: spec.methods[skill]
        for item, spec in w.economy.implements.items()
        if skill in spec.methods
    }


def ready(w: World, b: Batch) -> bool:
    """The bound tool still has the promised function, holder and provenance."""
    if b.implements != required(w, b.skill):
        return False
    if not b.station:
        return not b.price
    spec = w.economy.equipment.get(b.skill)
    if not spec:
        return False
    shared = spec.shared and b.station == b.town + " " + b.skill
    asset = w.economy.assets.get(b.station)
    if not asset:
        return shared and bool(b.price) and not b.equipment_source
    if (
        not fits(asset, spec, b.town, b.town if shared else b.worker)
        or asset.source != b.equipment_source
    ):
        return False
    if b.price:
        return shared and not asset.condition
    return asset.condition > 0
