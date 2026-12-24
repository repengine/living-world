"""Family, learning, maintenance of a household, named successors and movement."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain import Invalid, development
from ..domain.presence import together as near
from ..domain.state import DAY, YEAR, H, Task
from ..domain.ties import Estate, Lodging, Notice, Offer, Pregnancy, bond, remember
from ..domain.traits import Aptitude
from ..mechanics import attempt, draw
from .decisions import Ask, disabled
from .proposals import Submit

if TYPE_CHECKING:
    from ..domain.state import Person, World

from ..domain.invariants import ADULT, _ancestry
from ..domain.invariants import related as related

TRADES = "till build graze bake forge weave fish haul guard trade service grind chop mine sail repair gather hearth".split()
# Founder data describes prior commitments. Sharing an address does not imply a family.
COUPLES = (("Ewan", "Iona"), ("Bess", "Corin"), ("Jon", "Vera"), ("Fara", "Dain"))
CAREGIVERS = {
    "Kit": ["Iona", "Ewan"],
    "Effie": ["Iona", "Ewan"],
    "Pip": ["Vera", "Jon"],
    "Una": ["Fara", "Dain"],
    "Sil": ["May"],
    "Jo": ["Elin"],
}
GESTATE = set(
    "Iona Alys Effie Bess Sela Orla Vera Luz Mira Nell Fara Anya Una Ada Esme Maud Wren Gret Clare Tove Linn Willa May Rosa Nara Elin Rose Sil Jo Meg".split()
)
NAMES = "Al Ar Bel Ber Cal Cas Dan Del Ed El Ev Fen Gem Han Il Is Kel Len Lin Lio Mar Mer Nel Ol Or Quin Ren Ros Sel Tal Tam Tor Val Wen".split()
ENDINGS = "a an en er ia in is le ly on ra ren ri sa te va".split()


def _record(
    w: World,
    n: str,
    kind: str,
    text: str,
    other: str = "",
    *,
    audience: list[str] | None = None,
    causes: list[int] | None = None,
    urgent: bool = False,
) -> int:
    listeners = audience if audience is not None else [n, other] if other else [n]
    event = w.emit(
        n,
        kind,
        text,
        audience=list(dict.fromkeys(listeners)),
        causes=[i for i in causes or [] if i],
        urgent=urgent,
    )
    for k in w.events[-1].audience:
        remember(w.people[k], w.at, event, kind, text, other if k == n else n, milestone=True)
    return event


def _relate(w: World, child: str, parent: str, *, present: bool = True) -> None:
    c, p = w.people[child], w.people[parent]
    if parent not in c.parents:
        c.parents.append(parent)
        p.children.append(child)
    if not present:
        p.unannounced.append(child)
    for k, v in ((c, parent), (p, child)):
        if v not in k.unannounced:
            _welcome(k, v)


def _welcome(p: Person, child: str) -> None:
    b = bond(p, child)
    b.affection = max(35, b.affection)
    b.trust = max(25, b.trust)
    b.familiarity = max(10, b.familiarity)


def birth_notice(w: World, n: str, child: str) -> None:
    p = w.people[n]
    if child in p.unannounced:
        p.unannounced.remove(child)
        _welcome(p, child)


def enroll(w: World, n: str) -> None:
    p = w.people[n]
    p.born = w.day - p.age * YEAR - (draw(w, "birthday", YEAR) - 1)
    p.gestates = n in GESTATE
    p.aptitude = {k: 20 + draw(w, "aptitude", 65) for k in TRADES}
    p.customs = {
        k: p.traits.get(t, 50)
        for k, t in (("care", "empathy"), ("fairness", "honesty"), ("sharing", "loyalty"))
    }
    p.household_since = w.day
    p.clothing.condition = 30 + draw(w, "garment wear", 150)


def initialize(w: World) -> None:
    for n in sorted(w.people):
        enroll(w, n)
        p = w.people[n]
        if p.work in {"innkeeper", "publican"}:
            # Opening route notices are public correspondence addresses, not offers.
            w.society.inn_register[p.town] = n
    for x, y in COUPLES:
        if x not in w.people or y not in w.people:
            continue
        for n, k in ((x, y), (y, x)):
            p = w.people[n]
            p.partner = k
            b = bond(p, k)
            b.trust, b.affection, b.familiarity = 36, 46, 35
    for child, guardians in CAREGIVERS.items():
        if child not in w.people:
            continue
        for parent in guardians:
            _relate(w, child, parent)
        w.people[child].guardian = guardians[0]
        w.people[child].raised_by = list(guardians)


def _carrier(w: World, x: str, y: str) -> str:
    a, b = w.people[x], w.people[y]
    if a.gestates == b.gestates:
        return ""
    return x if a.gestates else y


def eligible(w: World, n: str, other: str, kind: str, item: str = "") -> bool:
    if other not in w.people or not near(w, n, other):
        return False
    p, q = w.people[n], w.people[other]
    if kind == "adopt":
        # The existing guardian and proposed parent must both agree. Older children
        # also have a say when the change becomes effective.
        child = w.people.get(item)
        return bool(
            child
            and child.age < ADULT
            and child.name != w.player
            and near(w, n, item)
            and child.guardian == other
            and p.home in w.economy.homes
            and w.economy.homes[p.home].town == p.town
            and min(p.age, q.age) >= ADULT
            and p.age >= child.age + 14
            and n not in child.parents
            and item != other
            and item not in _ancestry(w, n)
        )
    if min(p.age, q.age) < ADULT:
        return False
    if kind == "partner":
        return not (p.known_partner or q.known_partner or related(w, n, other))
    if kind == "family":
        k = _carrier(w, n, other)
        return bool(
            k
            and p.partner == other
            and q.partner == n
            and not w.people[k].pregnancy
            and w.people[k].age <= 43
            and w.people[k].recover_until <= w.day
            and min(p.health, q.health) >= 55
            and max(p.family_after, q.family_after) <= w.day
        )
    return False


def _home_size(w: World, home: str) -> int:
    return sum(1 for p in w.people.values() if p.home == home and p.alive and not p.away)


def _move(w: World, n: str, home: str, *, cause: int = 0) -> None:
    from . import economy

    p = w.people[n]
    old = p.home
    p.former_home, p.former_town = old, w.economy.homes[old].town if old in w.economy.homes else p.town
    p.household_since = w.day
    p.home = home
    p.seeking_home = ""
    economy.settle(w, n, p.town, home)
    w.society.journeys += 1
    p.formation = _record(
        w, n, "settled", f"{n} moved from {old} to {home} in {p.town}.", causes=[cause, p.formation]
    )


def join(w: World, a: Offer) -> None:
    """Caller validates that this exact proposal was heard and accepted."""
    n, k = a.actor, a.target
    p, q = w.people[n], w.people[k]
    if a.kind == "partner":
        source = _record(
            w,
            n,
            "partnership",
            f"{n} and {k} became partners.",
            k,
            causes=[a.event, a.accepted, p.formation, q.formation],
            urgent=True,
        )
        for person, peer in ((p, k), (q, n)):
            person.partner = peer
            person.formation = person.union = source
            person.widowed = ""
            b = bond(person, peer)
            b.trust = min(100, b.trust + 10)
            b.affection = min(100, b.affection + 14)
        w.society.unions += 1
    elif a.kind == "family":
        gestating = _carrier(w, n, k)
        peer = k if gestating == n else n
        carrier = w.people[gestating]
        source = _record(
            w,
            gestating,
            "expecting",
            f"{gestating} and {peer} are expecting a child.",
            peer,
            causes=[a.event, a.accepted, p.union],
            urgent=True,
        )
        carrier.pregnancy = Pregnancy(due=w.day + 280, other=peer, event=source)
        p.family_after = q.family_after = w.day + 840
    else:
        child = w.people[a.item]
        if child.age >= 8 and (
            n in child.bonds and child.bonds[n].trust < 0 or child.reputation.get(n, 0) < -10
        ):
            _record(
                w,
                child.name,
                "declined guardianship",
                f"{child.name} would not change homes.",
                n,
                causes=[a.accepted],
            )
            return
        _relate(w, a.item, n)
        child.guardian = n
        if n not in child.raised_by:
            child.raised_by.append(n)
        child.formation = _record(
            w,
            n,
            "adoption",
            f"{n} adopted {a.item} with {k}'s agreement.",
            a.item,
            audience=[n, k, a.item],
            causes=[a.accepted, child.formation],
            urgent=True,
        )
        if child.home != p.home:
            _move(w, a.item, p.home, cause=child.formation)
        w.society.adoptions += 1


def separate(w: World, n: str, k: str) -> None:
    p = w.people[n]
    if not k or p.partner != k:
        raise Invalid("No such partner")
    q = w.people[k]
    source = _record(
        w, n, "separation", f"{n} ended the partnership with {k}.", k, causes=[p.union], urgent=True
    )
    for person, peer in ((p, k), (q, n)):
        person.partner = ""
        person.formation = source
        person.union = 0
        person.court_after = w.day + 180
        b = bond(person, peer)
        b.affection = max(-100, b.affection - 30)
        b.resentment = min(100, b.resentment + 8)
    w.society.separations += 1


def _child_name(w: World) -> str:
    start = draw(w, "given name", len(NAMES) * len(ENDINGS)) - 1
    existing = {n.casefold() for n in w.people}
    while True:
        base = NAMES[start % len(NAMES)] + ENDINGS[(start // len(NAMES)) % len(ENDINGS)]
        if base.casefold() not in existing:
            return base
        if start >= len(NAMES) * len(ENDINGS):
            base += (
                " "
                + ("the Younger " * (start // (len(NAMES) * len(ENDINGS)) - 1))
                + NAMES[start % len(NAMES)]
                + ENDINGS[(start // len(NAMES)) % len(ENDINGS)]
            )
            if base.casefold() not in existing:
                return base
        start += 1


def _birth(w: World, n: str, pregnancy: Pregnancy) -> None:
    from ..domain.state import Person
    from . import economy

    p, q = w.people[n], w.people[pregnancy.other]
    name = _child_name(w)

    def inherited(a: int, b: int) -> int:
        return max(5, min(100, (a + b) // 2 + draw(w, "inheritance", 51) - 26))

    traits = {k: inherited(v, q.traits.get(k, 50)) for k, v in sorted(p.traits.items())}
    talents = {k: inherited(p.aptitude.get(k, 50), q.aptitude.get(k, 50)) for k in TRADES}
    faculties = Aptitude.model_validate(
        {
            k: inherited(v, q.development.faculties.model_dump()[k])
            for k, v in p.development.faculties.model_dump().items()
        }
    )
    child = Person(
        development=development.Development(faculties=faculties),
        name=name,
        town=p.town,
        site=p.site,
        home=p.home,
        work="student",
        age=0,
        born=w.day,
        guardian=n,
        raised_by=[n],
        coins=0,
        inventory={},
        skills={},
        health=100,
        labor=0,
        traits=traits,
        aptitude=talents,
        gestates=draw(w, "gestation", 2) == 1,
        generation=1 + max(p.generation, q.generation),
        lineage=list(dict.fromkeys([n, q.name, *p.parents, *q.parents])),
        voice="young",
        pastime=p.pastime if draw(w, "pastime", 2) == 1 else q.pastime,
        goal="learn about home",
        customs=dict.fromkeys(p.customs, 50),
        household_since=w.day,
    )
    child = w.admit(child)
    _relate(w, name, n)
    _relate(w, name, q.name, present=near(w, n, q.name))
    p.pregnancy = None
    p.recover_until = w.day + 56
    p.labor = 0
    economy.settle(w, name, p.town, p.home)
    audience = [name, n]
    if near(w, n, q.name):
        audience.append(q.name)
    child.origin = child.formation = _record(
        w,
        n,
        "birth",
        f"{n} gave birth to {name} in {p.town}.",
        name,
        audience=audience,
        causes=[pregnancy.event, p.origin, q.origin],
        urgent=True,
    )
    if q.alive and q.name not in audience:
        _notify(w, name, [q.name], child.origin, "birth", f"{name} was born in {p.town}.")
    w.society.births += 1


def _kin(w: World, n: str) -> list[str]:
    p = w.people[n]
    # Birth order, then name, breaks ties for equally near kin.
    siblings = sorted(
        {k for m in p.parents for k in w.people[m].children}, key=lambda k: (w.people[k].born, k)
    )
    return list(
        dict.fromkeys(
            k
            for k in [p.partner, *p.children, *p.parents, *siblings]
            if k and k != n and w.people[k].alive
        )
    )


def bequeath(w: World, n: str, k: str) -> None:
    p = w.people[n]
    if k not in w.people or p.age < ADULT or not near(w, n, k):
        raise Invalid("Name a living local heir in person")
    p.will = k
    p.bequest = _record(
        w, n, "will", f"{n} named {k} to inherit after debts.", k, causes=[p.bequest, p.estate_source]
    )


def _reachable(w: World, n: str, names: list[str]) -> list[str]:
    if w.people[n].away or n in w.travel:
        return []
    return [
        k
        for k in names
        if w.people[k].alive
        and not w.people[k].away
        and k not in w.travel
        and w.people[k].town == w.people[n].town
    ]


def _notify(w: World, n: str, names: list[str], source: int, kind: str, text: str) -> None:
    local = _reachable(w, n, names)
    for k in names:
        if k not in local:
            w.society.notices.append(
                Notice(
                    recipient=k,
                    subject=n,
                    source=source,
                    due=(w.day + 1) * DAY,
                    town=w.people[n].town,
                    posted=w.at,
                    kind=kind,
                    text=text,
                )
            )


def _estate(w: World, n: str, source: int, kin: list[str]) -> None:
    from . import economy
    from .custody import deposit

    p = w.people[n]
    site = w.services[p.town]["crossing"] if n in w.travel else p.site
    claimants = kin.copy()
    if p.will and w.people[p.will].alive:
        claimants.insert(0, p.will)
        claimants = list(dict.fromkeys(claimants))
    if not claimants:
        claimants = sorted(
            x for x, r in w.people.items() if r.home == p.home and r.alive and r.age >= ADULT
        )
    heir = claimants[0] if claimants else ""
    paid = debt = 0
    for creditor, due in sorted(p.debts.items()):
        repaid = min(p.coins, due)
        if repaid:
            economy.transfer(w, n, deposit(w, p.town, creditor, source, site), "coins", repaid)
            paid += repaid
        if due > repaid and heir and creditor != heir:
            debts = w.people[heir].debts
            debts[creditor] = debts.get(creditor, 0) + due - repaid
            debt += due - repaid
    for ledger in (w.economy.loan_due, w.economy.loan_source, w.economy.defaulted):
        own = ledger.pop(n, {})
        for creditor, term in own.items():
            if heir and creditor in w.people[heir].debts:
                schedule = ledger.setdefault(heir, {})
                schedule[creditor] = min(term, schedule.get(creditor, term))
        for debtor, schedule in ledger.items():
            if n in schedule:
                term = schedule.pop(n)
                if heir and debtor != heir:
                    schedule[heir] = min(term, schedule.get(heir, term))
    p.debts.clear()
    for x, q in w.people.items():
        if amount := q.debts.pop(n, 0):
            if heir and x != heir:
                q.debts[heir] = q.debts.get(heir, 0) + amount
    coin = p.coins
    possessed = (
        coin
        or any(p.inventory.values())
        or any(piece.holder == n for piece in w.workshop.pieces.values())
    )
    destination = deposit(w, p.town, heir, source, site) if heir and possessed else heir
    if coin:
        economy.transfer(w, n, destination or p.town, "coins", coin)
    for item, units in sorted(p.inventory.items()):
        if units:
            economy.transfer(w, n, destination or p.town + " market", item, units)
    economy.inherit(w, n, heir)
    w.society.estates[n] = heir
    result = f"{heir or p.town} succeeded to {n}'s estate with {coin} coins and {debt} unpaid debt after paying {paid}."
    if heir != destination:
        result += f" Possessions await collection at {site} in {p.town}."
    event = _record(
        w,
        n,
        "inheritance",
        result,
        audience=[n, *_reachable(w, n, claimants)],
        causes=[source, p.bequest, p.estate_source, p.formation],
        urgent=bool(heir and heir == w.player),
    )
    for piece in w.workshop.pieces.values():
        if piece.owner == n:
            piece.owner = heir or p.town
            piece.source = event
        if piece.holder == n:
            piece.holder = destination or p.town + " market"
            piece.source = event
    _notify(w, n, claimants, event, "inheritance", result)
    for depot in w.society.deposits.values():
        if depot.owner == n:
            depot.owner = heir or depot.town
            depot.source = event
        elif depot.source == source:
            depot.source = event
    if heir and heir == destination:
        w.people[heir].formation = w.people[heir].estate_source = event
    w.society.probate[n] = Estate(
        event=event, heir=heir, at=w.day, claimants=claimants, debt=debt, coin=coin
    )


def contest(w: World, n: str, k: str) -> None:
    e = w.society.probate.get(k)
    if (
        not e
        or n == e.heir
        or n not in e.claimants
        or w.day > e.at + 30
        or e.contested_by
        or not near(w, n, e.heir)
    ):
        raise Invalid("No outstanding competing claim here")
    if not w.people[n].labor or n in w.tasks or n in w.civic.imprisoned:
        raise Invalid("Time to file the claim is required.")
    w.people[n].labor -= 1
    e.contested_by = n
    e.ruling = "held"
    e.event = _record(
        w,
        n,
        "contested estate",
        f"{n} challenged {e.heir} over {k}'s estate. Their claim will be heard in three days.",
        e.heir,
        causes=[e.event],
        urgent=True,
    )
    e.review = w.day + 3


def _probate(w: World, k: str, e: Estate) -> None:
    from . import economy

    n = e.contested_by
    p, q = w.people[n], w.people[e.heir]
    # A written will outranks a collateral claim. A dependent can still claim maintenance.
    dependent = n in w.people[k].children and p.age < ADULT
    adjustment = (
        min(q.coins, e.coin // max(2, len(e.claimants)))
        if (p.alive and q.alive and (not w.people[k].will or dependent))
        else 0
    )
    if adjustment:
        economy.transfer(w, e.heir, n, "coins", adjustment)
    e.ruling = "adjusted" if adjustment else "upheld"
    e.resolved = _record(
        w,
        n,
        "estate ruling",
        f"The claim on {k}'s estate was {e.ruling}. {n} received {adjustment} coins.",
        e.heir,
        causes=[e.event],
        urgent=True,
    )
    if adjustment:
        p.estate_source = e.resolved


def _guardian(w: World, n: str) -> None:
    p = w.people[n]

    def willing(k: str) -> int:
        r = w.people[k]
        if (
            k == w.player
            or r.age < ADULT
            or not near(w, n, k)
            or k in w.civic.imprisoned
            or r.home not in w.economy.homes
            or w.economy.homes[r.home].town != p.town
        ):
            return 0
        return (
            100 * (k in p.parents)
            + 30 * (r.home == p.home)
            + r.traits.get("empathy", 50)
            + r.customs.get("care", 50)
            - sum(15 for x in r.children if w.people[x].age < ADULT)
        )

    candidates = sorted(k for k in w.people if k != n)
    guardian = max(candidates, key=willing, default="")
    former = p.guardian
    p.guardian = guardian if guardian and willing(guardian) >= 85 else ""
    if p.guardian:
        if p.guardian not in p.raised_by:
            p.raised_by.append(p.guardian)
        text = f"{p.guardian} took responsibility for {n}."
        p.formation = _record(w, n, "guardian", text, p.guardian, causes=[p.formation], urgent=True)
        if n != w.player and (home := w.people[p.guardian].home) != p.home:
            _move(w, n, home, cause=p.formation)
    elif former:
        p.formation = _record(
            w, n, "unaccompanied", f"{n} has no guardian here.", causes=[p.formation], urgent=True
        )


def death(w: World, n: str, reason: str, *, cause: int = 0) -> None:
    from .politics import succession

    p = w.people[n]
    if p.died >= 0:
        return
    p.died = w.day
    p.alive = False
    p.health = p.labor = 0
    p.pregnancy = None
    p.return_at = 0
    w.society.lodging.pop(n, None)
    from .occupation import stop

    # End every claim on an estate before physically distributing it.
    for agenda in (w.tasks, w.suspended):
        for worker, t in list(agenda.items()):
            if worker not in agenda or t.verb == "attend":
                continue
            if n in t.roles and t.roles[n].optional:
                if agenda is w.tasks and n in t.participants:
                    stop(w, n, reason=f"{n} died before the handoff.", source=cause)
                t.roles[n].state = "missed"
                continue
            if worker == n or n in t.roles or n in t.holds or t.batch and n in t.batch.supplies():
                stop(
                    w,
                    worker,
                    paused=agenda is w.suspended,
                    reason=f"The death of {n} ended the work.",
                    source=cause,
                )
    w.orders = [o for o in w.orders if o.actor != n]
    kin = _kin(w, n)
    recipients = [n, *_reachable(w, n, kin)]
    event = w.emit(
        n,
        "death",
        f"{n} died of {reason}.",
        audience=recipients,
        public=not p.away and n not in w.travel,
        causes=[
            cause,
            p.danger_event,
            p.illness_source,
            w.economy.danger.get(n, 0),
            w.economy.dehydrated.get(n, 0),
            w.economy.injury.get(n, 0),
            p.origin,
            p.formation,
        ],
        urgent=True,
    )
    _notify(w, n, kin, event, "death", f"{n} died of {reason}.")
    for k in recipients[1:]:
        q = w.people[k]
        if k != w.player:
            development.interpret(
                q, event, w.at, "bereavement", -1, "bereaved", f"I learned that {n} died.", lasting=True
            )
        q.grief = max(60, q.grief)
        remember(q, w.at, event, "death", f"{n} died of {reason}.", n, milestone=True)
    if p.partner:
        q = w.people[p.partner]
        q.partner = ""
        q.union = 0
        q.court_after = w.day + 180
        q.widowed = n
        p.partner = ""
        p.union = 0
    from .projects import settle

    for bid in w.society.offers:
        if n in (bid.actor, bid.target):
            settle(w, bid)
    from .staffing import release

    release(w, n)
    from .carriage import leave as leave_load

    leave_load(w, n, event)
    _estate(w, n, event, kin)
    if n in w.travel:
        from .passage import close

        close(w, n, loss=event)
    w.suspended.pop(n, None)
    if w.society.inn_register.get(p.town) == n:
        del w.society.inn_register[p.town]
    for k, r in w.people.items():
        if not r.alive:
            continue
        if r.guardian == n:
            _guardian(w, k)
        if r.apprentice == n:
            r.apprentice = r.study = ""
            r.tutor_event = 0
    for offer in list(w.society.offers):
        if n in (offer.actor, offer.target):
            w.society.offers.remove(offer)
            w.emit(
                n,
                "void agreement",
                f"{n}'s {offer.kind} arrangement ended on death.",
                audience=[offer.actor, offer.target],
                causes=[event, offer.event, offer.accepted],
            )
    succession(w, n, event)


def patient(w: World, t: Task, *, starting: bool = False) -> None:
    """Verify the purpose and both roles before occupying another person's time."""
    from .production import can_work

    n, k = t.actor, t.target
    if k not in w.people or not near(w, n, k) or k in w.civic.imprisoned:
        raise Invalid("The patient must be here.")
    if k in w.tasks:
        raise Invalid("The patient is occupied.")
    if k == w.player and not w.routines and (starting or w.suspended.get(n) is t):
        raise Invalid("The patient must agree to care first.")
    p, q = w.people[n], w.people[k]
    if not can_work(w, n) or p.labor < t.units - t.charged:
        raise Invalid("Set aside enough time for care.")
    if q.care_day == w.day:
        raise Invalid("Care was provided already today.")
    if t.verb == "supervise":
        if q.age >= ADULT or n != q.guardian and (n not in q.parents or not q.home or q.home != p.home):
            raise Invalid("Only a guardian or resident parent can take over supervision.")
    elif (
        t.verb != "care"
        or t.units != 1
        or q.age < 65
        and not q.frail
        and q.sick_until <= w.day
        and q.health >= 95
        and q.recover_until <= w.day
        and q.danger_since < 0
    ):
        raise Invalid("Nursing requires a patient in need and one hour of care.")
    b = q.bonds.get(n)
    if q.age >= ADULT and b and b.resentment > b.trust + 25:
        raise Invalid("The patient refused this caregiver.")


