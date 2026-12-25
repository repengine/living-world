"""Finding a teacher and agreeing to practice do not themselves teach a skill."""

from __future__ import annotations

from ..domain import Invalid
from ..domain.deliberation import Alternative
from ..domain.presence import can_address, can_work, together
from ..domain.state import Event, H, Person, Task, World
from ..domain.ties import Mentorship
from . import approaches, journeys, production
from .attendance import free_until
from .biography import milestone
from .decisions import Ask, disabled, weigh
from .proposals import Opportunity, Submit


def willing(w: World, n: str, k: str, skill: str) -> bool:
    """A prospective learner can refuse instruction, including from an existing tutor."""
    return together(w, n, k) and _interested(w, n, k, skill)


def _interested(w: World, n: str, k: str, skill: str) -> bool:
    """The pupil can consider the subject before knowing the teacher's answer."""
    if k not in w.people or k == w.player:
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
        and (
            p.mentorship
            and p.mentorship.covers(n, skill)
            or p.skills.get(skill)
            or p.traits.get("curiosity", 50) + regard >= 25
        )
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
        or not can_work(w, n)
        or not consent
        or not can_work(w, k)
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
        link = w.people[k].mentorship
        if not link or link.source != t.agreement or not link.covers(n, skill):
            raise Invalid("The mentoring arrangement has ended.")


def lesson(w: World, t: Task) -> None:
    """Resolve a particular hour of practice together. Progress needs genuine novelty."""
    from .relationships import react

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
        q.formation = q.learned_from[skill] = milestone(
            w,
            k,
            "learned trade",
            f"{k} gained a level in {skill} from {n}.",
            n,
            causes=[source, q.formation, p.formation, *evidence],
        )


def examples(p: Person) -> dict[tuple[str, str], tuple[str, int]]:
    """Possible teachers as this person knows them. No lookup of current jobs or levels."""
    seen = {
        (k, skill): (f"I know {skill} as {k}'s trade from home.", 0)
        for k, skill in p.household_trades.items()
    }
    for k, trades in p.examples.items():
        for skill, example in trades.items():
            seen[k, skill] = (example.text, example.event)
    if link := p.mentorship:
        seen[link.teacher, link.skill] = (
            f"{link.teacher} and I wanted to continue with {link.skill}.",
            link.source,
        )
    return seen


def possibilities(w: World, n: str, *, explore: bool = False) -> dict[str, Opportunity]:
    """An example may serve an existing intention or suggest a way into unfamiliar work."""
    p = w.people[n]
    d = p.development
    mastery = d.active("mastery")
    offers = {}
    for (k, skill), (reason, event) in examples(p).items():
        if k in p.losses or skill not in production.TASKS:
            continue
        level = p.skills.get(skill, 0)
        leads = d.openings_to_learn(skill, level, w.at)
        aim = mastery if mastery and mastery.subject == skill and (event or mastery.obstacle) else None
        if not (leads or aim or explore):
            continue
        grounds = {event, *(lead.source for lead in leads)}
        if aim:
            grounds.add(aim.origin)
            reason += " I want to " + aim.wish + "."
        if leads:
            reason += " " + max(leads, key=lambda lead: lead.offer.reward).offer.terms
        option = Alternative(reason=reason, contact=k, action="study", basis=sorted(grounds - {0}))
        label = f"ask {k} to teach me {skill}"
        key = repr((option.basis, level, p.learned_from.get(skill, 0)))
        task = Task(actor=n, verb="study", target=k, item=skill)
        if not can_work(w, n) or together(w, n, k) and (not can_address(w, n, k) or k in w.tasks):
            option.excluded = "unavailable"
        elif not _interested(w, k, n, skill):
            option.excluded = "unwilling"
        elif level >= production.potential(p.aptitude.get(skill, 50)):
            option.excluded = "no further practice"
        else:
            option.score = (
                p.aptitude.get(skill, 50) // 2
                + p.traits.get("curiosity", 50) // 3
                + 20 * int(k == p.guardian)
                + 10 * int(p.household_trades.get(k) == skill)
                + 20 * int(bool(p.mentorship and p.mentorship.covers(k, skill)))
                + p.reputation.get(k, 0) // 3
                + (
                    0
                    if explore
                    else max([lead.offer.reward for lead in leads], default=0)
                    + (10 if aim else 0)
                    - free_time(p)
                    + 25
                )
            )
        proposal = approaches.encounter(
            w, task, option, journeys.destination(w, task), grounds=key, local_attempt=False
        )
        if not explore and option.score is not None and p.considered.get(label) == proposal.grounds:
            option.excluded = "already reviewed"
            option.score = None
        offers[label] = proposal
    return offers


