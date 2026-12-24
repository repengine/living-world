"""Compose, repeat and share small working methods through one physical execution path."""

from __future__ import annotations

import re

from ..domain.accounts import consume, increase
from ..domain.making import FINISHES, PROCESSES, Design, Inscription, Piece, label
from ..domain.presence import together
from ..domain.resources import Batch
from ..domain.state import H, Invalid, Task, World
from . import production, shelter, social, ways

ACTIONS = {"make", "give object", "show method", "cover roof", "mark", "erase"}
ALIASES = {
    "whittle": "carve",
    "stitch": "sew",
    "fashion": "shape",
    "join": "assemble",
    "plait": "braid",
}


def design(text: str) -> Design | None:
    text = re.sub(r"^(?:attempt to |try to |attempt )", "", text)
    op, _, rest = text.partition(" ")
    method = ALIASES.get(op, op)
    if method not in PROCESSES and op not in {"craft", "make"}:
        return None
    finish = ""
    if final := re.search(r" and (line|bind|mount|trim) (?:it )?(?:with|on) (?:a )?([a-z]+)$", rest):
        finish = final[1]
        if FINISHES[finish][0] != final[2]:
            raise Invalid("That finishing technique requires " + FINISHES[finish][0] + ".")
        rest = rest[: final.start()]
    material = ""
    if feed := re.search(
        r" (?:out of|from|using|with) (?:my |some |a piece of |a length of )?([a-z]+)$", rest
    ):
        material = feed[1]
        rest = rest[: feed.start()]
    rest = re.sub("^(?:a |an |the )", "", rest)
    if rest.startswith("wooden "):
        if material and material not in {"wood", "boards"}:
            raise Invalid("Choose one material for the body.")
        rest = rest[7:]
        material = material or "wood"
    if method not in PROCESSES:
        if not material:
            return None
        method = {
            "wood": "carve",
            "boards": "shape",
            "wool": "weave",
            "cloth": "sew",
            "parts": "assemble",
            "scrap": "shape",
        }.get(material, "")
        if not method:
            raise Invalid("Name a process for working that material.")
    pattern = Design(
        name=label(rest),
        method=method,
        material=material or PROCESSES[method].materials[0],
        finish=finish,
    )
    pattern.validate_terms()
    return pattern


def carried(w: World, n: str) -> list[Piece]:
    return [x for x in w.workshop.pieces.values() if x.holder == n and not x.installed]


def choose(w: World, n: str, what: str) -> Piece | None:
    what = re.sub(r"^(?:my |the |a )", "", what)
    order = re.match(r"^(newest|oldest) ", what)
    if order:
        what = what[order.end() :]
    matches = [x for x in carried(w, n) if x.design.name == what]
    if not matches:
        return None
    if len(matches) > 1 and not order:
        raise Invalid("Do you mean the oldest or newest of those items?")
    return matches[-1 if order and order[1] == "newest" else 0]