def care(w: World, t: Task) -> None:
    """Apply a completed, jointly attended appointment."""
    from .social import react

    patient(w, t)
    n, k, hours, charged = t.actor, t.target, t.units, t.charged
    supervision = t.verb == "supervise"
    p, q = w.people[n], w.people[k]
    p.labor -= hours - charged
    q.care_day = w.day
    if supervision:
        q.care_hours = hours
        q.care_root = w.emit(
            n,
            "dependent care",
            f"{n} spent {hours} {'hour' if hours == 1 else 'hours'} looking after {k}.",
            audience=[n, k],
            causes=[q.care_root, q.origin, p.formation],
            changes={"hours": -hours},
        )
        _by_example(w, k, n)
        return
    q.care_hours = hours
    before = q.health
    q.health = min(
        max(before, 100 - w.economy.impairment.get(k, 0)),
        q.health + 2 + int(p.work in {"healer", "physician"}),
    )
    if q.sick_until > w.day:
        q.sick_until -= 1
    event = w.emit(
        n,
        "care",
        f"{n} spent an hour caring for {k}.",
        audience=[n, k],
        changes={"health": q.health - before, "hours": -1},
        causes=[q.danger_event, q.illness_source, q.care_root, q.origin, p.formation],
    )
    q.care_root = event
    react(w, k, n, "care", event)
    actor = bond(p, k)
    actor.obligation = max(0, actor.obligation - 1)
    if q.age < ADULT:
        q.customs["care"] = min(100, q.customs.get("care", 50) + 2)


