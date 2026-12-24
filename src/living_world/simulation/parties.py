"""The people entitled and willing to travel together for a particular purpose."""

from ..domain.invariants import ADULT
from ..domain.presence import present, together
from ..domain.state import Expedition, Invalid, Task, World
from ..domain.ties import Lodging
from ..domain.ways import Invitation, Party
from . import access, attendance, housing, needs


def household(w: World, n: str, h: Lodging, companion: str = "") -> Party:
    leader = h.guardian or n
    guests = [n, *([companion] if companion else []), *h.companions]
    if (
        w.society.lodging.get(n) is not h
        or not h.consent
        or h.due
        or h.declined
        or h.moving
        or not housing.adult(w, leader)
    ):
        raise Invalid("First obtain a current invitation.")
    consents = {n: h.consent}
    if companion:
        other = w.society.lodging.get(companion)
        if not other or other.moving or other.guardian or other.companions:
            raise Invalid("Your companion needs a separate invitation.")
        consents[companion] = other.consent
    invitation = Invitation(
        host=h.host,
        home=h.home,
        site=h.site,
        guest=n,
        consent=consents,
        escort=companion,
        continuing=h.continuing,
    )
    group = Party(
        leader=leader,
        others=[k for k in guests if k != leader],
        source=h.consent,
        destination=h.town,
        invitation=invitation,
    )
    check(w, group, initial=True)
    return group


def can_accompany(w: World, guardian: str, ward: str) -> bool:
    """Check availability before asking. A response cannot be inferred from availability."""
    return (
        ward != w.player
        and access.responsible(w, guardian, ward)
        and not needs.assisted(w, ward)
        and ward not in w.tasks
        and ward not in w.suspended
        and ward not in w.journeys
    )


def escort(w: World, guardian: str, invitations: dict[str, int], destination: str) -> Party | None:
    if (
        not invitations
        or not destination
        or not all(can_accompany(w, guardian, k) for k in invitations)
    ):
        raise Invalid("A dependent must be here and able to walk with their guardian.")
    wards = []
    for k, cause in invitations.items():
        if attendance.welcomes(w, k, guardian):
            wards.append(k)
        else:
            w.emit(
                k,
                "declined",
                f"{k} declined to walk with {guardian}.",
                audience=[k, guardian],
                counterparty=guardian,
                causes=[cause],
            )
    if not wards:
        return None
    source = w.emit(
        guardian,
        "accompaniment",
        f"{guardian} and {', '.join(wards)} agree to walk together.",
        audience=[guardian, *wards],
        causes=[invitations[k] for k in wards],
    )
    return Party(
        leader=guardian,
        others=wards,
        source=source,
        destination=w.people[guardian].town,
        local_stop=destination,
    )


def column(a: Expedition) -> Party:
    return Party(
        leader=a.commander,
        others=[k for k in a.party if k != a.commander],
        source=a.origin,
        destination=a.opponent,
    )


def current(w: World, t: Task) -> Party | None:
    if not t.journey:
        return None
    active = w.journeys.get(t.actor)
    if not active or active.source != t.journey:
        raise Invalid("No matching journey.")
    return active.party


def check(
    w: World, group: Party, *, initial: bool = False, admitting: bool = False, reaching: str = ""
) -> None:
    n = group.leader
    if n not in w.people or len(set(group.members)) != len(group.members):
        raise Invalid("Check the membership of the traveling party.")
    p = w.people[n]
    for k in group.members:
        if (
            not present(w, k, p.town, p.site)
            or k in w.civic.imprisoned
            or k in w.tasks
            or k != n
            and (k in w.suspended or k == w.player)
        ):
            raise Invalid("A party member is unavailable.")
    h = group.invitation
    if group.local_stop:
        if (
            h
            or admitting
            or group.destination != p.town
            or not group.others
            or not all(can_accompany(w, n, k) and attendance.welcomes(w, k, n) for k in group.others)
        ):
            raise Invalid("The agreement to walk together has changed.")
        return
    if not h:
        a = w.civic.army
        if (
            not a
            or a.objective != "raid"
            or a.phase not in {"muster", "approach"}
            or w.civic.leaders.get(p.town) != n
            or a.town != p.town
            or column(a) != group
            or len(group.members) < 2
            or set(a.withdrawn).intersection(group.members)
        ):
            raise Invalid("No current authority for that march.")
        return
    bed = w.society.lodging.get(h.guest)
    if not bed or (bed.guardian or h.guest) != n or group.source != bed.consent:
        raise Invalid("The invitation has changed.")
    expected = [h.guest, *([h.escort] if h.escort else []), *bed.companions]
    if group.guests != expected or set(h.consent) != {h.guest, *([h.escort] if h.escort else [])}:
        raise Invalid("The invited people have changed.")
    if bed.guardian and (w.people[h.guest].guardian != n or w.people[h.guest].age >= ADULT):
        raise Invalid("The guardian can no longer authorize this move.")
    if h.continuing != bed.continuing or h.continuing and (not bed.guardian or p.home != h.home):
        raise Invalid("The agreement to live with the guardian has changed.")
    if h.escort and not housing.accepts(w, h.escort, n, continuing=not initial):
        raise Invalid("Your companion must agree to leave with you.")
    for k, acceptance in h.consent.items():
        seat = w.society.lodging.get(k)
        if (
            not seat
            or not acceptance
            or seat.home != h.home
            or seat.host != h.host
            or seat.town != group.destination
            or seat.site != h.site
            or seat.due
            or seat.expires <= w.day
            or seat.declined
            or seat.consent != acceptance
            or seat.moving == initial
        ):
            raise Invalid("First obtain a current invitation for everyone.")
    for k in bed.companions:
        if k in w.society.lodging or w.people[k].guardian != h.guest or w.people[k].age >= ADULT:
            raise Invalid("Resolve the changed arrangements for dependents first.")
    # The invitation travels with the party. A host still beside them can
    # report a change. Otherwise they have to reach the agreed entrance.
    entrance = p.town == group.destination and h.site in {p.site, reaching}
    if (admitting or entrance or together(w, n, h.host)) and not housing.room(
        w, bed, group.guests, returning=bed.host == h.guest
    ):
        raise Invalid("The host cannot accommodate the party.")
    if any(
        q.alive
        and q.guardian in group.members
        and q.name not in group.guests
        and (p.town != group.destination or q.guardian in group.guests)
        for q in w.people.values()
    ):
        raise Invalid("Arrange accommodation for remaining dependents first.")
    if admitting:
        home = w.economy.homes[h.home]
        if p.town != home.town or p.site != home.site or home.site != h.site:
            raise Invalid("The agreed residence is not here.")
        if (
            bed.guardian
            and not h.continuing
            and (not together(w, n, h.host) or not housing.adult(w, h.host))
        ):
            raise Invalid("The new guardian must receive the dependent in person.")


def admission(w: World, t: Task) -> Party:
    group = current(w, t)
    if (
        not group
        or not group.invitation
        or group.invitation.home != t.item
        or group.source != t.agreement
    ):
        raise Invalid("Travel under the agreed invitation first.")
    check(w, group, admitting=True)
    return group