def parse(w: World, text: str, listener: str) -> Task | None:
    n = w.player
    if redo := re.fullmatch(r"(?:repeat|make another|make one more|make the same) (.+)", text):
        src = w.workshop.learned.get(n, {}).get(redo[1])
        if not src:
            raise Invalid("Which learned method would you like to repeat?")
        return Task(
            actor=n, verb="make", item=redo[1], design=w.workshop.pieces[src].design, agreement=src
        )
    if pattern := design(text):
        return Task(actor=n, verb="make", item=pattern.name, design=pattern)
    if gift := re.fullmatch(r"(give|offer|present|hand|show) (.+)", text):
        item = gift[2]
        who = listener
        for k in sorted(w.people, key=len, reverse=True):
            if item.endswith(" " + k.casefold()) or item.startswith(k.casefold() + " "):
                if listener and k != listener:
                    raise Invalid("Please clarify the intended person.")
                who = k
                if item.startswith(k.casefold() + " "):
                    item = item[len(k) + 1 :]
                else:
                    item = item[: -len(k) - 1].removesuffix(" to")
                break
        showing = gift[1] == "show"
        if showing:
            item = item.removeprefix("how to make ")
        if x := choose(w, n, item):
            if not who:
                raise Invalid("Who is this for?")
            return Task(
                actor=n,
                verb="show method" if showing else "give object",
                artifact=x.origin,
                item=x.design.name,
                target=who,
            )
    if cover := re.fullmatch(r"(?:cover|shield) (?:the |my )?(inn )?roof (?:with|using) (.+)", text):
        x = choose(w, n, cover[2])
        if not x or x.design.process.form != "cover":
            raise Invalid("Use a cover made by sewing cloth or weaving wool.")
        home = ways.inn(w, w.people[n].town) if cover[1] else w.people[n].home
        return Task(actor=n, verb="cover roof", item=x.design.name, artifact=x.origin, target=home)
    if mark := re.fullmatch(
        r"(?:mark|draw|chalk|scratch|trace) (.{1,60}?) (?:on|in) (?:the )?(ground|dust|sand|slate|board)",
        text,
    ):
        return Task(actor=n, verb="mark", item=label(mark[1]), target=mark[2])
    if erase := re.fullmatch(
        r"(?:erase|rub out|remove) (?:the )?mark (?:on|in|from) (?:the )?(ground|dust|sand|slate|board)",
        text,
    ):
        return Task(actor=n, verb="erase", target=erase[1])
    return None


def _mark(w: World, n: str, surface: str) -> Inscription | None:
    p = w.people[n]
    return next(
        (
            m
            for m in reversed(w.workshop.inscriptions)
            if not m.replaced and m.town == p.town and m.site == p.site and m.surface == surface
        ),
        None,
    )


def sign(w: World, task: Task) -> None:
    n = task.actor
    p = w.people[n]
    before = _mark(w, n, task.target)
    if task.origin != p.site or (before.source if before else 0) != task.agreement:
        raise Invalid("The surface has changed.")
    if before and before.observer != n:
        raise Invalid("Ask before changing another person's mark.")
    if not before and task.verb == "erase":
        raise Invalid("There is no mark here to erase.")
    action = (
        f"traced “{task.item}” on the {task.target}"
        if task.verb == "mark"
        else f"erased the mark on the {task.target}"
    )
    event = w.emit(
        n,
        "inscription",
        f"{n} {action} at the {p.site}.",
        audience=[k for k in w.living() if w.people[k].town == p.town and w.people[k].site == p.site],
        causes=[task.agreement],
    )
    if before:
        before.replaced = event
    if task.verb == "mark":
        w.workshop.inscriptions.append(
            Inscription(
                town=p.town, site=p.site, surface=task.target, observer=n, text=task.item, source=event
            )
        )


def see(w: World, n: str) -> list[str]:
    p = w.people[n]
    from ..domain.presence import present

    if not present(w, n, p.town):
        return []
    return [
        f"Someone traced “{m.text}” on the {m.surface}."
        for m in w.workshop.inscriptions
        if not m.replaced and (m.town, m.site) == (p.town, p.site)
    ]


def piece(w: World, t: Task) -> Piece:
    x = w.workshop.pieces.get(t.artifact)
    if (
        not x
        or x.holder != t.actor
        or x.installed
        or not x.condition
        or x.design.name != t.item
        or t.verb != "show method"
        and x.owner != t.actor
    ):
        raise Invalid("You need the actual item and the right to use it.")
    return x