def _can_supervise(w: World, n: str, hours: int) -> bool:
    from .production import can_work

    return n != w.player and can_work(w, n) and n not in w.suspended and w.people[n].labor >= hours


def _dependent(w: World, n: str, age_days: int, *, submit: Submit) -> None:

    p = w.people[n]
    if (
        not p.guardian
        or p.care_day == w.day
        or n in w.tasks
        or n == w.player
        and not w.routines
        or n in w.civic.imprisoned
        or n in w.travel
        or not p.alive
        or p.away
        or p.age >= ADULT
    ):
        return
    burden = 2 if p.age < 2 else int(p.age < 6 or p.age < 12 and age_days % 3 == 0)
    if not burden:
        if age_days % 91 == 0 and p.care_root and near(w, n, p.guardian):
            _by_example(w, n, p.guardian)
        return
    if f"care:{n}" in w.economy.occupied:
        return
    for k in dict.fromkeys([p.guardian, *p.parents]):
        q = w.people[k]
        if not near(w, n, k) or (k != p.guardian and q.home != p.home):
            continue
        reserve = int(bool(q.thirst or p.thirst) and not w.economy.jar.get(k, 0))
        spent = min(burden, max(0, q.labor - reserve))
        if not spent or not _can_supervise(w, k, spent):
            continue
        source = w.emit(
            k,
            "childcare plan",
            f"{k} set aside time for {n}.",
            audience=[],
            causes=[p.care_root, p.origin, q.formation],
            choice="look after",
            changes={"hours": spent, "needed": burden},
        )
        submit(w, Task(actor=k, verb="supervise", target=n, units=spent, cause=source))
        return
    if w.at % DAY < H * 14 and (p.guardian == w.player or p.age < 2 and w.day > p.care_day + 1):
        w.emit(
            n,
            "care needed",
            f"{n} still needs someone to look after them today.",
            audience=[n, *[k for k in dict.fromkeys([p.guardian, *p.parents]) if near(w, n, k)]],
            urgent=True,
            causes=[p.care_root, p.origin],
            until=(w.day + 1) * DAY,
        )


