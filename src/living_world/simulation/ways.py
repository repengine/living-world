"""Authority and physical access are checked separately, before and after the walk."""

from __future__ import annotations

import re
from typing import Literal

from ..domain import Check
from ..domain.presence import enough_effort, present, together
from ..domain.state import H, Invalid, Task, World
from ..domain.ways import Permission, Way, crossing, expressive
from ..mechanics import attempt
from . import freight, parties


def inn(w: World, town: str) -> str:
    keeper = w.society.inn_register.get(town)
    if keeper and (house := w.economy.homes.get(w.people[keeper].home)) and house.town == town:
        return w.people[keeper].home
    return ""


def describe(w: World, n: str) -> list[str]:
    p = w.people[n]
    if not present(w, n, p.town):
        return []
    from .directions import signs

    notes = signs(w, n)
    for label, way in w.ways[p.town].items():
        if label == p.site or (way.origins and p.site not in way.origins):
            continue
        directory = " A directory is posted here." if way.directory else ""
        notes.append(f"{label} · {way.minutes} minutes.{directory} {way.description}".strip())
        if way.closed_until > w.at:
            notes.append(f"The route to {label} is closed.")
        if way.protected:
            notes.append(f"Request passage to {label} from the chair, {w.civic.leaders[p.town]}.")
    for g in w.permits:
        if g.person == n and g.town == p.town and live(w, g):
            notes.append(f"{g.authority} has given you permission to {g.use} {g.subject}.")
    if (house := inn(w, p.town)) and p.site == w.economy.homes[house].site:
        roof = w.economy.assets.get(house + " roof")
        if roof and not roof.condition:
            notes.append(
                f"Rain has come through at {house}. Ask {roof.owner} for permission before patching it."
            )
    return notes


def parse(w: World, text: str) -> Task | None:
    n = w.player
    p = w.people[n]
    text = re.sub(r"^(?:attempt to |try to |attempt )", "", text)
    if dest := crossing(text, w.ways[p.town]):
        route = w.ways[p.town][dest]
        if (
            route.approach
            and route.approach not in text
            and re.search(r"\b(?:bridge|ford|canal|beam|pass|ridge|gate)\b", text)
        ):
            raise Invalid("That is not the approach to this destination.")
        return Task(actor=n, verb="move", item=dest)
    permit = re.fullmatch(
        r"(request|ask for|grant|revoke) (?:a |the )?(?:passage|pass|access) (?:to |into )?(?:the )?([\w -]+?)(?: (?:for|from) ([\w -]+))?",
        text,
    )
    if permit:
        label = next((s for s in w.ways[p.town] if s.casefold() == permit[2]), "")
        if not label or not w.ways[p.town][label].protected:
            raise Invalid("Name a guarded destination.")
        whom = _person(w, permit[3]) if permit[3] else ""
        return Task(
            actor=n, verb=permit[1].replace("ask for", "request") + " passage", item=label, target=whom
        )
    roof = re.fullmatch(
        r"(?:(ask|request permission|grant permission|revoke permission) to )?"
        r"(?:patch|mend|repair|fix) (?:the )?(?:leaking |leaky |damaged )?(?:inn roof|roof (?:of|at) (?:the )?inn)"
        r"(?: (?:using|with) (?:my |a |two )?(board|boards|wood))?(?: for ([\w -]+))?",
        text,
    )
    if roof:
        home = inn(w, p.town)
        if not home:
            raise Invalid("There is no registered inn here.")
        if roof[1]:
            return Task(
                actor=n,
                verb=roof[1].split()[0].replace("ask", "request") + " repairs",
                item=home,
                target=_person(w, roof[3]) if roof[3] else "",
            )
        if roof[3]:
            raise Invalid("Ask the owner to authorize repairs.")
        material = "boards" if roof[2] in {"board", "boards"} else roof[2] or ""
        return Task(actor=n, verb="repair", item=home + " roof", target=material)
    if expressive(text):
        return Task(actor=n, verb="express", item=text)
    return None


def _person(w: World, name: str) -> str:
    other = next((k for k in w.living() if k.casefold() == name), "")
    if not other:
        raise Invalid("Name someone here.")
    return other


def authority(w: World, town: str, use: str, subject: str) -> str:
    if use == "enter":
        return w.civic.leaders.get(town, "")
    home = w.economy.homes.get(subject)
    if not home or home.town != town:
        return ""
    return home.owner


def live(w: World, g: Permission) -> bool:
    return (
        not g.revoked
        and g.expires > w.at
        and w.people[g.authority].alive
        and authority(w, g.town, g.use, g.subject) == g.authority
    )


def authorized(w: World, n: str, use: str, subject: str) -> int:
    town = w.people[n].town
    if authority(w, town, use, subject) == n:
        return 0
    for g in reversed(w.permits):
        if g.town == town and g.person == n and g.subject == subject and g.use == use and live(w, g):
            return g.source
    raise Invalid(f"Get permission to {use} {subject} first.")


