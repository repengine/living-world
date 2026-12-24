"""Concurrent confrontation, physical muster and in-person exchanges."""

from __future__ import annotations

from ..domain.accounts import transfer
from ..domain.presence import present, together
from ..domain.state import Expedition, H, Invalid, Stop, Task, World, draw
from ..mechanics import attempt
from . import journeys, parties, passage, relationships
from .mandates import member
from .proposals import Submit


def corps(w: World, town: str, site: str = "") -> list[str]:
    group = []
    for n in w.living():
        p = w.people[n]
        if (
            n != w.player
            and present(w, n, town, site)
            and n not in w.tasks
            and n not in w.suspended
            and not p.thirst
            and p.hunger < 4
            and 18 <= p.age < 65
            and p.health >= 45
            and n not in w.civic.imprisoned
            and (member(w, n, "guard") or p.traits.get("risk", 50) > 65)
            and p.traits.get("loyalty", 50) + w.civic.mandate[town] > 85 + min(50, p.arrears)
        ):
            group.append(n)
    return group


def _release(w: World, a: Expedition) -> None:
    from .occupation import account_time

    for n in a.party + a.defenders:
        if n in w.tasks and w.tasks[n].verb == "confrontation":
            duty = w.tasks.pop(n)
            account_time(w, duty, final=True)


