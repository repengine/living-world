"""Joint undertakings share a crop or a real store, with an agreed division of output."""

from __future__ import annotations

from ..domain import agreements
from ..domain.accounts import transfer
from ..domain.presence import together, witness
from ..domain.resources import Batch
from ..domain.state import Invalid, Task, World
from ..domain.ties import Offer
from . import production


def field(w: World, n: str, k: str) -> tuple[str, str, str] | None:
    """Choose a planted parcel on which *both* people may volunteer."""
    if w.season not in {"summer", "autumn"}:
        return None
    town = w.people[n].town
    taken = {a.plot for a in w.society.offers if a.plot}
    fields = w.economy.fields
    for plot in sorted(
        fields, key=lambda label: (fields[label].owner not in {n, k}, fields[label].tended, label)
    ):
        f = fields[plot]
        if (
            f.town != town
            or not witness(w, n, town, f.site)
            or not f.sown
            or plot in taken
            or f.tended_day == w.day
            or plot in w.economy.occupied
        ):
            continue
        if f.owner in {n, k}:
            return plot, f.owner, f.owner
        if f.owner == town or (f.owner != w.player and w.economy.cultivate.get(f.owner, False)):
            return plot, f.owner, town + " market"
    return None


def eligibility(w: World, a: Offer) -> bool:
    if not a.plot:
        return True
    f = w.economy.fields.get(a.plot)
    return bool(
        f
        and f.town == a.town
        and f.owner == a.landlord
        and (
            f.owner in {a.actor, a.target, a.town}
            or f.owner != w.player
            and w.economy.cultivate.get(f.owner, False)
        )
        and (f.sown or a.contributions and f.last_crop >= a.due - 3)
        and w.season in {"summer", "autumn"}
    )


def inspect(w: World, n: str, arrival: int) -> None:
    """A participant can check the agreed plot or shared store in person."""
    p = w.people[n]
    for entry in agreements.open_business(p, w.at):
        meeting = entry.meeting
        if (
            entry.terms.kind != "project"
            or not entry.agreed
            or not witness(w, n, meeting.place, meeting.site)
            or any(a.accepted == meeting.event and eligibility(w, a) for a in w.society.offers)
        ):
            continue
        source = w.emit(
            n,
            "work unavailable",
            f"{n} found no further work on the agreed {entry.terms.item} project at {p.site}.",
            causes=[meeting.event, arrival],
            audience=[n],
        )
        agreements.update(w, meeting.event, source)


def ready(w: World, a: Offer, n: str) -> bool:
    if a.item == "supper" and n == a.target and a.actor not in a.contributions:
        return False
    if a.plot:
        if n == a.target and a.actor not in a.contributions:
            return False
        f = w.economy.fields.get(a.plot)
        if f and (f.tended_day == w.day or a.plot in w.economy.occupied):
            return False
    return True


def check(w: World, a: Offer, n: str, batch: Batch | None = None) -> None:
    p = w.people[n]
    if (
        a.town != p.town
        or a.site != p.site
        or w.day > a.due
        or not eligibility(w, a)
        or n in a.contributions
        or a.kind != "project"
    ):
        raise Invalid("The agreed land, access or season changed.")
    if not ready(w, a, n):
        raise Invalid("Wait for the preceding contribution and an open work period.")
    cooking = a.item == "supper" and n == a.target
    if cooking and not together(w, n, a.actor):
        raise Invalid("The other diner has not arrived.")
    if batch and (
        batch.worker != n
        or batch.plot != a.plot
        or batch.town != a.town
        or batch.account != (a.store if cooking else a.beneficiary or n)
        or (a.item != "supper" and batch.skill != a.item)
    ):
        raise Invalid("The exact agreed work must take place.")


