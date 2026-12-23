"""A hidden act, a witness, a filed complaint and a finding are different things."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...mechanics import attempt
from ..living.economy import transform
from ..region.state import COAST, H
from . import assets, social
from .contracts import Intention, Opportunity
from .material_types import Charge

if TYPE_CHECKING:
    from .world import World


def detained(w: World, n: str) -> bool:
    return w.material.detention.get(n, 0) > w.at


def custody(w: World) -> None:
    from .activities import interrupt

    for n, until in list(w.material.detention.items()):
        if w.at >= until or not w.people[n].alive:
            del w.material.detention[n]
            if w.people[n].alive:
                w.emit(n, "release", f"{n} was released.")
        elif n in w.activities and w.activities[n].action.kind not in {"rest", "sleep", "eat", "wash"}:
            interrupt(w, n, True)


def official(w: World, n: str) -> bool:
    p = w.people[n]
    town = w.sites[p.place]
    return not detained(w, n) and (
        w.offices[w.material.treasury[town]].chair == n
        or p.employment == "Garrison"
        and n in w.offices["Garrison"].members
    )


def evidence(w: World, n: str, act: str, source: int, witnesses: list[str]) -> None:
    w.material.incidents.append(
        Charge(
            act=act,
            suspect=n,
            source=source,
            scene=w.people[n].place,
            witnesses=sorted(set(witnesses) - {n}),
        )
    )


def contraband(w: World, n: str, act: str) -> bool:
    p = w.people[n]
    town = w.sites[p.place]
    seen = social.present(w, n)
    if act == "ambush":
        if p.place not in {"Quay", "Fair"}:
            return False
        key = "Trading house" if town == COAST else "Guild"
        lot = next((x for x in w.freight if x.receiver == key and w.at <= x.due <= w.at + H), None)
        if not lot:
            w.emit(n, "ambush", "No freight passed during the wait.")
            return True
        test = attempt(
            w,
            "waylay a guarded wagon",
            assets.rank(w, n, "swordsmanship"),
            2,
            ("escaped with cargo", "carried off a little but was seen", "driven back empty handed"),
        )
        count = min(lot.units, {"success": 4, "cost": 1, "setback": 0}[test.result])
        lot.units -= count
        if not lot.units:
            w.freight.remove(lot)
        stock = w.inventories[n]
        stock[lot.goods] = stock.get(lot.goods, 0) + count
        changes = {lot.goods: count}
        causes = [lot.reason]
        if lot.carrier in w.people and w.people[lot.carrier].alive and lot.carrier != n:
            seen.append(lot.carrier)
    else:
        if p.place != "Forge" or not transform(w, n, {"iron": 1}, {}):
            return False
        test = attempt(
            w,
            "pass false coins",
            assets.rank(w, n, "smith"),
            3,
            ("passed the false coins", "passed a few but drew attention", "the blanks split"),
        )
        count = {"success": 20, "cost": 5, "setback": 0}[test.result]
        w.initial_cash += count
        w.material.counterfeit += count
        p.coins += count
        changes = {"coins": count, "iron": -1}
        causes = []
    if test.result == "success":
        seen = []
    src = w.emit(n, act, f"{n} {test.delta}.", [n, *seen], causes, changes, test)
    evidence(w, n, act, src, seen)
    return True


def options(w: World, n: str) -> list[Opportunity]:
    p = w.people[n]
    choices = []
    if p.food <= 1 and not p.coins:
        site = "Quay" if w.sites[p.place] == COAST else "Fair"
        choices.append(Opportunity(owner="material", kind="ambush", site=site, hours=2))
    if w.inventories[n].get("iron", 0) and "Forge" in w.sites and assets.rank(w, n, "smith"):
        choices.append(Opportunity(owner="material", kind="counterfeit", site="Forge", hours=2))
    for case in w.material.incidents:
        if case.disposed:
            continue
        if n not in case.witnesses and n not in case.lodged:
            continue
        nearby = social.present(w, n)
        if n in case.witnesses:
            for peer in nearby:
                if official(w, peer) and peer != case.suspect and n not in case.lodged.get(peer, {}):
                    choices.append(
                        Opportunity(
                            owner="material",
                            kind="report",
                            item=case.act,
                            target=peer,
                            site=p.place,
                            cause=case.source,
                        )
                    )
        if official(w, n):
            if n not in case.verified:
                choices.append(
                    Opportunity(
                        owner="material",
                        kind="investigate",
                        item=case.act,
                        target=case.suspect,
                        site=case.scene,
                        cause=case.source,
                    )
                )
            elif case.suspect in nearby:
                choices.append(
                    Opportunity(
                        owner="material",
                        kind="arrest",
                        item=case.act,
                        target=case.suspect,
                        site=p.place,
                        cause=case.source,
                    )
                )
    return choices


def apply(w: World, n: str, a: Intention) -> bool:
    if detained(w, n):
        return False
    if a.kind in {"ambush", "counterfeit"}:
        return contraband(w, n, a.kind)
    if not any(
        (o.kind, o.item, o.target, o.cause, o.site)
        == (a.kind, a.item, a.target, a.cause, w.people[n].place)
        for o in options(w, n)
    ):
        return False
    c = next(c for c in w.material.incidents if c.source == a.cause)
    if a.kind == "report":
        src = w.emit(
            n,
            "report",
            f"{n} filed a witness statement concerning {c.suspect} and {c.act}.",
            [n, a.target],
            [c.source],
        )
        c.lodged.setdefault(a.target, {})[n] = src
    elif a.kind == "investigate":
        reports = c.lodged.get(n, {})
        sufficient = n in c.witnesses or len(reports) >= 2 or c.act in {"desertion", "diversion"}
        result = "found corroboration" if sufficient else "needs a second account"
        src = w.emit(
            n,
            "investigation",
            f"{n} {result} concerning {c.suspect} and {c.act}.",
            [n],
            [c.source, *reports.values()],
        )
        if sufficient:
            c.verified[n] = src
    else:
        test = attempt(
            w,
            "detain a suspect",
            assets.rank(w, n, "guard"),
            assets.rank(w, c.suspect, "swordsmanship"),
            ("held for six hours", "held briefly for questioning", "escaped custody"),
        )
        hours = {"success": 6, "cost": 2, "setback": 0}[test.result]
        src = w.emit(
            n,
            "arrest",
            f"{c.suspect} {test.delta}.",
            [n, c.suspect],
            [c.verified[n]],
            {"hours": hours},
            test,
        )
        if hours:
            c.disposed = src
            w.material.detention[c.suspect] = w.at + hours * H
    return True
