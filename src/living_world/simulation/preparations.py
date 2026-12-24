"""A traveler's proposal to obtain supplies before an agreed departure."""

from ..domain import rations
from ..domain.presence import at_service, present
from ..domain.state import DAY, H, Invalid, Stop, Task, World
from ..domain.ties import Lodging
from . import attendance, custody, itineraries, journeys, needs, parties, passage
from .carriage import BORROW, RETURN, pickup_cart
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
        alternatives=rations.need(w, n)
        * int(required > 0 and p.coins < required + rations.requirement(w, n)),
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


def seek_property(w: World, n: str, *, submit: Submit) -> None:
    """A notice concerns a particular consignment. It does not put it on the shelf."""
    p = w.people[n]
    if (
        n == w.player
        or not present(w, n, p.town)
        or n in w.tasks
        or n in w.suspended
        or n in w.journeys
        or n in w.civic.imprisoned
        or n in w.economy.loads
    ):
        return
    for source, report in list(p.pickups.items()):
        d = report.deposit
        if d.town != p.town or custody.claimant(w, d) != n:
            continue
        if p.site == d.site and d not in w.society.deposits.values():
            del p.pickups[source]
            w.emit(
                n,
                "collection unavailable",
                f"The reported {report.item} is no longer here.",
                audience=[n],
                causes=[report.evidence],
            )
            continue
        duty = d.owner == d.town
        collect = Task(actor=n, verb="collect", routine=True, agreement=d.source)
        steps = [
            Stop(destination="site:" + d.site, task=collect, seconds=attendance.HANDOFF),
        ]
        if duty and not (p.site == d.site and at_service(w, n, "market")):
            if pickup_cart(w, n, source)[1]:
                borrow = Task(actor=n, verb=BORROW, agreement=source, routine=True)
                steps.insert(0, Stop(destination="market", task=borrow, seconds=attendance.HANDOFF))
            steps.append(
                Stop(destination="market", task=Task(actor=n, verb=RETURN), seconds=attendance.HANDOFF)
            )
        elif not duty and p.site != d.site:
            steps.append(itineraries.home(w, n))
        concern = p.traits.get("honesty" if duty else "diligence", 50)
        value = 12 + concern // 5 + min(12, report.amount)
        journeys.consider(
            w,
            n,
            f"collect {report.item} at {d.site}",
            steps,
            value=value,
            decision=report.evidence,
            reason="I can see property waiting for me."
            if d.site == p.site
            else "I heard the consignment arrived.",
            submit=submit,
        )
        return


def collections(w: World, *, submit: Submit) -> None:
    for key in w.society.deposits:
        custody.observe(w, key)
    for n in w.living():
        if w.people[n].pickups:
            seek_property(w, n, submit=submit)
