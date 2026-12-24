"""A traveler's proposal to obtain supplies before an agreed departure."""

from ..domain.state import DAY, H, Invalid, Stop, Task, World
from ..domain.ties import Lodging
from . import attendance, custody, journeys, needs, parties, passage
from .proposals import Submit


def depart(w: World, proposal: Task, invitation: Lodging | None = None, *, submit: Submit) -> None:
    """Spend only the traveler's own money and offer a portion to each ward in need.

    The offer grants neither the recipient's time nor consent. The remaining
    party and supplies will be checked again when everyone starts packing.
    """
    n = proposal.actor
    p = w.people[n]
    if n == w.player or not invitation and proposal.verb != "leave":
        raise Invalid("The traveler must decide what to spend.")
    members = [n]
    if invitation:
        if proposal.verb != "relocate" or proposal.agreement != invitation.consent:
            raise Invalid("Prepare for the agreed departure.")
        group = parties.household(w, n, invitation)
        if group.destination == p.town:
            submit(w, proposal)
            return
        if w.blocked.get("road", 0) > w.day:
            raise Invalid("The road is closed.")
        members = group.members
    missing = [k for k in members if not w.people[k].inventory.get("food")]
    if not missing:
        submit(w, proposal)
        return
    wards = [k for k in missing if k != n]
    required = max(0, 1 + len(wards) - p.inventory.get("food", 0))
    if not passage.portable(w, n, required) or any(
        w.people[k].guardian != n or not passage.portable(w, k, 1) for k in wards
    ):
        raise Invalid("There is no room to carry the missing meals.")
    stops: list[Stop] = []
    if required:
        price = p.coins // required
        if not price:
            raise Invalid("I cannot afford a portion for everyone.")
        purchase = Task(actor=n, verb="buy", item="food", units=required, limit=price)
        stops.append(journeys.destination(w, purchase))
    meeting = "site:" + p.site
    for k in wards:
        offer = Task(actor=n, verb="give", item="food", target=k)
        stops.append(attendance.handoff(p.site, offer))
    if invitation:
        stops.append(Stop(destination=meeting, task=proposal, seconds=H, effort=1))
    else:
        stops.append(journeys.destination(w, proposal))
    value = needs.provision_value(w, n, required)
    if p.thirst:
        value += needs.drink_value(w, n)
    if wards:
        value += p.traits.get("empathy", 50) // 3
    if not required:
        value += 6 * len(wards)
    why = journeys.consider(
        w,
        n,
        "prepare for departure",
        stops,
        value=value,
        alternatives=needs.need(w, n)
        * int(required > 0 and p.coins < required + needs.requirement(w, n)),
        decision=proposal.cause,
        due=invitation.expires * DAY if invitation else 0,
        reason=(
            f"{len(missing)} of us still need food for the trip."
            if len(missing) > 1
            else "One traveler still needs food."
        ),
        submit=submit,
    )
    if why:
        raise Invalid(why)


def collections(w: World, *, submit: Submit) -> None:

    for d in w.society.deposits.values():
        n = d.owner if d.owner in w.people else w.economy.markets[d.town].delegate
        if (
            n
            and n != w.player
            and n not in w.tasks
            and n not in w.suspended
            and custody.accessible(w, n, d)
        ):
            try:
                submit(w, Task(actor=n, verb="collect", routine=True))
            except Invalid as exc:
                w.emit(n, "collection unavailable", str(exc), causes=[d.source])
