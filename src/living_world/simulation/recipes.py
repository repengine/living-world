"""Material conversions shared by production and reasoning about substitute supplies."""

METHODS = frozenset({"grind", "bake", "hearth", "roast", "forge", "build", "weave", "repair"})


def convert(
    skill: str, rank: int, equipped: bool, inv: dict[str, int]
) -> tuple[dict[str, int], dict[str, int], dict[str, int], str] | None:
    """Resolve a single batch. Access to the site, water and tools is checked by the caller."""
    detail = skill
    inputs: dict[str, int] = {}
    outputs: dict[str, int] = {}
    raw: dict[str, int] = {}
    if skill == "forge":
        material = "scrap" if inv.get("scrap", 0) >= 2 else "ore"
        inputs = {material: 2, "fuel": 1}
        outputs = {"parts": 2 + rank if equipped else 1}
        detail = "forge from " + material
    elif skill == "weave":
        inputs = {"wool": 2}
        outputs = {"cloth": 1 + int(equipped and rank >= 2)}
    elif skill == "build":
        inputs = {"wood": 2}
        outputs = {"boards": 2 + int(equipped and rank >= 2)}
    elif skill == "repair":
        if inv.get("scrap", 0) >= 2:
            inputs = {"scrap": 2}
            outputs = {"parts": 1}
        else:
            inputs = {"wood": 1}
            outputs = {"scrap": 1}
    elif skill == "grind":
        amount = min(inv.get("grain", 0), 18 + rank * 3 if equipped else 5 + rank)
        if amount <= 0:
            return None
        inputs = {"grain": amount}
        outputs = {"flour": amount if equipped else max(1, amount * 3 // 4)}
    elif skill == "bake":
        # Fish is perishable. Protect seed grain and prefer the fresh catch.
        portions = 22 + rank * 2 if equipped else 6 + rank
        fish = min(portions, inv.get("fish", 0))
        flour = min(portions - fish, inv.get("flour", 0))
        if not fish + flour:
            return None
        if fish:
            inputs["fish"] = fish
        if flour:
            inputs["flour"] = flour
        inputs["fuel"] = 2 if equipped else 1
        raw["water"] = (fish + flour + 4) // 5
        outputs = {"food": (fish + flour) * (3 + int(equipped and rank >= 2))}
        detail = "bake " + ("mixed" if flour and fish else "fish" if fish else "flour")
    elif skill == "roast":
        # Direct heat cooks fresh fish without drawing on a household's drinking claim.
        qty = min(4 + rank, inv.get("fish", 0))
        if qty <= 0:
            return None
        inputs = {"fish": qty, "fuel": 1}
        outputs = {"food": qty * (2 + int(rank >= 2))}
        detail = "roast fish"
    elif skill == "hearth":
        ingredient = next((k for k in ("fish", "flour", "grain") if inv.get(k, 0)), "")
        if not ingredient:
            return None
        qty = min(3 + rank // 2, inv[ingredient])
        inputs = {ingredient: qty, "fuel": 1}
        raw["water"] = 1
        outputs = {"food": qty * (2 + int(rank > 1 or ingredient == "flour"))}
        detail = "hearth " + ingredient
    if (
        "fuel" in inputs
        and inv.get("fuel", 0) < inputs["fuel"]
        and skill in {"hearth", "bake", "roast"}
        and inv.get("straw", 0) >= 2 * inputs["fuel"]
    ):
        inputs["straw"] = inputs.pop("fuel") * 2
        detail += " burning straw"
    if not outputs or any(inv.get(k, 0) < qty for k, qty in inputs.items()):
        return None
    return inputs, outputs, raw, detail