def decide(w: World, t: Task) -> None:
    act, _, scope = t.verb.partition(" ")
    use: Literal["enter", "mend"] = "enter" if scope == "passage" else "mend"
    actor = t.actor
    town = w.people[actor].town
    owner = authority(w, town, use, t.item)
    request = act == "request"
    n = actor if request else t.target
    if (
        not owner
        or not freight.present(w, town, owner)
        or not n
        or n not in w.people
        or act != "revoke"
        and not together(w, owner, n)
    ):
        raise Invalid("Both people must be here for permission.")
    if (request and t.target and t.target != owner) or (not request and actor != owner):
        raise Invalid("Only the current authority may grant or revoke permission.")
    if use == "enter" and (t.item not in w.ways[town] or not w.ways[town][t.item].protected):
        raise Invalid("No pass is needed.")
    if use == "mend" and t.item not in w.economy.homes:
        raise Invalid("Name a real building.")
    people = [n, owner]
    cause = t.cause
    if act == "revoke":
        source = authorized(w, n, use, t.item)
        event = w.emit(
            owner,
            "revoked",
            f"{owner} withdrew permission for {n} to {use} {t.item}.",
            audience=people,
            causes=[source],
        )
        for g in w.permits:
            if g.town == town and g.person == n and g.subject == t.item and g.use == use and live(w, g):
                g.revoked = event
        return
    if request:
        cause = w.emit(
            n,
            "permission requested",
            f"{n} asks {owner} for permission to {use} {t.item}.",
            audience=people,
            urgent=owner == w.player,
        )
        if owner == w.player:
            return
        q = w.people[owner]
        bond = q.bonds.get(n)
        risk = w.civic.suspicion.get(owner, {}).get(n, 0)
        willing = (
            not risk
            and q.reputation.get(n, 0) >= 0
            and (not bond or (bond.trust >= 0 and bond.resentment < 10))
        )
        if use == "mend":
            roof = w.economy.assets.get(t.item + " roof")
            willing = willing and bool(roof and roof.condition < roof.original)
        if use == "enter":
            willing = willing and not w.civic.army and w.people[n].age >= 16
        if not willing or owner in w.tasks:
            w.emit(
                owner,
                "permission deferred" if owner in w.tasks else "permission refused",
                f"{owner} is busy." if owner in w.tasks else f"{owner} declined {n}'s request.",
                audience=people,
                causes=[cause],
            )
            return
    due = w.at + 6 * H
    source = w.emit(
        owner,
        "permission",
        f"{owner} gave {n} six hours' permission to {use} {t.item}.",
        until=due,
        audience=people,
        causes=[cause],
    )
    w.permits.append(
        Permission(
            use=use, person=n, authority=owner, town=town, subject=t.item, expires=due, source=source
        )
    )


PERMISSIONS = {a + " " + b for a in ("request", "grant", "revoke") for b in ("passage", "repairs")}


def route(w: World, t: Task, *, starting: bool = False) -> Way:
    n = t.actor
    p = w.people[n]
    way = w.ways[p.town].get(t.item)
    if t.item == p.site:
        raise Invalid("You are already at this destination.")
    if not way or (way.origins and p.site not in way.origins) or (t.origin and t.origin != p.site):
        raise Invalid("No such route from here.")
    if way.closed_until > w.at:
        raise Invalid("The route is closed.")
    if n in w.civic.imprisoned or not present(w, n, p.town):
        raise Invalid("You cannot travel now.")
    if not starting and t.limit != way.minutes:
        raise Invalid("The time needed for that walk has changed.")
    party = parties.current(w, t)
    if party:
        parties.check(w, party)
        if starting:
            for k in party.others:
                t.involve(k, working=False)
        elif party.others != t.participants:
            raise Invalid("The travel party changed.")
    elif t.roles:
        raise Invalid("A walk with someone else needs their agreement.")
    remaining = way.minutes * 60 - t.elapsed
    grants = {}
    for k in [n, *t.participants]:
        if not enough_effort(w.people[k], remaining):
            raise Invalid("Not enough strength for this walk.")
        if way.protected:
            grants[k] = authorized(w, k, "enter", t.item)
    if starting:
        t.origin = p.site
        t.limit = way.minutes
        t.passes = grants
        t.agreement = grants.get(n, 0)
    elif grants != t.passes or t.agreement != grants.get(n, 0):
        raise Invalid("The terms of access changed.")
    return way


def _hazard(w: World, t: Task, way: Way, n: str) -> tuple[Check | None, int, int]:
    p = w.people[n]
    check = None
    loss = 0
    if way.risk and p.site != t.item:
        loss = min(1, p.labor - (p.on_foot + way.minutes * 60 - t.elapsed) // H)
        check = attempt(
            w,
            way.skill,
            p.skills.get(way.skill, 0),
            way.risk,
            (
                f"{n} can cross safely to {t.item}.",
                f"{n} tires on the way to {t.item}."
                if loss
                else f"{n} suffers bruises on the way to {t.item}.",
                f"{n} turns back before reaching {t.item}.",
            ),
            -int(w.weather[p.town] in {"rain", "storm", "frost"} or p.health < 50),
            stream="crossing",
        )
        if check.result != "cost":
            loss = 0
    hurt = int(bool(check and check.result == "cost" and not loss and p.health > 1))
    return check, loss, hurt


def arrive(w: World, t: Task) -> None:
    """Travel together until a setback requires everyone to turn back."""
    way = route(w, t)
    members = [t.actor, *t.participants]
    results: dict[str, tuple[Check | None, int, int]] = {}
    reached = True
    for k in members:
        results[k] = _hazard(w, t, way, k)
        check = results[k][0]
        if check and check.result == "setback":
            reached = False
            break
    if reached:
        for k in members:
            w.people[k].site = t.item
    for k in members:
        check, loss, hurt = results.get(k, (None, 0, 0))
        p = w.people[k]
        p.labor -= loss
        p.health -= hurt
        text = f"{k} reaches the {t.item}." if reached else f"{k} turns back before reaching {t.item}."
        if check and check.result == "cost":
            text += " " + check.delta
        w.emit(
            k,
            "arrived" if reached else "turned back",
            text,
            changes={"hours": -loss, "health": -hurt},
            check=check,
            causes=[t.passes.get(k, 0)],
        )