def _occupy(w: World, a: Expedition) -> None:
    """One clock for work and encounters. A participant can only change posture."""
    if a.phase in {"approach", "march"}:
        return
    from .occupation import stop

    for n in a.party + a.defenders:
        if (
            n in a.withdrawn
            or not present(w, n, a.opponent if a.phase == "engaged" else a.town, a.site)
            or n in w.civic.imprisoned
        ):
            continue
        p = w.people[n]
        if n in w.tasks:
            if w.tasks[n].verb == "confrontation":
                w.tasks[n].due = a.due
                continue
            stop(
                w,
                n,
                suspend=n == w.player and n not in w.suspended,
                reason=f"The confrontation interrupts {n}'s work.",
                source=a.cause,
            )
        w.tasks[n] = Task(
            actor=n,
            verb="confrontation",
            town=p.town,
            origin=p.site,
            item=a.objective,
            cause=a.cause,
            agreement=a.origin,
            started=w.at,
            due=a.due,
            effort=min(p.labor, (a.due - w.at) // H),
        )


def begin(w: World, n: str, opponent: str, raid: bool) -> None:
    p = w.people[n]
    c = w.civic
    if (
        n in w.civic.imprisoned
        or n in w.tasks
        or not present(w, n, p.town)
        or c.army
        or (raid and (opponent == p.town or opponent not in w.towns or c.leaders[p.town] != n))
    ):
        raise Invalid("No authority or capacity for that expedition.")
    if not raid and (not together(w, n, opponent) or opponent in c.imprisoned):
        raise Invalid("No such opponent here.")
    due = w.at + (6 * H if raid else 60)
    party = [n]
    defenders = [opponent]
    if raid:
        party += [k for k in corps(w, p.town, p.site) if k != n][:7]
        defenders = []
        if len(party) < 2:
            raise Invalid("No one will muster.")
    audience = [k for k in w.living() if present(w, k, p.town, p.site)] if raid else [n, opponent]
    text = (
        f"{n} calls a levy against {opponent}. The column leaves in six hours."
        if raid
        else f"{n} threatens {opponent}. There is time to step in, flee or surrender before the first blow."
    )
    source = w.emit(n, "muster" if raid else "threat", text, audience=audience, urgent=True, until=due)
    c.army = Expedition(
        commander=n,
        site=p.site,
        origin=source,
        town=p.town,
        opponent=opponent,
        objective="raid" if raid else "fight",
        party=party,
        defenders=defenders,
        due=due,
        cause=source,
    )
    _occupy(w, c.army)


def finish(w: World, a: Expedition, text: str, *, submit: Submit) -> None:
    _release(w, a)
    w.emit(
        a.commander,
        "aftermath",
        text,
        town=w.people[a.commander].town,
        public=True,
        audience=a.party + a.defenders,
        causes=[a.cause],
    )
    w.civic.army = None
    if a.objective == "raid":
        w.civic.last_war = w.day
        for name in a.party:
            if name != w.player and present(w, name, a.opponent) and name not in w.civic.imprisoned:
                try:
                    submit(w, Task(actor=name, verb="travel", item=a.town))
                except Invalid as exc:
                    w.emit(
                        name, "stranded", f"{name} cannot return to {a.town}. {exc}", causes=[a.cause]
                    )


def in_reach(w: World, n: str, a: Expedition) -> bool:
    if not n or n in w.travel or w.people[n].away or not w.people[n].alive or n in a.withdrawn:
        return False
    if n in w.civic.imprisoned or a.phase in {"approach", "march"}:
        return False
    place = a.opponent if a.phase == "engaged" else a.town
    return present(w, n, place, a.site) and (a.objective == "raid" or n in a.party + a.defenders)


def combat(w: World, a: Expedition, *, submit: Submit) -> None:
    if w.at != a.due:
        raise Invalid("Wait for the next exchange.")
    _release(w, a)
    _exchange(w, a, submit=submit)
    if w.civic.army:
        _occupy(w, a)


def _road(w: World, a: Expedition, *, submit: Submit) -> None:
    n = a.commander
    if n in w.travel:
        a.phase = "march"
        a.due = w.travel[n].due
        a.cause = w.emit(
            n,
            "march",
            f"The column starts for {a.opponent}. A fight could kill.",
            town=a.town,
            audience=a.party,
            urgent=True,
            causes=[a.cause, w.travel[n].cause],
            until=a.due,
        )
    elif n in w.journeys and n in w.tasks and w.tasks[n].verb == "move":
        a.due = w.tasks[n].due
    else:
        finish(w, a, "The column failed to reach the crossing.", submit=submit)


def _exchange(w: World, a: Expedition, *, submit: Submit) -> None:
    from . import kin

    raid = a.objective == "raid"
    place = a.opponent if a.phase in {"march", "engaged"} else a.town
    if a.phase == "approach":
        _road(w, a, submit=submit)
        return
    if a.phase == "march":
        if a.commander in w.travel or not present(w, a.commander, place):
            finish(w, a, "The column cannot reach its destination.", submit=submit)
            return
        a.site = w.people[a.commander].site
        a.phase = "engaged"
        a.defenders = [
            resident
            for resident in corps(w, place, a.site)
            if resident not in a.party and resident not in a.withdrawn
        ][:8]
        a.due = w.at + 60
        a.cause = w.emit(
            a.commander,
            "alarm",
            f"The column reaches {place}. A fight could kill. There is time to withdraw.",
            town=place,
            public=True,
            urgent=True,
            until=a.due,
            causes=[a.cause],
        )
        return
    for group in (a.party, a.defenders):
        group[:] = [k for k in group if in_reach(w, k, a)]
    if a.commander not in a.party or (not a.defenders and (not raid or a.phase == "engaged")):
        finish(w, a, "The confrontation ends when one side withdraws.", submit=submit)
        return
    if raid and a.phase == "muster":
        for k in list(a.party):
            try:
                passage.check(w, k, a.opponent, departure=False)
            except Invalid as exc:
                a.withdrawn.append(k)
                a.party.remove(k)
                w.emit(
                    k,
                    "desertion",
                    f"{k} could not leave. {exc}",
                    audience=a.party + [k],
                    causes=[a.cause],
                )
        if len(a.party) < 2 or a.commander not in a.party or w.blocked.get("road", 0) > w.day:
            finish(w, a, "Without a route or provisions the expedition breaks up.", submit=submit)
            return
        a.phase = "approach"
        n = a.commander
        try:
            journeys.embark(
                w,
                n,
                f"march to {a.opponent}",
                [
                    Stop(
                        destination="crossing",
                        task=Task(actor=n, verb="travel", item=a.opponent),
                        seconds=passage.duration(w, n),
                    )
                ],
                party=parties.column(a),
                decision=a.cause,
                directed=n == w.player,
                submit=submit,
            )
        except Invalid as exc:
            finish(w, a, f"The column cannot depart. {exc}", submit=submit)
            return
        _road(w, a, submit=submit)
        return
    side = a.party + a.defenders
    attacker, defenders = (a.party, a.defenders) if a.rounds % 2 == 0 else (a.defenders, a.party)
    # A player's declared attack can claim their side's next opportunity only.
    # It survives the opposing turn and a watch. Nobody swings on the player's behalf.
    if a.striker and (a.striker not in side or a.target and a.target not in side):
        a.striker = a.target = ""
    if a.striker in attacker:
        n = a.striker
        k = a.target or defenders[draw(w, "defence", len(defenders)) - 1]
        a.striker = a.target = ""
    else:
        volunteers = [x for x in attacker if x != w.player]
        if not volunteers:
            a.rounds += 1
            a.due = w.at + (2 * H if raid else 12)
            if a.rounds >= 6:
                finish(w, a, "The fighters draw apart.", submit=submit)
            return
        n = volunteers[draw(w, "attack", len(volunteers)) - 1]
        k = defenders[draw(w, "defence", len(defenders)) - 1]
    guard = 2 if k in a.guarded else 0
    if guard:
        a.guarded.remove(k)
    x, y = w.people[n], w.people[k]
    check = attempt(
        w,
        "defense",
        x.skills.get("arms", 0) + int(x.skills.get("guard", 0) > 0),
        y.skills.get("arms", 0) + int(y.skills.get("guard", 0) > 0) + guard,
        (
            "A full blow lands.",
            "Both lose ground in the exchange.",
            "The defender turns the blow aside.",
        ),
        int(x.inventory.get("tools", 0) > 0) - int(y.inventory.get("tools", 0) > 0),
        stream=f"fight:{n}",
    )
    potential = 34 if check.result == "success" else 15 if check.result == "cost" else 0
    # Only a warning from this confrontation can authorize a fatal consequence.
    if y.health > 35:
        a.warned.pop(k, None)
    hurt = min(potential, max(0, y.health - (0 if k in a.warned else 1)))
    y.health -= hurt
    a.rounds += 1
    a.due = w.at + (2 * H if raid else 12)
    danger = 0 < y.health <= 35
    check.input.update({"health before": y.health + hurt, "potential damage": potential})
    check.delta += f" {k} loses {hurt} health."
    a.cause = w.emit(
        n,
        "blow",
        f"{n} strikes at {k}. {check.delta}" + (f" {k} could die from another blow." if danger else ""),
        audience=side,
        causes=[a.cause],
        changes={"health": -hurt},
        check=check,
        urgent=True,
        until=a.due,
    )
    if danger:
        a.warned[k] = a.cause
    if hurt:
        relationships.react(w, k, n, "harm", a.cause)
    if not y.health:
        kin.death(w, k, "wounds", cause=a.cause)
        a.withdrawn.append(k)
    elif danger and k != w.player and y.traits.get("risk", 50) < 60:
        a.withdrawn.append(k)
        w.emit(k, "surrender", f"{k} yields.", audience=side, causes=[a.cause])
    if a.rounds >= 6 or any(
        not any(in_reach(w, m, a) for m in group) for group in (a.party, a.defenders)
    ):
        if raid and a.opponent in w.treasury:
            loss = min(8, w.treasury[a.opponent])
            if loss and sum(w.people[m].health for m in a.party if in_reach(w, m, a)) > sum(
                w.people[m].health for m in a.defenders if in_reach(w, m, a)
            ):
                transfer(w, a.opponent, a.town, "coins", loss)
                w.blocked["road"] = w.day + 3
                w.civic.mandate[a.opponent] = max(0, w.civic.mandate[a.opponent] - 10)
        finish(
            w,
            a,
            "The sides separate. Wounds remain and the survivors can account for what happened.",
            submit=submit,
        )


def incident(w: World, n: str, verb: str, target: str, *, submit: Submit) -> None:
    a = w.civic.army
    if not a or not in_reach(w, n, a):
        raise Invalid("No conflict is within reach.")
    if verb in {"yield", "withdraw", "desert", "flee"}:
        if n not in a.party + a.defenders:
            raise Invalid("You are not in the fight.")
        a.withdrawn.append(n)
        if n in w.tasks and w.tasks[n].verb == "confrontation":
            from .occupation import account_time

            account_time(w, w.tasks.pop(n), final=True)
        if n == a.commander or a.objective == "fight":
            finish(w, a, f"{n} leaves the confrontation.", submit=submit)
            return
    elif verb == "parley":
        if not a.defenders or a.phase == "muster" and a.objective == "raid":
            raise Invalid("No opposing party is here to negotiate.")
        if a.last_parley == a.rounds:
            raise Invalid("Wait for a response before opening another negotiation.")
        if a.commander == w.player and n != w.player:
            raise Invalid("An answer is required.")
        a.last_parley = a.rounds
        a.striker = a.target = ""
        check = attempt(
            w,
            "parley",
            w.people[n].skills.get("trade", 0),
            int(a.rounds > 0),
            ("They agree to stand down.", "Both sides agree to a short pause.", "Neither side yields."),
            stream=f"talk:{n}",
        )
        w.emit(
            n,
            "parley",
            check.delta,
            check=check,
            audience=a.party + a.defenders + [n],
            causes=[a.cause],
        )
        if check.result == "success":
            finish(w, a, "Negotiation ends the confrontation.", submit=submit)
        elif check.result == "cost":
            a.due += H
            _occupy(w, a)
        return
    elif verb == "strike":
        if (
            n not in a.party + a.defenders
            or target
            and (target not in (a.defenders if n in a.party else a.party) or not in_reach(w, target, a))
        ):
            raise Invalid("Choose an opponent in this confrontation.")
        if a.objective == "raid" and a.phase != "engaged":
            raise Invalid("The column has not arrived.")
        if a.striker:
            raise Invalid("An attack is already pending. Wait, defend or withdraw.")
        a.striker = n
        a.target = target
    else:
        if n not in a.party + a.defenders:
            if (verb in {"enlist", "pursue"}) != (w.people[n].town == a.town):
                raise Invalid("You cannot join that side from here.")
            if n in w.tasks:
                raise Invalid("Leave your current activity before joining.")
            (a.party if verb in {"enlist", "pursue"} else a.defenders).append(n)
        if verb in {"defend", "stand", "resist"}:
            if a.striker == n:
                a.striker = a.target = ""
            if n not in a.guarded:
                a.guarded.append(n)
    _occupy(w, a)
    w.emit(n, "stance", f"{n} chooses to {verb}.", audience=a.party + a.defenders, causes=[a.cause])
