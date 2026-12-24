"""Finding a teacher and agreeing to practice do not themselves teach a skill."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.presence import together
from ..domain.state import H, Task, World
from . import production
from .decisions import Ask, disabled, weigh
from .proposals import Submit


def willing(w: World, n: str, k: str, skill: str) -> bool:
    """A prospective learner can refuse instruction, including from an existing tutor."""
    if k not in w.people or k == w.player or not together(w, n, k):
        return False
    p = w.people[k]
    tie = p.bonds.get(n)
    regard = tie.trust - tie.resentment if tie else 0
    from .reflection import reserve

    regard -= reserve(w, k, n)
    return bool(
        p.age >= 12
        and p.health > 15
        and p.labor
        and not p.thirst
        and p.hunger < 5
        and k not in w.civic.imprisoned
        and regard >= -10
        and (not p.apprentice or p.apprentice == n or regard >= 15)
        and (p.apprentice == n or p.skills.get(skill) or p.traits.get("curiosity", 50) + regard >= 25)
    )


def check(w: World, t: Task, *, starting: bool = False) -> None:
    n, k = t.actor, t.target
    skill = t.item
    teacher = w.people[n]
    # An inherited appointment can finish unless the resident withdraws.
    # New lessons with a player as pupil require that player's own request
    # in this very exchange. Never infer permission from earlier tuition.
    if w.player and k == w.player:
        consent = not starting or bool(
            w.cause
            and w.events
            and any(
                e.number == t.cause
                and e.kind == "instruction request"
                and w.cause in e.causes
                and e.at == w.at
                and e.actor == k
                and e.counterparty == n
                and e.skill == skill
                for e in reversed(w.events)
            )
        )
    else:
        consent = willing(w, n, k, skill)
    if (
        skill not in production.TASKS
        or t.units != 1
        or not production.can_work(w, n)
        or not consent
        or not production.can_work(w, k)
        or teacher.skills.get(skill, 0) <= w.people[k].skills.get(skill, 0)
    ):
        raise Invalid("No willing learner and qualified teacher free for this lesson.")
    if starting:
        t.involve(k)
        t.effort = 1
        t.proof = str(teacher.skills[skill])
    elif t.participants != [k] or int(t.proof) != teacher.skills[skill]:
        raise Invalid("The terms of instruction changed.")
    if t.agreement:
        p = w.people[k]
        if p.tutor_event != t.agreement or p.apprentice != n or p.study != skill:
            raise Invalid("The apprenticeship has ended.")


def lesson(w: World, t: Task) -> None:
    """Resolve a particular hour of practice together. Progress needs genuine novelty."""
    from .kin import _record
    from .social import react

    check(w, t)
    if t.elapsed + w.at - t.started != H or t.due != w.at:
        raise Invalid("Complete the hour of practice first.")
    n, k, skill = t.actor, t.target, t.item
    q = w.people[k]
    p = w.people[n]
    master = p.skills[skill]
    before = q.skills.get(skill, 0)
    p.labor -= 1 - t.charged
    source = w.emit(
        n,
        "lesson",
        f"{n} demonstrated {skill} and watched {k} practice for an hour.",
        audience=[n, k],
        causes=[t.agreement, p.learned_from.get(skill, 0)],
        changes={"teacher hours": -1, "learner hours": -1, "level": master},
        skill=skill,
        counterparty=k,
    )
    start = len(w.events)
    production.learn(
        w, k, skill, f"instruction from {n} at level {master}", master, master, cause=source
    )
    if (
        skill in w.economy.methods.get(n, [])
        and before >= 2
        and skill not in w.economy.methods.get(k, [])
    ):
        w.economy.methods.setdefault(k, []).append(skill)
        w.emit(k, "method", f"{k} learned {n}'s improvement to {skill}.", causes=[source])
    react(w, k, n, "teaching", source)
    if q.skills.get(skill, 0) > before:
        evidence = [
            e.number for e in w.events[start:] if e.actor == k and e.kind in {"learned", "method"}
        ]
        q.formation = q.learned_from[skill] = _record(
            w,
            k,
            "learned trade",
            f"{k} gained a level in {skill} from {n}.",
            n,
            causes=[source, q.formation, p.formation, *evidence],
        )


def consider(w: World, n: str, ask: Ask = disabled, *, submit: Submit) -> None:
    """A novice can discover what someone practices without knowing their actual ability."""

    p = w.people[n]
    if n == w.player or not production.can_work(w, n):
        return
    if p.apprentice and not together(w, n, p.apprentice):
        if w.day > p.apprentice_since + 180:
            p.apprentice = p.study = ""
            p.tutor_event = 0
        return
    choices: dict[str, tuple[str, str]] = {}
    pause = "keep my time free"
    ratings = {pause: 40 + min(50, 10 * p.hunger + 20 * p.thirst)}
    for k, r in w.people.items():
        if (
            not together(w, n, k)
            or r.age < 18
            or (p.apprentice and p.apprentice != k)
            or k in w.civic.imprisoned
        ):
            continue
        if k not in p.contacts and k not in p.bonds and r.home != p.home and k != p.apprentice:
            continue
        skill = p.study if p.apprentice else production.trade(r.work)
        if skill == "home" or not willing(w, k, n, skill):
            continue
        if p.skills.get(skill, 0) >= production.potential(p.aptitude.get(skill, 50)):
            continue
        label = f"ask {k} to teach me {skill}"
        choices[label] = (k, skill)
        ratings[label] = (
            p.aptitude.get(skill, 50) // 2
            + p.traits.get("curiosity", 50) // 3
            + int(k == p.guardian) * 20
            + int(p.home == r.home) * 10
            + int(p.apprentice == k) * 20
            + p.reputation.get(k, 0) // 3
        )
    if not choices:
        return
    choice, src = weigh(
        w,
        n,
        "I can ask someone I know for an hour of instruction.",
        ratings,
        ask,
        kind="study decision",
    )
    if choice == pause:
        return
    k, skill = choices[choice]
    submit(w, Task(actor=n, verb="study", target=k, item=skill, cause=src), ask=ask)


def request_lesson(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """The pupil asks directly. A free qualified instructor still chooses a response."""

    from .kin import _record

    n, k, skill = t.actor, t.target, t.item
    if (
        not together(w, n, k)
        or t.units != 1
        or skill not in production.TASKS
        or k in w.civic.imprisoned
        or not production.can_work(w, n)
    ):
        raise Invalid("Find a teacher here and leave time to practise a specific skill.")
    p = w.people[n]
    q = w.people[k]
    request = w.emit(
        n,
        "instruction request",
        f"{n} asked {k} for help learning {skill}.",
        audience=[n, k],
        causes=[t.cause],
        skill=skill,
        counterparty=k,
        urgent=k == w.player,
    )
    if k == w.player:
        return
    level = q.skills.get(skill, 0)
    if (
        not production.can_work(w, k)
        or level <= p.skills.get(skill, 0)
        or w.economy.experience.get(n, {}).get(f"{skill}/instruction from {k} at level {level}", 0) >= 2
    ):
        w.emit(
            k,
            "instruction unavailable",
            f"{k} cannot offer that instruction now.",
            audience=[n, k],
            causes=[request],
        )
        return
    pause = "keep my time free"
    accept = f"teach {n} {skill}"
    judgment, teacher = weigh(
        w,
        k,
        f"{n} asked me to help with {skill}.",
        {
            pause: 42 + q.hunger * 8 + q.thirst * 20 + max(0, 4 - q.labor) * 10,
            accept: (q.traits.get("empathy", 50) + q.traits.get("diligence", 50)) // 2
            + int(n in q.known_children) * 15
            + q.reputation.get(n, 0),
        },
        ask,
        kind="study decision",
        causes=(request,),
    )
    if judgment != accept:
        w.emit(k, "declined", f"{k} declined the request.", audience=[n, k], causes=[request, teacher])
        return
    # An explicit request for a single lesson cannot silently bind the pupil
    # to a career or a continuing relationship.
    if n != w.player and not p.apprentice:
        p.apprentice, p.apprentice_since, p.study = k, w.day, skill
        p.tutor_event = _record(
            w,
            n,
            "apprenticeship",
            f"{n} agreed to study {skill} with {k}.",
            k,
            causes=[request, teacher, p.formation, p.care_root],
        )
        w.society.apprenticeships += 1
    submit(
        w,
        Task(
            actor=k,
            verb="teach",
            item=skill,
            target=n,
            agreement=p.tutor_event if p.apprentice == k and p.study == skill else 0,
            cause=request,
            decision=teacher,
        ),
    )
