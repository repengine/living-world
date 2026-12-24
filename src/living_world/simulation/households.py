"""Physical access to shared supplies, protected meals and competing claims."""

from ..domain.accounts import available, possessed
from ..domain.presence import at_home, can_work
from ..domain.state import Invalid, World


def members(w: World, home: str) -> list[str]:
    """Residence survives a temporary absence. It confers no reach at a distance."""
    return [k for k, p in w.people.items() if p.home == home and p.alive]


def table(w: World, n: str) -> str:
    """Membership conveys access to common goods here, never the goods of a housemate."""
    label = at_home(w, n)
    if not label or n in w.civic.imprisoned or not w.economy.homes[label].pooled:
        return ""
    return label


def account(w: World, n: str) -> str:
    label = table(w, n)
    return label + " pantry" if label else ""


def rotation(w: World, names: list[str], last: int) -> list[str]:
    queue = sorted(names, key=lambda k: w.people[k].claim_order)
    first = next((i for i, k in enumerate(queue) if w.people[k].claim_order > last), 0)
    return queue[first:] + queue[:first]


def divide(w: World, claims: dict[str, int], stock: int, last: int) -> dict[str, int]:
    """One unit per person each pass. Preserve order through a partial final round."""
    applicants = rotation(w, [k for k, qty in claims.items() if qty > 0], last)
    portions: dict[str, int] = {}
    while applicants and stock > 0:
        for k in applicants:
            if stock <= 0:
                break
            portions[k] = portions.pop(k, 0) + 1
            stock -= 1
        applicants = [k for k in applicants if portions.get(k, 0) < claims[k]]
    return portions


def meal_shares(w: World, claims: dict[str, int]) -> dict[str, int]:
    """Quotes never consume or bind a share. The clock reserves actual servings."""
    tables: dict[str, dict[str, int]] = {}
    for n, qty in claims.items():
        if qty > 0 and (label := table(w, n)):
            tables.setdefault(label, {})[n] = qty
    result: dict[str, int] = {}
    for label, requests in tables.items():
        stock = available(w, label + " pantry", "food")
        result.update(divide(w, requests, stock, w.economy.homes[label].served))
    return result


def prospect(w: World, n: str, item: str = "food") -> int:
    """Estimate an equal share without inspecting anyone else's purse or need."""
    label = table(w, n)
    if not label or not (qty := available(w, label + " pantry", item)):
        return 0
    # Budget for a housemate's return. Actual service uses present claims.
    queue = rotation(w, members(w, label), w.economy.homes[label].served)
    base, extra = divmod(qty, len(queue))
    return base + int(n in queue[:extra])


def free_space(w: World, home: str) -> int:
    pantry = home + " pantry"
    deposits = sum(
        t.units for t in w.tasks.values() if t.proof == home and t.verb == "store" and t.item != "coins"
    )
    return w.economy.homes[home].capacity - sum(possessed(w, pantry).values()) - deposits


def pantry_food(w: World, n: str) -> int | None:
    """Portions a member here may withdraw, exclusive of holds and any protected share."""
    label = table(w, n)
    if not label:
        return None
    home = w.economy.homes[label]
    qty = available(w, label + " pantry", "food")
    return qty if n == home.delegate else min(4, max(0, qty - home.reserve))


def pantry_account(w: World, n: str, verb: str, item: str, units: int) -> str:
    e = w.economy
    label = table(w, n)
    if not label or not can_work(w, n):
        raise Invalid("No shared household store here or no time to visit it.")
    home = e.homes[label]
    pool = label + " pantry"
    if verb == "store" and item != "coins" and units > free_space(w, label):
        raise Invalid("There is no room left in the pantry.")
    if (
        verb == "retrieve"
        and n != home.delegate
        and (item != "food" or units > (pantry_food(w, n) or 0))
    ):
        raise Invalid("No authority for that withdrawal")
    return pool
