"""Private longer-term aims. A person can defer them without breaking a promise."""

from __future__ import annotations

from typing import Literal

from ..domain import DAY, Invalid
from ..domain.deliberation import Alternative, Comparison, reasons_for_review
from ..domain.development import end
from ..domain.expectations import satisfying_work
from ..domain.impressions import Influence
from ..domain.intentions import Ambition, Stage
from ..domain.perception import demand
from ..domain.presence import can_work, free_listener, together
from ..domain.state import H, Person, Task, World
from . import letterwriting, mandates, methods, production, workshop
from .attendance import free_until
from .decisions import Ask, Question, decide, disabled, reasons
from .proposals import Submit

QUIET = "keep the life I have"
URGENT = "attend to immediate needs"
NO_PROPOSAL = "continue without another plan"


def wants_independence(p: Person) -> bool:
    if "independence" in p.development.aims:
        return False
    t = p.traits
    autonomy = t.get("independence", 50)
    return (
        p.arrears >= 5
        and autonomy >= 40
        or autonomy >= 80
        and t.get("ambition", 50) > 65
        and p.coins >= 12
    )


def opportunities(w: World, p: Person, considered: dict[str, Alternative]) -> list[Ambition]:
    """Reasons to begin, as distinct from reasons to continue. All evidence is personal."""
    d = p.development
    t = p.traits
    role = production.trade(p.work)
    result: list[Ambition] = []
    if p.debts:
        k = max(p.debts, key=p.debts.__getitem__)
        result.append(
            Ambition(
                interest="solvency",
                subject=k,
                target=p.debts[k],
                wish=f"clear my debt of {p.debts[k]} coins to {k}",
                motive=f"I owe {k} money.",
                priority=42 + t.get("honesty", 50) // 3 + min(30, p.debts[k]),
            )
        )
    reserve = 12 + min(12, 3 * len(p.known_children)) + int(w.season in {"winter", "autumn"}) * 6
    if (
        p.age >= 16
        and p.coins < reserve
        and (p.arrears or p.coins < 6 or p.traits.get("risk", 50) < 40)
    ):
        result.append(
            Ambition(
                interest="savings",
                subject="purse",
                target=reserve,
                wish=f"build a reserve of {reserve} coins from my earnings",
                motive=f"I have {p.coins} coins. My work may be interrupted.",
                priority=53 + min(25, p.arrears + reserve - p.coins) + (100 - t.get("risk", 50)) // 8,
            )
        )
    interest = t.get("curiosity", 50) + t.get("ambition", 50)
    valid: dict[str, int] = {}
    for skill in dict.fromkeys([role, *p.practice, *p.skills]):
        level = p.skills.get(skill, 0)
        talent = p.aptitude.get(skill, 50)
        if skill not in production.TASKS or level >= production.potential(talent):
            continue
        example = p.practice.get(skill)
        if not example and not level:
            continue
        familiarity = min(6, example.count) if example else 0
        valid[skill] = (
            (interest + d.faculties.creativity) // 4
            + talent // 7
            + familiarity
            + int(skill == role) * 3
            + d.inclination("skill in " + skill, w.day)
        )
    # A method someone has actually returned to is worth comparing even
    # for those who seldom seek novelty. Desire belongs in the ranking.
    practiced = {k for k in valid if (seen := p.practice.get(k)) and seen.count > 1}
    if interest < 112:
        valid = {k: v for k, v in valid.items() if k in practiced}
    if valid:
        skill = max(valid, key=valid.__getitem__)
        level = p.skills.get(skill, 0)
        result.append(
            Ambition(
                interest="mastery",
                subject=skill,
                target=level + 1,
                wish=f"improve at {skill} beyond my present level {level}",
                motive=f"I have experience of {skill} and want to learn more.",
                priority=valid[skill],
            )
        )
    if wants_independence(p) and (proposal := independent_work(w, p, considered)):
        result.append(proposal)
    ties: dict[str, int] = {}
    for k, b in p.bonds.items():
        gap = w.day - p.contacts.get(k, max(b.last_day, p.household_since))
        if gap < 28 or k in p.losses or b.resentment > 12 or p.refusal_until.get(k, 0) > w.day:
            continue
        attachment = b.affection + b.trust // 3 + b.gratitude // 4
        if attachment < 20 and k not in p.known_children and k != p.known_partner:
            continue
        ties[k] = (
            t.get("sociability", 50) // 3
            + attachment // 2
            + min(25, gap // 3)
            + d.inclination("relationship with " + k, w.day)
        )
    if ties:
        other = max(ties, key=ties.__getitem__)
        result.append(
            Ambition(
                interest="companionship",
                subject=other,
                wish=f"spend time with {other} or exchange letters",
                motive=f"I miss {other}. It has been at least four weeks.",
                priority=ties[other],
            )
        )
    return [
        a
        for a in result
        if (a.priority >= 57 or a.interest == "mastery" and a.subject in practiced)
        and a.interest not in d.aims
        and not any(
            b.interest == a.interest
            and b.subject == a.subject
            and (
                w.day - b.end_day < (91 if b.stage == "abandoned" else 60)
                or b.stage == "fulfilled"
                and b.interest == "independence"
                and not p.arrears
            )
            for b in d.former
        )
    ]


def independent_work(w: World, p: Person, considered: dict[str, Alternative]) -> Ambition | None:
    """A hoped-for yield can be wrong. Only work at the site can establish it."""

    def description(skill: str) -> str:
        return f"make goods from {skill} on my own account twice"

    motive = f"I am owed {p.arrears} coins." if p.arrears else "I can afford to try working for myself."
    role = production.intention(p)
    proposals: dict[str, int] = {}
    excluded: dict[str, Alternative] = {}
    for lead in methods.explore(w, p.name, excluded=excluded):
        b = lead.batch
        skill = b.skill
        name = description(skill)
        leads = demand(w, p.name, b.outputs)
        basis = sorted({*lead.evidence, *leads})
        if not lead.candidate(p.arrears):
            considered[name] = Alternative(
                reason=motive,
                method=skill,
                basis=basis,
                excluded="I have no experience that would make this a livelihood.",
            )
            continue
        practice = p.practice.get(skill)
        familiarity = min(5, practice.count) if practice else 0
        inclination = p.development.inclination("skill in " + skill, w.day)
        proposals[skill] = (
            4 * b.rank
            + min(6, 3 * len(leads))
            + familiarity
            + inclination
            + int(skill == role) * 3
            + p.aptitude.get(skill, 50) // 10
            - b.hours
        )
        purpose = " Someone has asked for what I can make." if leads else ""
        considered[name] = Alternative(
            method=skill,
            reason=f"{motive} I have rank {b.rank} and expect a shift of {b.hours} hours.{purpose}",
            basis=basis,
        )
    for skill, option in excluded.items():
        option.method = skill
        option.reason = motive
        considered[description(skill)] = option
    if not proposals:
        return None
    skill = max(proposals, key=proposals.__getitem__)
    for other in proposals:
        if skill != other:
            considered[description(other)].excluded = f"I prefer {skill} for my own work."
    wish = description(skill)
    return Ambition(
        interest="independence",
        subject=skill,
        target=2,
        wish=wish,
        motive=considered[wish].reason,
        priority=p.traits.get("independence", 50) // 2 + 24 + min(30, p.arrears),
    )


def obstacle(w: World, p: Person, a: Ambition) -> str:
    """A change in circumstances can justify retirement, never retroactive success."""
    if a.subject in p.losses:
        a.review_event = p.losses[a.subject]
        return f"I learned that {a.subject} died."
    if a.interest == "solvency" and a.subject not in p.debts:
        return "The debt is no longer mine to settle."
    if a.interest == "companionship":
        b = p.bonds.get(a.subject)
        if b and b.resentment > 20:
            return "I no longer want to seek their company."
        if a.attempts >= 2 and w.day >= a.next_step:
            return "I tried twice and we did not meet or exchange letters."
    if (
        a.interest == "independence"
        and p.arrears == 0
        and p.traits.get("independence", 50) < 70
        and a.progress == 0
    ):
        return "The unpaid wages have been settled. I prefer a regular income."
    if a.interest == "mastery":
        effort = p.practice.get(a.subject)
        if effort:
            a.review_event = effort.latest
            if effort.count - a.baseline >= 30:
                a.obstacle = "Repeating this work has stopped helping me learn."
                if (
                    w.day - a.started >= 182
                    and p.traits.get("diligence", 50) + p.traits.get("curiosity", 50) < 125
                ):
                    return "Two seasons of familiar work brought no improvement. I want to use my time differently."
        if (
            w.day - a.started >= 91
            and (not effort or effort.last_at // DAY + 60 < w.day)
            and production.trade(p.work) != a.subject
        ):
            return "I no longer have occasion to practise this trade."
    return ""


def available_step(w: World, p: Person, a: Ambition) -> str:
    """Conservative evidence. Interest alone grants neither time nor a willing partner."""
    n = p.name
    if a.next_step > w.day or not can_work(w, n) or n in w.journeys:
        return ""
    until = free_until(w, n, (w.day + 1) * DAY)
    if a.interest == "mastery":
        b = workshop.trial_batch(w, n, a.subject)
        if b and w.at + b.hours * H <= until:
            return "experiment"
    elif a.interest == "independence":
        b = production.plan(w, n, a.subject, n, anticipate=True)
        if b and b.outputs and w.at + b.hours * H <= until and methods.here(w, b):
            return "work"
    return ""


def comparison(
    w: World,
    p: Person,
    goals: list[Ambition],
    considered: dict[str, Alternative],
    scores: dict[str, int],
    routine: str,
    urgent: bool,
    judgment: Literal["local", "retained", "policy"],
    satisfactory: list[int],
) -> Comparison:
    options = {k: v for k, v in considered.items() if v.excluded}
    for a in goals:
        evidence = [a.origin, a.latest, a.review_event]
        if proposal := considered.get(a.wish):
            evidence.extend(proposal.basis)
        if a.interest in {"mastery", "independence"} and (work := p.practice.get(a.subject)):
            evidence.append(work.latest)
        if b := p.bonds.get(a.subject):
            evidence.append(b.last)
        options[a.wish] = Alternative(
            reason=a.motive,
            action=available_step(w, p, a) if a.interest in scores else "",
            method=a.subject
            if a.interest == "independence" or a.interest == "mastery" and a.interest in scores
            else "",
            basis=sorted(set(i for i in evidence if i)),
            score=None if urgent else scores.get(a.interest),
            excluded="urgent needs" if urgent else a.obstacle if a.interest not in scores else "",
        )
    options[routine] = Alternative(
        method=production.intention(p) if satisfactory else "",
        basis=satisfactory,
        reason="I need relief."
        if urgent
        else f"I chose {production.intention(p)} over other work and got what I wanted on {len(satisfactory)} different days."
        if satisfactory
        else "Preserve time for my existing routine."
        if goals
        else "No other aim reached consideration.",
        score=scores[""],
    )
    return Comparison(
        satisfactions=satisfactory,
        options=options,
        choice=p.development.choice,
        routine=routine,
        urgent=urgent,
        judgment=judgment,
    )


def priorities(
    w: World, p: Person, eligible: list[Ambition], satisfactory: list[int]
) -> dict[str, int]:
    """Compare a new wish against current ones before limiting simultaneous pursuit."""
    d = p.development
    scores: dict[str, int] = {}
    for a in eligible:
        if a.paused(w.day):
            continue
        appeal = a.priority + 6 * int(a.interest == d.priority) + min(12, 4 * a.progress)
        if a.interest == "solvency" and p.coins <= 5:
            appeal -= 25
        if a.interest == "companionship":
            appeal += p.grief // 3
        if a.interest == "mastery":
            appeal += d.inclination("skill in " + a.subject, w.day) - 14 * int(bool(a.obstacle))
        if a.interest == "savings":
            appeal += max(0, 8 - p.coins) * 2
        scores[a.interest] = appeal
    quiet = 34 + (100 - p.traits.get("ambition", 50)) // 4 + int(p.age > 60) * 9
    if p.health < 65 or p.grief:
        quiet += 12
    scores[""] = quiet + len(satisfactory) * (1 + (100 - p.traits.get("risk", 50)) // 25)
    return scores


def assess(w: World, n: str, ask: Ask) -> None:
    p = w.people[n]
    d = p.development
    if (
        n == w.player
        or not p.alive
        or p.away
        or p.age < 12
        or n in w.travel
        or n in w.suspended
        or n in w.tasks
    ):
        return
    recent = reasons_for_review(w, n, aims=True)
    urgent = p.hunger >= 3 or p.thirst >= 2 or p.health < 40
    returning = any(a.stage == "suspended" and not a.paused(w.day) for a in d.aims.values())
    if (
        not recent
        and not returning
        and (d.reviewed == w.day or d.due > w.day and urgent == (d.choice == URGENT))
    ):
        return
    if not recent and d.reviewed < 0 and w.day < 1 + p.identity % 7 and not urgent and not d.trigger:
        return
    was = d.choice
    before = {k: a.stage for k, a in d.aims.items()}
    for a in list(d.aims.values()):
        reason = obstacle(w, p, a)
        if reason:
            end(w, p, a, reason)
    considered: dict[str, Alternative] = {}
    new = opportunities(w, p, considered) if not urgent and n not in w.civic.imprisoned else []
    proposed = sorted(new, key=lambda a: -a.priority)
    eligible = [*d.aims.values(), *proposed]
    satisfactory = satisfying_work(p, production.intention(p), w.day) if not urgent else []
    scores = priorities(w, p, eligible, satisfactory)
    quiet = scores[""]
    ranked = sorted(scores, key=lambda key: -scores[key])
    winner = ranked[0] if not urgent else ""
    titles: dict[str, str] = {a.interest: a.wish for a in eligible}
    routine = URGENT if urgent else QUIET if len(ranked) > 1 else NO_PROPOSAL
    labels = {k: titles[k] if k else routine for k in ranked}
    local = False
    # Prioritize voluntary, consequential changes. No repeated call about unchanged options.
    key = repr(
        (
            sorted(labels.items()),
            tuple(sorted(k for k in scores if scores[k] >= quiet)),
            p.coins < 6,
            p.arrears > 0,
            p.health < 65,
            bool(p.grief),
        )
    )
    if (
        w.local
        and not urgent
        and len(ranked) > 1
        and key != d.local
        and (abs(scores[winner] - scores[ranked[1]]) <= 8 or bool(was and proposed and d.aims))
    ):
        q = Question(
            role="judgment",
            actor=n,
            goal="Choose what matters most to me for the next few weeks. I may keep my life as it is.",
            facts=[
                f"I am {p.age} and work as a {p.work}. I have {p.coins} coins. I am owed {p.arrears}.",
                *reasons(p, w.day),
                *(a.motive for a in proposed),
                *(a.obstacle for a in d.aims.values() if a.obstacle),
            ],
            options=[labels[k] for k in ranked],
        )
        winner = ranked[decide(w, ask, q).choice - 1]
        d.local = key
        local = True
    elif w.local and not urgent and key == d.local and was in labels.values():
        winner = next(k for k in labels if labels[k] == was)
    if winner:
        for a in proposed:
            if a.interest == winner or (len(d.aims) < 3 and scores[a.interest] >= quiet + 10):
                d.aims[a.interest] = a
    d.choice = labels[winner]
    d.priority = winner
    d.reviewed = w.day
    d.due = w.day + (5 if urgent else 28 if d.aims else 56)
    if not urgent and not winner:
        if d.settled_since < 0:
            d.settled_since = w.day
    else:
        d.settled_since = -1
    # Attention limits simultaneous pursuit, never awareness of a new possibility.
    active = [winner] if winner else []
    if winner:
        active.extend(
            k for k in ranked if k in d.aims and k != winner and scores[k] + 20 >= scores[winner]
        )
    stages: dict[str, Stage] = {}
    for a in d.aims.values():
        if a.paused(w.day):
            stages[a.interest] = "suspended"
            d.due = min(d.due, a.next_step)
        else:
            stages[a.interest] = "active" if a.interest in active[:3] else "deferred"
    review = comparison(
        w,
        p,
        eligible,
        considered,
        scores,
        routine,
        urgent,
        "local"
        if local
        else "retained"
        if w.local and key == d.local and was == d.choice
        else "policy",
        satisfactory,
    )
    if (
        not local
        and not recent
        and d.review == review
        and before == stages
        and d.trigger <= d.source
        and all(a.origin for a in d.aims.values())
    ):
        return
    evidence = [
        *recent,
        d.source,
        d.trigger,
        p.formation,
        p.illness_source,
        p.danger_event,
        *[x.event for x in d.feeling(w.day)[:2]],
    ]
    src = w.emit(
        n,
        "personal review",
        f"{n} decided to {d.choice}. " + " ".join(a.motive for a in proposed if a.interest in d.aims),
        causes=evidence,
        changes=review.scores,
        comparison=review,
        audience=[],
        channel="inference",
        choice=d.choice,
    )
    d.source = src
    d.review = review
    _adopt(w, p, stages)
    if p.focus and (was != d.choice or before != stages):
        p.focus.next_review = w.day


def _adopt(w: World, p: Person, stages: dict[str, Stage]) -> None:
    d = p.development
    for a in d.aims.values():
        if not a.origin:
            a.origin = d.source
            a.started = w.day
            if a.interest == "mastery" and a.subject in p.practice:
                a.baseline = p.practice[a.subject].count
            a.next_step = w.day
        elif a.stage != stages[a.interest] or a.interest == d.priority:
            a.reconsidered = d.source
        stage = stages[a.interest]
        why = a.motive
        if stage == "deferred":
            why = f"I need to {d.choice} first."
        elif a.stage == "suspended" and stage == "active":
            why = f"I reconsidered after the interruption. {a.motive}"
        if a.stage == "suspended" and stage != "suspended":
            a.obstacle = ""
        a.record(stage, d.source, w.day, why)


def contact(w: World, n: str, *, submit: Submit, ask: Ask = disabled) -> None:
    """Renew a particular attachment. A sent message alone does not satisfy the wish."""

    from .relationships import find

    p = w.people[n]
    prior = p.development.aims.get("companionship")
    if (
        prior
        and prior.stage == "suspended"
        and n != w.player
        and can_work(w, n)
        and n not in w.journeys
        and n not in w.suspended
    ):
        k = prior.subject
        if (
            prior.paused(w.day)
            and p.refusal_until.get(k, 0) <= w.day
            and k not in p.losses
            and free_listener(w, n, k)
        ):
            prior.review_event = w.emit(
                n,
                "opportunity",
                f"I can now ask {k} in person.",
                causes=[prior.review_event],
                audience=[n],
            )
            prior.next_step = w.day
        if not prior.paused(w.day):
            assess(w, n, ask)
    a = p.development.active("companionship")
    if (
        not a
        or n == w.player
        or w.day < a.next_step
        or a.attempts >= 2
        or not can_work(w, n)
        or n in w.suspended
        or n in w.journeys
    ):
        return
    k = a.subject
    if find(w, n, k) or p.refusal_until.get(k, 0) > w.day or k in p.losses or k in p.awaiting:
        return
    if together(w, n, k):
        if not free_listener(w, n, k):
            return
        task = Task(actor=n, verb="visit", target=k, cause=a.origin)
    elif k in p.addresses:
        text = f"I miss our time together. How have you been? I am in {p.town}."
        task = Task(actor=n, verb="write", item=text, target=k, decision=a.origin)
        why = letterwriting.consider(w, task, a.priority, a.motive, submit=submit, ask=ask)
        if why and why != "could not start":
            a.obstacle = why
            a.next_step = w.day + 2
        return
    else:
        a.obstacle = "I have no way to reach them today."
        a.next_step = w.day + 7
        return
    try:
        submit(w, task)
    except Invalid as exc:
        a.obstacle = str(exc)
        a.next_step = w.day + 2
        return


def preferences(
    w: World,
    p: Person,
    options: dict[str, tuple[int, str]],
    role: str,
    *,
    influences: dict[str, list[Influence]] | None = None,
) -> None:
    """Leave all ordinary fallback options. Personal aims change how they are valued."""
    d = p.development
    day = w.day

    def weigh(job: str, issue: str, factor: int = 1, *, downside: bool = False) -> int:
        prior = d.outlook.get(issue)
        if not prior:
            return 0
        effect = prior.influence(issue, day, factor)
        # The regular wage already assumes payment in full.
        if downside and effect.points > 0:
            return 0
        if influences is not None and effect.points:
            influences.setdefault(job, []).append(effect)
        return effect.points

    if a := d.active("independence"):
        options["own " + a.subject] = (
            37 + p.traits.get("independence", 50) // 4 + min(20, p.arrears),
            a.wish,
        )
    for job, (value, reason) in list(options.items()):
        if job in {"rest", "lease"}:
            continue
        skill = job.removeprefix("own ")
        if skill == job:
            payer, _ = mandates.wage(w, p.name, skill)
            conditions = weigh(job, "pay from " + payer, 2, downside=True)
            value += conditions
            if conditions < 0:
                reason += ", though I have had trouble getting paid"
            if d.active("savings") or d.active("solvency"):
                value += 6
        if (a := d.active("mastery")) and skill == a.subject:
            value += 10 if d.priority == "mastery" and not a.obstacle else 5
            reason += ", a chance to " + a.wish
        if skill == role:
            value += weigh(job, "skill in " + role)
        options[job] = (value, reason)
    if "rest" in options and (
        p.grief
        or d.review
        and d.review.content
        and d.review.options[d.review.routine].method == role
        and p.coins >= 24
        and satisfying_work(p, role, w.day)
    ):
        value, reason = options["rest"]
        options["rest"] = (value + max(p.grief // 3, 8), reason)
