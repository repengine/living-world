"""Physical access to shared supplies, protected meals and competing claims."""

from ..domain.accounts import available, cash, increase, possessed, transfer
from ..domain.presence import asleep, at_home, can_work, present
from ..domain.state import DAY, Invalid, World
from . import custody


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


def pending(w: World, pool: str, item: str = "") -> int:
    return sum(
        t.units
        for t in w.tasks.values()
        if t.proof == pool and t.verb == "store" and (t.item == item if item else t.item != "coins")
    )


def free_space(w: World, home: str) -> int:
    pantry = home + " pantry"
    deposits = pending(w, pantry)
    return w.economy.homes[home].pantry_capacity - sum(possessed(w, pantry).values()) - deposits


def pantry_food(w: World, n: str) -> int | None:
    """Portions a member here may withdraw, exclusive of holds and any protected share."""
    label = table(w, n)
    if not label:
        return None
    home = w.economy.homes[label]
    qty = available(w, label + " pantry", "food")
    return qty if n == home.delegate else min(4, max(0, qty - home.reserve))


def rent_fund(w: World, n: str) -> str:
    if at_home(w, n) and n not in w.civic.imprisoned and not table(w, n):
        return destination(w, n, "coins")
    return ""


def destination(w: World, n: str, item: str) -> str:
    """A delayed order names this residence and purpose. It conveys no rights."""
    label = w.people[n].home
    h = w.economy.homes.get(label)
    if h and h.pooled:
        return label + " pantry"
    if h and item == "coins" and n == h.tenant and h.rent_fund == label + " rent":
        return h.rent_fund
    return ""


def pantry_account(w: World, n: str, verb: str, item: str, units: int) -> str:
    e = w.economy
    label = table(w, n)
    if not can_work(w, n):
        raise Invalid("No time to visit the store.")
    if not label:
        # In separate households only the tenant may handle rent lying here.
        if item == "coins" and (fund := rent_fund(w, n)):
            return fund
        raise Invalid("No shared household store here.")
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


def release(w: World, n: str, label: str, *, heir: str = "") -> None:
    """Ending a tenancy releases dedicated deposits and leaves accrued debts intact."""
    h = w.economy.homes.get(label)
    if not h:
        return
    if h.delegate == n and not w.people[n].alive:
        h.delegate = ""
    if h.tenant != n:
        return
    h.tenant = ""
    h.next_rent = 0
    pool, h.rent_fund = h.rent_fund, ""
    if pool == label + " rent" and (amount := cash(w, pool)):
        destination = custody.rent_account(
            w, h.town, n, heir or (n if w.people[n].alive else h.town), premises=h.site
        )
        transfer(w, pool, destination, "coins", amount)


def rents(w: World) -> None:
    """Settle existing leases against deposits at the address, including during absence."""
    e = w.economy
    for label, h in e.homes.items():
        if not h.tenant or w.day < h.next_rent:
            continue
        n, owner = h.tenant, h.owner
        if n == owner or not w.people[n].alive:
            release(w, n, label)
            continue
        h.next_rent = w.day + 7
        pool = h.rent_fund
        allowed = pool == label + " rent" or h.pooled
        paid = min(cash(w, pool), h.rent) if allowed else 0
        if paid:
            receiver = custody.rent_account(w, h.town, n, owner, premises=h.site)
            transfer(w, pool, receiver, "coins", paid)
        due = h.rent - paid
        # Owners can inspect the ledger here. Money is held here until collected.
        source = w.emit(
            "",
            "rent",
            f"{label} paid {paid} of {h.rent} rent.",
            town=h.town,
            site=h.site,
            audience=[
                k
                for k in (n, owner)
                if k in w.people and present(w, k, h.town, h.site) and not asleep(w, k)
            ],
            changes={"paid": paid, "unpaid": due},
        )
        if due and owner in w.people:
            increase(w.people[n].debts, owner, due)
            e.loan_due.setdefault(n, {}).setdefault(owner, w.at + 7 * DAY)
            e.loan_source.setdefault(n, {}).setdefault(owner, source)


def lease_terms(w: World, n: str) -> list[str]:
    """A tenant knows the terms. Only a local inspection reveals the balance."""
    terms = []
    for label, h in w.economy.homes.items():
        if h.tenant != n:
            continue
        pooled = h.rent_fund == label + " pantry"
        account_name = "the common purse" if pooled else "your rent deposit"
        terms.append(
            f"Rent on {label} is {h.rent} coins every week, next due at the end of day {h.next_rent} from {account_name}."
        )
        if h.rent_fund in {account(w, n), rent_fund(w, n)}:
            balance = cash(w, h.rent_fund)
            terms.append(
                f"You see {balance} coins there. Use ‘store {h.rent} coins’ to leave money here. Allow one hour."
            )
    return terms