def consider(w: World, n: str, ask: Ask = disabled, *, submit: Submit) -> None:
    """An occasion to explore a trade, even without an immediate use in mind."""
    p = w.people[n]
    if n == w.player or not can_work(w, n):
        return
    if (link := p.mentorship) and w.day > link.last + 180 and not together(w, n, link.teacher):
        p.mentorship = None
    choices = possibilities(w, n, explore=True)
    if not choices:
        return
    pause = "keep my time free"
    reasons = {
        pause: Alternative(
            reason="An hour of practice would take my time.",
            score=40 + min(50, 10 * p.hunger + 20 * p.thirst),
        ),
        **{label: item.assessment for label, item in choices.items()},
    }
    choice, src = weigh(
        w,
        n,
        "I considered spending an hour on instruction.",
        {label: a.score for label, a in reasons.items() if a.score is not None},
        ask,
        kind="study decision",
        reasons_for=reasons,
        routine=pause,
    )
    if choice != pause:
        approaches.pursue(w, choice, choices[choice], src, ask=ask, submit=submit)


def free_time(p: Person) -> int:
    return 42 + p.hunger * 8 + p.thirst * 20 + max(0, 4 - p.labor) * 10


def interest(teacher: Person, learner: str) -> int:
    return (
        (teacher.traits.get("empathy", 50) + teacher.traits.get("diligence", 50)) // 2
        + int(learner in teacher.known_children) * 15
        + teacher.reputation.get(learner, 0)
    )


def request_lesson(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """The pupil asks directly. A free qualified instructor still chooses a response."""

    n, k, skill = t.actor, t.target, t.item
    if (
        not can_address(w, n, k)
        or t.units != 1
        or skill not in production.TASKS
        or k in w.civic.imprisoned
        or not can_work(w, n)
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
        not can_work(w, k)
        or free_until(w, k, w.at + H) < w.at + H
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
            pause: free_time(q),
            accept: interest(q, n),
        },
        ask,
        kind="study decision",
        causes=(request,),
    )
    if judgment != accept:
        w.emit(
            k,
            "declined",
            f"{k} declined the request.",
            audience=[n, k],
            counterparty=n,
            causes=[request, teacher],
        )
        return
    submit(
        w,
        Task(
            actor=k,
            verb="teach",
            item=skill,
            target=n,
            agreement=p.mentorship.source if p.mentorship and p.mentorship.covers(k, skill) else 0,
            cause=request,
            decision=teacher,
        ),
    )


def reconsider(w: World, practice: Event, ask: Ask) -> None:
    """After a completed lesson both parties may express an interest in continuing.

    This records a preference. It grants neither person any of the other's time.
    """
    n, k, skill = practice.counterparty, practice.actor, practice.skill
    performed = practice.resolution
    if (
        practice.kind != "lesson"
        or not performed
        or not performed.completed
        or performed.attended != {n: H}
        or not together(w, n, k)
    ):
        return
    p, q = w.people[n], w.people[k]
    if p.mentorship and p.mentorship.covers(k, skill):
        p.mentorship.last = w.day
        return
    if (
        w.player in (n, k)
        or p.mentorship
        or p.skills.get(skill, 0)
        >= min(practice.changes["level"], production.potential(p.aptitude.get(skill, 50)))
    ):
        return
    propose = f"ask {k} about continuing to learn {skill}"
    choice, pupil = weigh(
        w,
        n,
        f"I practised {skill} with {k}. I could arrange more lessons or leave it here.",
        {
            "leave it here": free_time(p),
            propose: (p.traits.get("curiosity", 50) + p.aptitude.get(skill, 50)) // 2
            + p.reputation.get(k, 0)
            + 10 * int(p.learned_from.get(skill, 0) > practice.number),
        },
        ask,
        kind="mentoring decision",
        causes=(practice.number, p.learned_from.get(skill, 0)),
    )
    if choice != propose:
        return
    request = w.emit(
        n,
        "mentoring request",
        f"{n} asked {k} about continuing to study {skill}.",
        audience=[n, k],
        counterparty=k,
        skill=skill,
        causes=[practice.number, pupil],
    )
    continue_teaching = f"offer to teach {n} again by arrangement"
    choice, teacher = weigh(
        w,
        k,
        f"After practising {skill}, {n} asked about further lessons.",
        {"keep my time free": free_time(q), continue_teaching: interest(q, n)},
        ask,
        kind="mentoring decision",
        causes=(request, practice.number),
    )
    if choice != continue_teaching:
        w.emit(
            k,
            "declined",
            f"{k} declined to arrange further lessons.",
            audience=[n, k],
            counterparty=n,
            causes=[request, teacher],
        )
        return
    agreed = milestone(
        w,
        n,
        "mentorship",
        f"{n} and {k} want to continue studying {skill} together. Each lesson needs a fresh agreement.",
        k,
        causes=[practice.number, request, teacher],
    )
    p.mentorship = Mentorship(
        teacher=k, skill=skill, since=w.day, last=w.day, practice=practice.number, source=agreed
    )
    w.society.mentorships += 1