def check(w: World, t: Task) -> None:
    n = t.actor
    p = w.people[n]
    if t.origin != p.site:
        raise Invalid("Return to the place you began.")
    if t.verb in {"mark", "erase"}:
        if t.target in {"slate", "board"} and not p.inventory.get(
            "boards" if t.target == "board" else "slate", 0
        ):
            raise Invalid("Choose a surface you have.")
        if t.target == "sand" and t.target not in w.ways[p.town][p.site].surfaces:
            raise Invalid("Look for sand near the water.")
        return
    if t.batch and not production.supplied(w, t.batch):
        raise Invalid(
            "Set aside "
            + ", ".join(str(q) + " " + item for item, q in t.batch.inputs.items())
            + " for this work."
        )
    if t.batch and (not production.can_work(w, n) or p.labor < t.batch.hours - t.charged):
        raise Invalid("Set aside the necessary hours and materials.")
    if t.verb == "make":
        if (
            not t.design
            or t.item != t.design.name
            or not t.batch
            or t.design.inputs() != t.batch.inputs
            or t.design.hours != t.batch.hours
        ):
            raise Invalid("This work needs a complete pattern.")
        if t.agreement and w.workshop.learned.get(n, {}).get(t.item) != t.agreement:
            raise Invalid("The method has changed.")
        return
    x = piece(w, t)
    if t.verb == "cover roof":
        if x.design.process.form != "cover" or not t.batch or t.batch.station != t.target + " roof":
            raise Invalid("This is not a covering.")
        if shelter.roof_access(w, n, t.batch.station) != t.agreement:
            raise Invalid("Permission to patch the roof has changed.")
        if w.economy.assets[t.batch.station].condition or covering(w, t.target):
            raise Invalid("This roof is already keeping the rain out.")
    elif t.target not in w.people or not together(w, n, t.target) or t.target in w.civic.imprisoned:
        raise Invalid("The intended recipient must still be here.")
    elif t.verb == "show method":
        known = w.workshop.learned.get(n, {}).get(t.item)
        if not known or w.workshop.pieces[known].design != x.design:
            raise Invalid("You have not learned that process.")
        if t.target in w.tasks or t.target == w.player or t.participants != [t.target]:
            raise Invalid("Your partner cannot attend.")


def bind(w: World, t: Task) -> int:
    p = w.people[t.actor]
    t.origin = p.site
    if t.verb in {"mark", "erase"}:
        check(w, t)
        if prev := _mark(w, t.actor, t.target):
            t.agreement = prev.source
        return 300
    station = ""
    inputs = {}
    skill = "repair"
    hours = 1
    if t.verb == "make":
        d = t.design
        if not d:
            raise Invalid("Specify how to make the object.")
        inputs = d.inputs()
        skill = d.process.skill
        hours = d.hours
    else:
        x = piece(w, t)
        if t.verb == "give object":
            from .attendance import HANDOFF

            check(w, t)
            t.receive(t.target, "offer")
            return HANDOFF
        if t.verb == "cover roof":
            station = t.target + " roof"
            t.agreement = shelter.roof_access(w, t.actor, station)
        else:
            skill = x.design.process.skill
            if t.target not in w.people or not together(w, t.actor, t.target):
                raise Invalid("Find a learner here.")
            q = w.people[t.target]
            bond = q.bonds.get(t.actor)
            if (
                t.target == w.player
                or t.target in w.tasks
                or not q.labor
                or q.traits.get("curiosity", 50) < 25
                or (bond and bond.resentment)
            ):
                t.obstacle = "The learner did not agree to join the lesson."
                return 300
            t.involve(t.target)
    t.batch = Batch(
        worker=t.actor,
        account=t.actor,
        skill=skill,
        town=p.town,
        hours=hours,
        detail=t.item,
        rank=p.skills.get(skill, 0),
        station=station,
        improvised=False,
        inputs=inputs,
    )
    check(w, t)
    return hours * H