def bind(w: World, t: Task, a: Offer) -> Batch:
    n = t.actor
    p = w.people[n]
    check(w, a, n)
    if a.item == "supper":
        if n == a.actor:
            b = Batch(
                worker=n,
                skill="prepare",
                account=n,
                town=p.town,
                hours=1,
                rank=0,
                improvised=False,
                detail="supper",
                inputs={"grain": 1},
            )
        else:
            meal = production.plan(w, n, "hearth", a.store, projected={"grain": 1, "fuel": 1})
            if not meal:
                raise Invalid("The promised cooking time is missing.")
            meal.providers = {"fuel": n}
            b = meal
        if p.labor < b.hours or not production.supplied(w, b):
            raise Invalid("The promised ingredient or preparation time is missing.")
        return b
    quoted = production.plan(w, n, a.item, a.beneficiary or n, a.plot, volunteer=True)
    if not quoted:
        raise Invalid("The named task needs available labor, inputs and an open workspace.")
    if a.plot and (quoted.price or quoted.inputs or quoted.seed or quoted.grain):
        raise Invalid("A volunteer cannot authorize purchases or planting for this field.")
    return quoted


def _pot(w: World, a: Offer, b: Batch, charged: int) -> str:
    n = b.worker
    donor, cook = a.actor, a.target
    p = w.people[n]
    if p.labor < b.hours - charged or not production.supplied(w, b):
        raise Invalid("The supper inputs and labor must still be available.")
    if n == donor:
        transfer(w, n, a.store, "grain", 1)
        a.goods[n] = {"grain": 1}
        p.labor -= b.hours - charged
        return f"{n} set aside a grain ration at the table."
    if w.economy.stock[a.store].get("grain", 0) != 1:
        raise Invalid("Wait for the grain first.")
    if not production.produce(w, cook, "hearth", a.store, batch=b, charged=charged):
        raise Invalid("No supper could be made.")
    a.goods.clear()
    portions = w.economy.stock[a.store]["food"]
    transfer(w, a.store, donor, "food", 1)
    transfer(w, a.store, cook, "food", portions - 1)
    return f"{cook} cooked the grain with one fuel. {donor} took one portion and {cook} took {portions - 1}."


def contribute(w: World, a: Offer, b: Batch | None, charged: int, n: str) -> str:
    if not b:
        raise Invalid("The exact agreed work must take place.")
    check(w, a, n, b)
    if a.item == "supper":
        return _pot(w, a, b, charged)
    if not production.produce(w, n, a.item, b.account, batch=b, charged=charged):
        raise Invalid("The agreed batch could not be completed.")
    if a.plot:
        return f"{n} worked on {a.plot} for {a.beneficiary}."
    for item, qty in b.outputs.items():
        transfer(w, n, a.store, item, qty)
    a.goods[n] = b.outputs.copy()
    return (
        f"{n} added "
        + ", ".join(f"{qty} {item}" for item, qty in b.outputs.items())
        + " to their shared store."
    )


def settle(w: World, a: Offer, *, success: bool = False) -> dict[str, int]:
    """Divide completed output or release actual deposits on lapse or death."""
    if not success and a.accepted:
        from .occupation import stop

        for agenda in (w.tasks, w.suspended):
            for person in (a.actor, a.target):
                job = agenda.get(person)
                if job and job.verb in {"fulfill", "contribute"} and job.agreement == a.accepted:
                    stop(
                        w,
                        person,
                        paused=agenda is w.suspended,
                        reason="The agreement ended.",
                        source=a.accepted,
                    )
    if not a.store:
        return {}

    def destination_for(n: str) -> str:
        return deposit(w, a.town, n, a.accepted, a.site)

    from .custody import deposit

    store = w.economy.stock[a.store]
    result = {k: v for k, v in store.items() if v}
    if success:
        for item, qty in result.items():
            first = (
                (qty + 1) // 2
                if a.goods.get(a.actor, {}).get(item, 0) >= a.goods.get(a.target, {}).get(item, 0)
                else qty // 2
            )
            for n, amount in ((a.actor, first), (a.target, qty - first)):
                if amount:
                    transfer(w, a.store, destination_for(n), item, amount)
    else:
        for n, goods in a.goods.items():
            for item, qty in goods.items():
                destination = destination_for(n)
                transfer(w, a.store, destination, item, qty)
    if any(store.values()):
        raise Invalid("Unsettled joint property.")
    del w.economy.stock[a.store]
    a.store = ""
    a.goods.clear()
    return result
