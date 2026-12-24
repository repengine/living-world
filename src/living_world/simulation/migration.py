"""Decisions to seek shelter or leave a household."""

from ..domain.invariants import ADULT
from ..domain.presence import together as near
from ..domain.state import Invalid, Task, World
from ..domain.ties import Lodging
from ..mechanics import draw
from . import accommodation, housing, lodging, postage, preparations
from .biography import milestone
from .proposals import Submit


def seek(w: World, n: str, *, submit: Submit) -> None:
    """A change in danger can bring a move forward. Familiar places can still be safer."""
    p = w.people[n]

    if p.next_move > w.day or not housing.adult(w, n) or n == w.player or n in w.suspended:
        return
    h = w.society.lodging.get(n)
    p.next_move = w.day + 2
    if h:
        if h.consent and not h.due and not h.guardian and not h.declined:
            try:
                preparations.depart(
                    w,
                    Task(actor=n, verb="relocate", target=h.host, cause=h.consent, agreement=h.consent),
                    h,
                    submit=submit,
                )
            except Invalid as exc:
                p.about_move = w.emit(
                    n, "journey delayed", f"{n} could not set out. {exc}", causes=[h.consent]
                )
        return
    candidates = lodging.hosts(w, n)
    closed_until = w.blocked.get("road", 0)
    if closed_until > w.day and any(postage.address(w, n, k) != p.town for k in candidates):
        if p.route_notice != closed_until:
            p.about_move = w.emit(
                n,
                "route unavailable",
                f"{n} cannot send a lodging request across the closed pass.",
                causes=[p.about_move, p.last_appeal],
            )
            p.route_notice = closed_until
        candidates = [k for k in candidates if postage.address(w, n, k) == p.town]
    else:
        p.route_notice = 0
    for k in candidates:
        if p.lodging_retry.get(k, 0) > w.day:
            continue
        try:
            submit(w, Task(actor=n, verb="shelter", target=k, cause=p.lodging_evidence.get(k, 0)))
            return
        except Invalid as exc:
            p.lodging_retry[k] = w.day + 2
            p.lodging_evidence[k] = w.emit(
                n, "contact unavailable", f"{n} could not reach {k}. {exc}", causes=[p.about_move]
            )
    p.about_move = w.emit(
        n,
        "no lodging",
        f"{n} has no reachable invitation at present.",
        causes=[p.last_appeal, p.formation, p.about_move, w.economy.injury.get(n, 0)],
    )
    p.next_move = min(
        [w.day + 14, *[x for x in [closed_until, *p.lodging_retry.values()] if x > w.day]]
    )


def reunite(w: World, guest: str, *, submit: Submit) -> None:
    """A guardian may seek a place for a ward. The home still has its own authority."""
    q = w.people[guest]
    n = q.guardian
    if not n or w.player in (n, guest) or not near(w, n, guest):
        return
    p = w.people[n]
    home = w.economy.homes.get(p.home)
    if (
        not home
        or p.home == q.home
        or home.town != p.town
        or not housing.adult(w, n)
        or n in w.suspended
        or guest in w.tasks
        or guest in w.suspended
        or n in w.society.lodging
        or p.danger_since >= 0
    ):
        return
    h = w.society.lodging.get(guest)
    if h and (not h.continuing or not h.consent or h.due or h.declined or h.moving):
        return
    host = h.host if h else n if n in {home.owner, home.delegate} else home.delegate
    if not host or p.lodging_retry.get(host, 0) > w.day:
        return
    cause = h.consent if h else q.formation
    if not housing.accepts(w, n, guest):
        p.about_move = w.emit(
            n, "lodging deferred", f"{n} will not try to move {guest} in today.", causes=[cause]
        )
        return
    try:
        submit(
            w,
            Task(
                actor=n,
                verb="send",
                item=guest,
                target=host,
                cause=cause,
                agreement=h.consent if h else 0,
            ),
        )
    except Invalid as exc:
        p.about_move = w.emit(
            n, "journey delayed", f"{n} could not accompany {guest}. {exc}", causes=[cause]
        )


def consider(w: World, n: str, *, submit: Submit) -> None:

    p = w.people[n]
    if not housing.adult(w, n) or n in w.suspended or n in w.society.lodging:
        return
    if p.partner and n != w.player and p.partner != w.player and near(w, n, p.partner):
        q = w.people[p.partner]
        # A parent may move to share the work of raising their own dependents.
        # An existing lease or someone's access to a pooled pantry is not consent.
        house = w.economy.homes.get(q.home)
        host = q.bonds.get(n)
        if (
            p.home != q.home
            and p.traits.get("loyalty", 50) >= 50
            and p.formation
            and not any(r.alive and r.guardian == n for r in w.people.values())
            and any(w.people[x].alive and w.people[x].guardian == q.name for x in p.children)
            and house
            and house.town == p.town
            and accommodation.vacant(w, q.home, [n])
            and q.name in {house.owner, house.delegate}
            and q.labor > 0
            and q.name not in w.civic.imprisoned
            and q.name not in w.tasks
            and host
            and host.trust >= 10
            and host.resentment < 10
        ):
            invite = milestone(
                w,
                q.name,
                "offered lodging",
                f"{q.name} offered {n} a place at {q.home} to share childcare.",
                n,
                causes=[q.formation, host.last],
            )
            w.society.lodging[n] = Lodging(
                host=q.name,
                home=q.home,
                town=q.town,
                site=house.site,
                source=invite,
                consent=invite,
                expires=w.day + 7,
            )
            submit(w, Task(actor=n, verb="relocate", target=q.name, cause=invite))
        return
    if (
        n == w.player
        or p.known_partner
        or p.pregnancy
        or p.age < ADULT
        or p.health < 45
        or p.traits.get("independence", 50) < 50
        or w.day < p.household_since + 180
        or any(q.alive and q.guardian == n for q in w.people.values())
    ):
        return
    pressured = p.hunger >= 2 or p.arrears >= 20 or sum(p.debts.values()) >= p.coins + 20
    curious = p.age < 29 and p.traits.get("curiosity", 50) + p.traits.get("ambition", 50) > 125
    if not (pressured or curious and draw(w, "relocation", 12) == 1):
        return
    if len(w.towns) > 1:
        seek(w, n, submit=submit)
    elif w.blocked.get("outside", 0) <= w.day:
        try:
            preparations.depart(
                w,
                Task(actor=n, verb="leave", units=30 + draw(w, "season away", 60), cause=p.formation),
                submit=submit,
            )
        except Invalid as exc:
            p.about_move = w.emit(
                n, "journey delayed", f"{n} could not set out. {exc}", causes=[p.formation]
            )
