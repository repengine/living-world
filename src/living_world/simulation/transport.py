"""Carriage under another owner's title, from a hand load to a reserved cart."""

from ..domain.accounts import inventory, open_store, transfer
from ..domain.presence import at_service
from ..domain.resources import PACK, Batch, Load
from ..domain.state import Invalid, Task, World


def cart(
    w: World, town: str, size: int, *, partial: bool = False, committed: frozenset[str] = frozenset()
) -> str:
    """Take the smallest suitable cart. A divisible pickup may take a smaller load."""
    if size <= PACK:
        return ""
    used = {load.cart for load in w.economy.loads.values()}
    options = sorted(
        (capacity, key)
        for key, capacity in w.economy.markets[town].carts.items()
        if capacity > PACK
        and key not in used
        and key not in w.economy.occupied
        and key not in committed
    )
    for capacity, key in options:
        if capacity >= size:
            return key
    if partial:
        return options[-1][1] if options else ""
    raise Invalid("No transport with enough space is available.")


def capacity(w: World, t: Task) -> int:
    return w.economy.markets[t.town].carts.get(t.cart, 0) if t.cart else PACK


def check(w: World, t: Task, size: int) -> None:
    if (
        size > capacity(w, t)
        or t.actor in w.economy.loads
        or t.cart
        and (
            not at_service(w, t.actor, "market")
            or t.cart not in t.locks
            or any(load.cart == t.cart for load in w.economy.loads.values())
        )
    ):
        raise Invalid("The agreed transport is unavailable.")


def entrust(
    w: World,
    t: Task,
    goods: dict[str, dict[str, int]],
    source: int,
    *,
    author: str,
    authority: int,
    order: Batch | None = None,
) -> Load:
    """The carrier takes custody without putting the goods in personal inventory."""
    check(w, t, sum(sum(items.values()) for items in goods.values()))
    load = Load(
        source=source,
        order=order,
        town=t.town,
        capacity=capacity(w, t),
        cart=t.cart,
        author=author,
        authority=authority,
    )
    w.economy.loads[t.actor] = load
    open_store(w, load.account)
    pack(w, load, goods)
    return load


def pack(w: World, load: Load, goods: dict[str, dict[str, int]]) -> None:
    if load.manifest or sum(sum(items.values()) for items in goods.values()) > load.capacity:
        raise Invalid("The goods do not fit an empty load.")
    for owner, items in goods.items():
        for item, quantity in items.items():
            transfer(w, owner, load.account, item, quantity)
    load.manifest = inventory(w, load.account).copy()