def _make(w: World, t: Task, d: Design, b: Batch) -> None:
    n = t.actor
    p = w.people[n]
    rank = b.rank
    if d.finish:
        rank = (rank + p.skills.get(FINISHES[d.finish][1], 0)) // 2
    rank = min(5, rank + int(bool(t.agreement)))
    for material, units in b.inputs.items():
        consume(w, n, material, units)
    event = w.emit(
        n,
        "handiwork",
        f"{n} finished the {d.name}, a small {d.process.form} made from {d.material} in {d.hours} hour{'s' if d.hours != 1 else ''}.",
        skill=b.skill,
        beneficiary=n,
        changes={**{m: -q for m, q in b.inputs.items()}, "hours": -b.hours, "handmade objects": 1},
        causes=[t.agreement],
        practice=b.skill,
    )
    w.workshop.pieces[event] = Piece(
        origin=event,
        source=event,
        design=d,
        maker=n,
        owner=n,
        holder=n,
        quality=rank,
        condition=1 + rank,
    )
    increase(w.economy.produced, "handmade objects", 1)
    w.workshop.learned.setdefault(n, {})[d.name] = event
    production.learn(w, n, b.skill, d.describe(), 2, cause=event)
    if d.finish:
        skill = FINISHES[d.finish][1]
        if skill != b.skill:
            finish = w.emit(
                n,
                "finishing",
                f"{n} applied the {d.finish} finish to the {d.name}.",
                causes=[event],
                skill=skill,
                beneficiary=n,
            )
            production.learn(w, n, skill, d.finish + " a " + d.name, 1, cause=finish)


def _share(w: World, t: Task, x: Piece) -> None:
    n, k = t.actor, t.target
    q = w.people[k]
    teaching = t.verb == "show method"
    invite = w.emit(
        n,
        "demonstration" if teaching else "offered gift",
        f"{n} offered to show {k} how to make a {t.item}."
        if teaching
        else f"{n} offered {k} a {t.item}.",
        audience=[n, k],
        causes=[x.source],
    )
    b = q.bonds.get(n)
    willing = q.reputation.get(n, 0) >= -5 and (not b or not b.resentment and b.trust >= 0)
    if teaching and (k == w.player or k in w.tasks or not willing):
        w.emit(
            k,
            "deferred" if k == w.player or k in w.tasks else "declined",
            f"{k} has not accepted the offer."
            if k == w.player or k in w.tasks
            else f"{k} declined the offer.",
            audience=[n, k],
            causes=[invite],
            urgent=k == w.player,
        )
        return
    if teaching:
        w.workshop.learned.setdefault(k, {})[x.design.name] = x.origin
        source = w.emit(
            k,
            "demonstrated method",
            f"{k} studied how {n} made the {t.item}.",
            audience=[n, k],
            causes=[invite],
            changes={"hours": -1},
        )
    else:
        x.holder = x.owner = k
        x.source = source = w.emit(
            k,
            "gift",
            f"{k} accepted the {t.item} from {n}.",
            audience=[n, k],
            counterparty=n,
            causes=[invite],
            changes={"objects": 1},
        )
        increase(w.economy.flows, "handmade objects", 1)
    social.react(w, k, n, "teaching" if teaching else "gift", source)


def covering(w: World, home: str) -> Piece | None:
    return next((x for x in w.workshop.pieces.values() if x.installed == home and x.condition), None)


def deliver(w: World, t: Task) -> None:
    check(w, t)
    n = t.actor
    p = w.people[n]
    if t.verb in {"mark", "erase"}:
        sign(w, t)
        return
    b = t.batch
    if b:
        p.labor -= b.hours - t.charged
        increase(w.economy.work, b.skill, b.hours)
    if t.verb == "make" and t.design and b:
        _make(w, t, t.design, b)
        return
    x = piece(w, t)
    if t.verb == "cover roof":
        x.installed = t.target
        x.source = w.emit(
            n,
            "temporary cover",
            f"{n} stretched the {t.item} over the leak at {t.target}.",
            causes=[x.source, t.agreement],
            changes={"hours": -1, "rainfalls protected": x.condition},
        )
        return
    _share(w, t, x)