def _by_example(w: World, n: str, k: str) -> None:
    p, r = w.people[n], w.people[k]
    age_days = w.day - p.born
    if age_days % 91 == 0 and p.age >= 2 and p.customs and n != w.player:
        # Learned expectations move toward a particular caregiver's example.
        field = sorted(p.customs)[(age_days // 91) % len(p.customs)]
        value = p.customs[field]
        example = r.customs.get(field, 50)
        adjustment = max(-4, min(4, example - value))
        if adjustment:
            p.customs[field] += adjustment
            p.formation = _record(
                w,
                n,
                "custom",
                f"{n} learned about {field} from {k}.",
                k,
                causes=[r.formation, p.care_root, p.formation],
            )


def _adult(w: World, n: str) -> bool:
    return (
        n in w.people
        and w.people[n].alive
        and not w.people[n].away
        and w.people[n].age >= ADULT
        and n not in w.travel
        and n not in w.civic.imprisoned
        and w.people[n].health > 15
        and w.people[n].labor > 0
        and n not in w.tasks
    )


def hosts(w: World, n: str) -> list[str]:
    """Contacts, kin and the posted innkeepers are possible correspondents."""
    p = w.people[n]
    return sorted(
        (
            k
            for k in dict.fromkeys(
                [
                    *p.parents,
                    p.partner,
                    *p.children,
                    *p.bonds,
                    *p.contacts,
                    *w.society.inn_register.values(),
                ]
            )
            if k
            and k != n
            and w.people[k].home != p.home
            and w.people[k].age >= ADULT
            and p.reputation.get(k, 0) >= -10
        ),
        key=lambda k: (
            w.people[k].town == p.town,
            k not in p.contacts and k not in p.bonds,
            -p.reputation.get(k, 0),
            k,
        ),
    )


def _has_room(w: World, h: Lodging, size: int = 1) -> bool:
    p = w.people[h.host]
    home = w.economy.homes.get(h.home)
    return bool(
        home
        and p.alive
        and not p.away
        and h.host not in w.travel
        and h.host not in w.civic.imprisoned
        and p.town == h.town == home.town
        and h.host in {home.owner, home.delegate}
        and (p.home == h.home or p.former_home == h.home)
        and (not (roof := w.economy.assets.get(h.home + " roof")) or roof.condition > 0)
        and _home_size(w, h.home) + size <= home.capacity
    )


def _accepts(w: World, k: str, n: str) -> bool:
    q = w.people[k]
    b = q.bonds.get(n)
    regard = q.reputation.get(n, 0) + (b.trust - b.resentment if b else 0)
    concern = q.traits.get("empathy", 50) + q.customs.get("care", 50) // 3
    kinship = 20 if related(w, k, n) or q.partner == n else 0
    from .provision import requirement

    pressure = q.thirst * 12 + q.hunger * 6 + max(0, requirement(w, k) - q.inventory.get("food", 0)) * 4
    return bool(_adult(w, k) and k != w.player and regard + concern + kinship >= 60 + pressure)


def _decide_lodging(w: World, n: str, h: Lodging, grant: bool) -> None:
    k = h.host
    requester = h.guardian or n
    local = near(w, requester, k)
    reserved = {
        guest
        for guest, other in w.society.lodging.items()
        if other is not h
        and other.home == h.home
        and other.consent
        and not other.declined
        and other.expires > w.day
    }
    for guest in list(reserved):
        reserved.update(w.society.lodging[guest].companions)
    size = 1 + len(h.companions) + len(reserved)
    capacity = _has_room(w, h, size)
    allowed = grant and capacity and _adult(w, k)
    h.consent = w.emit(
        k,
        "lodging offer" if allowed else "lodging refused" if capacity else "lodging unavailable",
        f"{k} offers {n} a place at {h.home}."
        if allowed
        else (
            f"{k} declined to host {n}."
            if capacity
            else f"{k} has no available place at {h.home} for {n}."
        ),
        audience=[k, requester] if local else [k],
        causes=[h.source],
        urgent=True,
    )
    h.declined = not allowed
    h.obstacle = (
        "declined" if capacity and not allowed else "" if allowed else "could not offer a place"
    )
    h.due = 0 if local else w.day + 1
    if local and h.declined:
        _close_lodging(w, n, h)


def _close_lodging(w: World, n: str, h: Lodging) -> None:
    w.society.lodging.pop(n, None)
    p = w.people[h.guardian or n]
    p.next_move = w.day + (1 if h.declined or not h.moving else 5)
    if not h.moving:
        p.lodging_retry[h.host] = w.day + (7 if h.obstacle == "declined" else 2)
        p.lodging_evidence[h.host] = h.consent if not h.due and h.consent else h.source
    p.about_move = h.consent if not h.due and h.consent else h.source
    if p.focus:
        p.focus.next_review = w.day


def _request(w: World, n: str, k: str, guardian: str = "") -> bool:
    asker = guardian or n
    if not _adult(w, asker) or not k or k not in w.people or k in {asker, n} or n in w.society.lodging:
        raise Invalid("Ask one host at a time.")
    q = w.people[k]
    p = w.people[asker]
    if q.home == p.home or (not near(w, asker, k) and k not in hosts(w, asker)):
        raise Invalid("Ask a nearby adult or write to a known correspondent.")
    if not q.alive or q.away or q.age < ADULT or k in w.travel:
        raise Invalid("A living adult must be available to consider the request.")
    if guardian and (
        n not in w.people
        or w.people[n].guardian != guardian
        or not near(w, n, guardian)
        or n == w.player
        or not (related(w, k, n) or related(w, k, guardian))
    ):
        raise Invalid("Only a guardian can arrange care with kin for a dependent here.")
    if p.town != q.town and w.blocked.get("road", 0) > w.day:
        raise Invalid("No open route to send the request.")
    return not near(w, asker, k)


def _ask_bed(w: World, n: str, k: str, guardian: str = "", source: int = 0) -> None:
    remote = _request(w, n, k, guardian)
    asker = guardian or n
    q = w.people[k]
    p = w.people[asker]
    src = w.emit(
        asker,
        "lodging request",
        f"{asker} asks {k} about shelter for {n}."
        + (" The route notice lists the innkeeper." if k in w.society.inn_register.values() else ""),
        audience=[asker] if remote else [asker, k],
        causes=[source, p.about_move, p.formation, w.economy.injury.get(asker, 0)],
        urgent=True,
    )
    p.labor -= 1
    children = (
        []
        if guardian
        else [r.name for r in w.people.values() if r.alive and r.guardian == n and near(w, n, r.name)]
    )
    h = Lodging(
        host=k,
        home=q.home,
        town=q.town,
        source=src,
        guardian=guardian,
        companions=children,
        expires=w.day + 7,
        due=w.day + 1 if remote else 0,
    )
    w.society.lodging[n] = h
    if not remote and k != w.player:
        if not _adult(w, k):
            h.due = w.day + 1
        else:
            _decide_lodging(w, n, h, _accepts(w, k, asker))


def _deliver_lodging(w: World) -> None:
    for n, h in list(w.society.lodging.items()):
        k = h.host
        actor = h.guardian or n
        if h.moving:
            continue
        if w.day >= h.expires or not w.people[actor].alive or not w.people[n].alive:
            w.emit(
                actor,
                "lodging lapsed",
                f"The request for {n}'s accommodation has lapsed.",
                causes=[h.source, h.consent],
            )
            _close_lodging(w, n, h)
            continue
        if (
            not h.due
            or w.day < h.due
            or (w.people[actor].town != h.town and w.blocked.get("road", 0) > w.day)
        ):
            continue
        recipient = actor if h.consent else k
        if not h.consent and k != w.player and not _adult(w, k):
            continue
        if not w.people[recipient].alive or w.people[recipient].away or recipient in w.travel:
            continue
        h.due = 0
        if h.consent:
            reply = h.obstacle if h.declined else "offered a bed"
            h.consent = w.emit(
                actor,
                "lodging reply",
                f"Word arrived that {k} {reply} for {n}.",
                causes=[h.consent],
                urgent=True,
            )
            if h.declined:
                _close_lodging(w, n, h)
        else:
            h.source = w.emit(
                k,
                "lodging request",
                f"A letter from {actor} requests a bed for {n}.",
                causes=[h.source],
                urgent=True,
            )
            if k != w.player:
                _decide_lodging(w, n, h, _accepts(w, k, actor))


def _place(w: World, n: str, h: Lodging) -> None:
    if not h.moving:
        return
    p = w.people[n]
    _close_lodging(w, n, h)
    p.seeking_home = ""
    if p.town != h.town or not _has_room(w, h):
        w.emit(
            n,
            "lodging unavailable",
            f"{n} could not reach the agreed bed at {h.home}.",
            causes=[h.consent],
            urgent=True,
        )
        return
    if h.guardian:
        p.guardian = h.host
        if h.host not in p.raised_by:
            p.raised_by.append(h.host)
    _move(w, n, h.home, cause=h.consent)


def arrive(w: World, n: str) -> None:
    if n in w.society.lodging:
        _place(w, n, w.society.lodging[n])


def _party(w: World, n: str, h: Lodging, companion: str = "") -> tuple[list[str], list[str], bool]:
    """Validate the whole party before anyone changes home or leaves town."""
    leader = h.guardian or n
    origin = w.people[leader].town
    remote = origin != h.town
    if not _adult(w, leader) or not h.consent or h.declined or h.due or h.expires <= w.day:
        raise Invalid("First obtain a current invitation.")
    from .passage import packed

    if remote and w.blocked.get("road", 0) > w.day:
        raise Invalid("The road is closed.")
    if companion:
        other = w.society.lodging.get(companion)
        if (
            not other
            or other.host != h.host
            or other.due
            or other.declined
            or not other.consent
            or other.expires <= w.day
            or other.guardian
            or not near(w, n, companion)
            or not _accepts(w, companion, n)
        ):
            raise Invalid("Your companion needs an invitation and must agree to leave with you.")
    for child in h.companions:
        if child in w.society.lodging or w.people[child].guardian != n or w.people[child].age >= ADULT:
            raise Invalid("Resolve the changed arrangements for dependents first.")
    guests = [n, *([companion] if companion else []), *h.companions]
    if h.host != n and not _has_room(w, h, len(guests)):
        raise Invalid("The host cannot accommodate the party.")
    party = list(dict.fromkeys([leader, *guests]))
    for k in party:
        if k != leader and (
            not near(w, leader, k) or k in w.civic.imprisoned or k == w.player or k in w.tasks
        ):
            raise Invalid("A party member is unavailable.")
        if remote and not packed(w, k):
            raise Invalid("Each traveler needs a meal and can carry at most twelve units.")
        if (remote or not h.guardian) and any(
            q.alive and q.guardian == k and q.name not in guests for q in w.people.values()
        ):
            raise Invalid("Arrange accommodation for remaining dependents first.")
    return party, guests, remote


def _depart(w: World, n: str, h: Lodging, companion: str = "", *, submit: Submit) -> None:
    party, guests, remote = _party(w, n, h, companion)
    if remote:
        from .passage import check

        for traveler in party:
            check(w, traveler, h.town)
    leader = h.guardian or n
    for k in party:
        guest = w.people[k]
        if k in guests:
            bed = w.society.lodging.setdefault(k, h.model_copy(deep=True))
            bed.moving = True
            guest.seeking_home = h.town
        if k == leader:
            guest.labor -= 1
        if remote:
            submit(
                w,
                Task(actor=k, verb="travel", item=h.town, agreement=h.consent if len(party) > 1 else 0),
            )
        else:
            arrive(w, k)
    w.emit(
        leader,
        "migration",
        f"{', '.join(party)} {'set out for' if remote else 'found lodging in'} {h.town}.",
        audience=party,
        causes=[h.consent, w.serial],
        changes={"travelers": len(party)},
    )


MOVES = {"relocate", "shelter", "send", "evacuate", "migrate", "leave", "return"}


def preparation(w: World, t: Task, *, starting: bool = False) -> int:
    """Bind the people, right to a bed and stores for the exact move proposed."""
    n, verb = t.actor, t.verb
    p = w.people[n]
    member = t.item if verb == "send" else n
    bed = w.society.lodging.get(member)
    escort = t.target if verb == "evacuate" else ""
    party = [n]
    supplies: dict[str, dict[str, int]] = {}
    consent = 0
    destination = ""
    if verb in {"shelter", "send", "evacuate", "relocate"}:
        if verb == "shelter" or (not bed and not escort):
            _request(w, member, t.target, n if member != n else "")
            destination = w.people[t.target].home
        else:
            if not bed or (not escort and bed.host != t.target) or (bed.guardian or member) != n:
                raise Invalid("Check the host's acceptance and the travel party.")
            party, _, remote = _party(w, member, bed, escort)
            consent = bed.consent
            destination = bed.home
            if remote:
                supplies = {person: {"food": 1} for person in party}
    elif verb == "leave":
        if w.blocked.get("outside", 0) > w.day or not 1 <= t.units <= YEAR:
            raise Invalid("Choose an open route and up to one year away.")
        supplies[n] = {"food": 1}
    elif verb == "migrate":
        destination = t.item or n + "'s lodging in " + p.town
        if not t.item and destination not in w.economy.homes:
            supplies[n] = {"coins": 4}
    elif verb == "return" and p.away:
        if w.blocked.get("outside", 0) > w.day:
            raise Invalid("No open way back")
        consent = p.formation
        destination = w.services[p.town]["landing"]
    elif verb == "return" and not p.away:
        destination = p.former_home
        if destination in w.economy.homes and w.economy.homes[destination].town != p.town:
            supplies[n] = {"food": 1}
    if starting:
        t.effort = int(not p.away)
        t.proof = destination
        t.agreement = consent
        for k in party[1:]:
            t.involve(k, working=k == escort)
        t.holds = supplies
    elif (t.proof, t.agreement, t.participants, t.holds) != (destination, consent, party[1:], supplies):
        raise Invalid("The destination, party, supplies or permission changed.")
    if verb == "return" and p.away and w.at < p.return_at:
        return min(H, p.return_at - w.at)
    return H


def relocate(w: World, n: str, host: str, source: int = 0, *, submit: Submit) -> None:
    h = w.society.lodging.get(n)
    if h is None:
        _ask_bed(w, n, host, source=source)
        return
    if h.host != host or h.guardian:
        raise Invalid("Name the host who offered you a bed.")
    _depart(w, n, h, submit=submit)


def lodging(w: World, n: str, verb: str, item: str, target: str, *, submit: Submit) -> None:
    if verb == "shelter":
        _ask_bed(w, n, target)
    elif verb == "host":
        h = w.society.lodging.get(target)
        if not h or h.host != n or h.due or h.consent or not _has_room(w, h, 1 + len(h.companions)):
            raise Invalid("There must be room and a pending request from this guest.")
        _decide_lodging(w, target, h, True)
    elif verb == "send":
        h = w.society.lodging.get(item)
        if h is None:
            _ask_bed(w, item, target, n)
        elif h.host == target and h.guardian == n and w.people[item].guardian == n:
            _depart(w, item, h, submit=submit)
        else:
            raise Invalid("No matching agreement with that guardian.")
    elif verb == "evacuate":
        h = w.society.lodging.get(n)
        if not h or not target:
            raise Invalid("Both travelers need invitations.")
        _depart(w, n, h, target, submit=submit)
    else:
        relocate(w, n, target, submit=submit)


def _seek(w: World, n: str, *, submit: Submit) -> None:
    """A change in danger can bring a move forward. Familiar places can still be safer."""
    p = w.people[n]

    if p.next_move > w.day or not _adult(w, n) or n == w.player or n in w.suspended:
        return
    h = w.society.lodging.get(n)
    p.next_move = w.day + 2
    if h:
        if h.consent and not h.due and not h.guardian and not h.declined:
            try:
                submit(w, Task(actor=n, verb="relocate", target=h.host, cause=h.consent))
            except Invalid as exc:
                p.about_move = w.emit(
                    n, "journey delayed", f"{n} could not set out. {exc}", causes=[h.consent]
                )
        return
    candidates = hosts(w, n)
    closed_until = w.blocked.get("road", 0)
    if closed_until > w.day and any(w.people[k].town != p.town for k in candidates):
        if p.route_notice != closed_until:
            p.about_move = w.emit(
                n,
                "route unavailable",
                f"{n} cannot send a lodging request across the closed pass.",
                causes=[p.about_move, p.last_appeal],
            )
            p.route_notice = closed_until
        candidates = [k for k in candidates if w.people[k].town == p.town]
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


def move(w: World, n: str, verb: str, item: str, days: int, *, submit: Submit) -> None:
    p = w.people[n]
    if verb == "return" and not p.away:
        if p.former_home not in w.economy.homes or not _adult(w, n):
            raise Invalid("There is no earlier home you can return to.")
        former = w.economy.homes[p.former_home]
        if former.owner == n or former.delegate == n:
            if p.name in w.society.lodging or _home_size(w, p.former_home) >= former.capacity:
                raise Invalid("No vacant place in that home.")
            src = w.emit(n, "return plan", f"{n} returns to a home they still hold at {p.former_home}.")
            w.society.lodging[n] = Lodging(
                host=n, home=p.former_home, town=former.town, source=src, consent=src, expires=w.day + 7
            )
            try:
                _depart(w, n, w.society.lodging[n], submit=submit)
            except Invalid:
                del w.society.lodging[n]
                raise
        elif former.delegate:
            relocate(w, n, former.delegate, submit=submit)
        else:
            raise Invalid("No one can offer lodging there.")
        return
    if verb == "return":
        if w.blocked.get("outside", 0) > w.day:
            raise Invalid("No open way back")
        p.away = False
        p.return_at = 0
        p.site = w.services[p.town]["landing"]
        p.formation = _record(
            w,
            n,
            "return",
            f"{n} reached {p.site} in {p.town} from outside. Conditions away were unobserved.",
            causes=[p.formation],
        )
        w.society.arrivals += 1
        return
    if not _adult(w, n) or p.danger_since >= 0:
        raise Invalid("Cannot relocate now")
    if verb == "leave":
        if (
            not 1 <= days <= YEAR
            or p.pregnancy
            or w.blocked.get("outside", 0) > w.day
            or any(q.alive and q.guardian == n for q in w.people.values())
        ):
            raise Invalid("Arrange care and an open route before departure")
        from .passage import packed
        from .sources import depart

        if not packed(w, n):
            raise Invalid("Pack a meal and no more than twelve units before leaving.")
        depart(w, n)
        p.labor = 0
        p.away = True
        p.return_at = w.at + days * DAY
        p.formation = _record(
            w,
            n,
            "departure",
            f"{n} left for {days} days outside the region. Conditions beyond the border are unknown.",
            causes=[p.formation],
        )
        w.society.departures += 1
        return
    if any(q.alive and q.guardian == n for q in w.people.values()):
        raise Invalid("Arrange beds for your dependents before changing households.")
    home = item or n + "'s lodging in " + p.town
    existing = w.economy.homes.get(home)
    if (
        home == p.home
        or existing
        and (
            existing.town != p.town
            or _home_size(w, home) >= existing.capacity
            or n not in {existing.owner, existing.delegate}
        )
        or not existing
        and item
    ):
        raise Invalid("No right or room to join that household")
    if not existing:
        from ..domain.accounts import transfer

        transfer(w, n, p.town, "coins", 4)
        p.formation = w.emit(
            n,
            "lodging fee",
            f"{n} rents an empty room in {p.town}.",
            causes=[p.formation],
            changes={"coins": -4},
        )
    p.labor -= 1
    _move(w, n, home, cause=p.formation)


def _migrate(w: World, n: str, *, submit: Submit) -> None:

    p = w.people[n]
    if not _adult(w, n) or n in w.suspended or n in w.society.lodging:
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
            and _home_size(w, q.home) < house.capacity
            and q.name in {house.owner, house.delegate}
            and q.labor > 0
            and q.name not in w.civic.imprisoned
            and q.name not in w.tasks
            and host
            and host.trust >= 10
            and host.resentment < 10
        ):
            invite = _record(
                w,
                q.name,
                "offered lodging",
                f"{q.name} offered {n} a place at {q.home} to share childcare.",
                n,
                causes=[q.formation, host.last],
            )
            w.society.lodging[n] = Lodging(
                host=q.name, home=q.home, town=q.town, source=invite, consent=invite, expires=w.day + 7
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
    from .passage import packed

    if len(w.towns) > 1:
        _seek(w, n, submit=submit)
    elif w.blocked.get("outside", 0) <= w.day and packed(w, n):
        submit(w, Task(actor=n, verb="leave", units=30 + draw(w, "season away", 60), cause=p.formation))


def _illness(w: World, n: str, age_days: int) -> None:
    p = w.people[n]
    if p.danger_since >= 0:
        p.labor = 0
        if w.day < p.danger_since + 4:
            return
        support = int(p.care_day >= p.danger_since)
        check = attempt(
            w,
            "frailty" if p.frail else "illness",
            max(0, p.health // 40),
            (3 if p.age >= 75 else 2) if p.frail else 1,
            ("recovery", "convalescence", "death"),
            support,
            "illness",
        )
        p.danger_event = w.emit(
            n,
            "health crisis",
            f"{n} faced a health crisis. Outcome {check.delta}.",
            causes=[p.danger_event, p.care_root],
            check=check,
            urgent=True,
        )
        if check.result == "setback":
            death(w, n, "old age" if p.frail else "illness")
            return
        p.danger_since = -1
        p.frail = False
        p.health = max(30, p.health)
        p.recover_until = max(p.recover_until, w.day + (21 if check.result == "cost" else 7))
        return
    if p.sick_until > w.day:
        p.labor //= 2
        return
    if age_days % 30 or age_days == 0:
        return
    # Age and circumstances alter incidence. A warning always precedes a lethal check.
    age_risk = min(1000, max(0, p.age - 50) ** 3 // 430)
    illness = 12 + int(w.season == "winter") * 8 + min(20, p.hunger * 3)
    illness += min(60, p.clothing.nights * 4)
    if p.age < 2 and p.care_day < w.day - 1:
        illness += 15
    chance = draw(w, "monthly health", 1000)
    if chance > age_risk + illness:
        return
    p.frail = chance <= age_risk
    p.health = max(1, p.health - (20 if p.frail else 7))
    danger = p.frail or p.health < 27
    p.sick_until = w.day + 6
    p.labor = 0 if danger else p.labor // 2
    text = f"{n} is {'failing with age' if p.frail else 'ill'}."
    if danger:
        text += " Death is possible in four days. Care can help."
    listeners = [k for k, r in w.people.items() if r.home == p.home and (k == n or near(w, n, k))]
    p.illness_source = w.emit(
        n,
        "health warning" if danger else "illness",
        text,
        audience=listeners,
        causes=[p.origin, p.formation, p.clothing.exposed if p.clothing.nights else 0, p.care_root],
        changes={
            "health": p.health,
            "cold nights": p.clothing.nights,
            "health draw": chance,
            "age risk": age_risk,
            "illness risk": illness,
        },
        urgent=danger,
    )
    if danger:
        p.danger_since, p.danger_event = w.day, p.illness_source


def returns(w: World, *, submit: Submit) -> None:
    """A journey agreed at departure ends on its own clock, after any closure."""
    if w.blocked.get("outside", 0) > w.day:
        return
    for n, p in w.people.items():
        if p.return_at and p.away and p.alive and n not in w.tasks and w.at >= p.return_at:
            if n in w.suspended and w.suspended[n].verb == "return":
                from .occupation import stop

                stop(w, n, paused=True, reason="The scheduled passage has arrived.")
            move(w, n, "return", "", 1, submit=submit)


def daily(w: World, ask: Ask = disabled, *, submit: Submit) -> None:
    if w.society.last_kin == w.day:
        return
    w.society.last_kin = w.day
    returns(w, submit=submit)
    _deliver_lodging(w)
    from .correspondence import deliver

    deliver(w)
    from .custody import rounds

    rounds(w, submit=submit)
    for k, estate in w.society.probate.items():
        if estate.ruling == "held" and estate.review <= w.day:
            _probate(w, k, estate)
        elif estate.ruling == "open" and w.day == estate.at + 7 and estate.coin >= 8:
            for claimant in estate.claimants[1:]:
                heir = w.people[claimant]
                if (
                    claimant != w.player
                    and heir.age >= ADULT
                    and _adult(w, claimant)
                    and claimant not in w.suspended
                    and near(w, claimant, estate.heir)
                    and (heir.hunger or heir.debts or heir.reputation.get(estate.heir, 0) < -10)
                    and heir.traits.get("pride", 50) >= 55
                ):
                    submit(w, Task(actor=claimant, verb="contest", target=k, cause=estate.event))
                    break
    for n in sorted(w.people):
        p = w.people[n]
        if not p.alive:
            continue
        age_days = w.day - p.born
        p.age = max(0, age_days // YEAR)
        if p.age >= ADULT and (p.guardian or p.apprentice or age_days == ADULT * YEAR):
            p.guardian = p.apprentice = p.study = ""
            p.tutor_event = 0
            if p.voice == "young":
                p.voice = "outgoing" if p.traits.get("sociability", 50) > 60 else "reserved"
            p.formation = _record(
                w, n, "adulthood", f"{n} came of age as a {p.work}.", causes=[p.formation, p.origin]
            )
        if p.away:
            continue
        if p.grief:
            p.grief = max(0, p.grief - 1)
        if p.recover_until > w.day:
            p.labor //= 2
        if p.pregnancy:
            if p.pregnancy.due <= w.day:
                _birth(w, n, p.pregnancy)
            elif not p.pregnancy.warned and p.pregnancy.due - w.day <= 14:
                p.pregnancy.warned = True
                w.emit(
                    n,
                    "due soon",
                    f"{n} expects to give birth in two weeks.",
                    causes=[p.pregnancy.event],
                    urgent=True,
                )
        _illness(w, n, age_days)
        if not p.alive or n in w.travel or n in w.civic.imprisoned:
            continue
        if p.age < ADULT:
            if not p.guardian and age_days % 30 == 0:
                _guardian(w, n)
            if p.age >= 12 and age_days % 30 == 0:
                from .instruction import consider

                consider(w, n, ask, submit=submit)
        elif (p.thirst >= 2 or p.hunger >= 4 or n in w.society.lodging) and p.labor:
            _seek(w, n, submit=submit)
        elif age_days % 120 == 0 and p.labor:
            _migrate(w, n, submit=submit)
