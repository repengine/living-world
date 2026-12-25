"""Applications are proposals. Only the holder of a valid mandate can confer a post."""

from __future__ import annotations

from collections.abc import Iterable

from ..domain import Invalid, content_digest
from ..domain.accounts import cash
from ..domain.deliberation import Prospect
from ..domain.presence import at_service, can_address, capable_adult
from ..domain.state import DAY, Application, H, Post, Task, World
from . import hiring_desk, shift_requests
from .decisions import Ask, weigh
from .hiring_desk import PAPERS as PAPERS
from .hiring_desk import name as name
from .mandates import authority
from .proposals import Submit

VERBS = hiring_desk.BUSINESS


def terms(r: Post) -> str:
    return content_digest(r.model_dump(exclude={"members"}))


def vacancy(w: World, r: Post) -> Prospect:
    """The public offer is independent of an observer's qualifications."""
    payroll = authority(w, r.town, r.public)
    key = r.town if r.public else r.town + " market"
    if not payroll or payroll.limit - payroll.committed < r.wage or cash(w, key) < r.wage:
        raise Invalid("There is no funded post.")
    if len(r.members) >= r.capacity:
        raise Invalid("There is no vacant position.")
    where = r.office
    return Prospect(
        method="apply",
        town=r.town,
        site=w.services[r.town][where],
        service=where,
        issuer=payroll.author,
        skill=r.skill,
        subject=r.name,
        minimum=r.minimum,
        reward=r.wage,
        authority=payroll.signed,
        until=payroll.expires * DAY,
        revision=terms(r),
        terms=f"The {r.name} pays {r.wage} per shift. It requires {r.skill} at level {r.minimum}.",
    )


def incumbent(w: World, n: str, post: Prospect) -> bool:
    return any(
        n in role.members and role.name == post.subject and role.town == post.town
        for role in w.civic.posts
    )


def qualifications(w: World, n: str, post: Prospect) -> str:
    if incumbent(w, n, post):
        return "I already hold that position."
    if not capable_adult(w, post.town, n) or w.people[n].skills.get(post.skill, 0) < post.minimum:
        return "The posted requirements are not met."
    if n == post.issuer:
        return "An official cannot appoint themselves."
    return ""


def opening(w: World, n: str, r: Post) -> tuple[str, int]:
    post = vacancy(w, r)
    if reason := qualifications(w, n, post):
        raise Invalid(reason)
    return post.issuer, post.authority


def vacancies(w: World, town: str) -> list[Prospect]:
    result = []
    for role in w.civic.posts:
        if role.town == town:
            try:
                result.append(vacancy(w, role))
            except Invalid:
                continue
    return result


def notices(w: World, n: str, offers: Iterable[Prospect] | None = None) -> list[Prospect]:
    town = w.people[n].town
    if offers is None:
        offers = vacancies(w, town)
    return [post for post in offers if post.town == town and at_service(w, n, post.service)]


def board(w: World, n: str) -> list[Post]:
    """Only a person who can apply should be offered the action."""
    if n in w.civic.applications:
        return []
    return [
        name(w, post.town, post.subject) for post in notices(w, n) if not qualifications(w, n, post)
    ]


def application(w: World, t: Task) -> Application:
    a = w.civic.applications.get(t.target)
    if (
        not a
        or not a.received
        or t.actor != a.recipient
        or a.expiry <= w.at
        or t.agreement
        and a.event != t.agreement
    ):
        raise Invalid("No current application addressed to you.")
    return a


def check(w: World, t: Task, *, starting: bool = False) -> None:
    """A stale signature, changed terms or changed office requires a fresh application."""
    if t.verb in hiring_desk.SHIFTS:
        shift_requests.check(w, t, starting=starting)
        return
    n = t.actor
    town = w.people[n].town
    if t.verb == "apply":
        r = name(w, town, t.item)
        author, signature = opening(w, n, r)
        if n in w.civic.applications:
            raise Invalid("Withdraw the earlier application first.")
        if starting:
            t.target = author
            t.proof = terms(r)
            t.agreement = signature
        elif (t.proof, t.target, t.agreement) != (terms(r), author, signature):
            raise Invalid("The posting changed before filing.")
    else:
        a = application(w, t)
        r = name(w, town, a.role)
        if not hiring_desk.answerable(w, n, a) or a.office != r.office:
            raise Invalid("The application belongs to a different office.")
        if t.verb == "appoint":
            author, signature = opening(w, t.target, r)
            if (terms(r), author, signature) != (a.terms, n, a.authority):
                raise Invalid("The posting changed. A new application is required.")
        if starting:
            t.agreement = a.event
            t.item = r.name
    if not at_service(w, n, r.office):
        raise Invalid("Bring the papers to the hiring office.")


def consider(w: World, a: Application, ask: Ask, *, submit: Submit) -> None:

    n, k = a.recipient, a.applicant
    r = name(w, a.town, a.role)
    if n == w.player or n in w.tasks or n in w.suspended:
        return
    try:
        check(w, Task(actor=n, verb="appoint", target=k))
    except Invalid:
        return
    official = w.people[n]
    regard = official.reputation.get(k, 0)
    b = official.bonds.get(k)
    if b:
        regard += b.trust - b.resentment
    cause = f"{k} has applied to the {r.name}. The post pays {r.wage} per shift and requires {r.skill}. They report experience at level {a.experience}. "
    cause += "I have doubts about them." if regard < 0 else "I have no outstanding objection."
    decision, src = weigh(
        w,
        n,
        cause,
        {
            "reject": 45,
            "appoint": 35 + official.traits.get("diligence", 50) // 4 + regard + 5 * a.experience,
        },
        ask,
        kind="recruitment decision",
        causes=(a.event, a.received, a.authority),
    )
    submit(w, Task(actor=n, verb=decision, target=k, decision=src, agreement=a.event))


def deliver(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    if t.verb in hiring_desk.SHIFTS:
        shift_requests.deliver(w, t)
        return
    n = t.actor
    p = w.people[n]
    if t.verb == "withdrawal":
        if n not in w.civic.applications or not hiring_desk.here(w, n, w.civic.applications[n]):
            raise Invalid("No outstanding application.")
        a = w.civic.applications.pop(n)
        w.emit(
            n,
            "application withdrawn",
            f"{n} withdrew the application for {a.role}.",
            audience=[n, a.recipient] if a.received and hiring_desk.authorized(w, a) else [n],
            causes=[a.event],
        )
        return
    if t.verb == "quit":
        r = name(w, p.town, t.item)
        if n not in r.members:
            raise Invalid("You do not hold that position.")
        old = r.members.pop(n)
        from .production import trade

        if p.preferred_trade == r.skill:
            p.preferred_trade = ""
        if trade(p.work) == r.skill:
            p.work, p.prior_work = p.prior_work or "job seeker", p.work
        p.preference_source = w.emit(
            n, "resignation", f"{n} left the {r.name}.", public=True, causes=[old]
        )
        return
    if t.verb == "apply":
        r = name(w, p.town, t.item)
        due = w.at + 2 * DAY
        heard = can_address(w, n, t.target)
        src = w.emit(
            n,
            "application",
            f"{n} applied to the {r.name} for {r.wage} coins per completed shift.",
            audience=[n, t.target] if heard else [n],
            causes=[t.agreement],
            until=due,
            urgent=t.target == w.player,
        )
        a = Application(
            applicant=n,
            town=p.town,
            role=r.name,
            recipient=t.target,
            office=r.office,
            site=p.site,
            received=src if heard else 0,
            event=src,
            authority=t.agreement,
            terms=t.proof,
            experience=p.skills.get(r.skill, 0),
            expiry=due,
            reconsider=w.at + H,
        )
        w.civic.applications[n] = a
        consider(w, a, ask, submit=submit)
        return
    a = application(w, t)
    k = a.applicant
    r = name(w, a.town, a.role)
    if not hiring_desk.answerable(w, n, a):
        raise Invalid("The applicant is no longer here to hear the answer.")
    if t.verb == "appoint":
        result = w.emit(
            n,
            "appointment",
            f"{n} appointed {k} to the {r.name} at {r.wage} per completed shift.",
            public=True,
            urgent=k == w.player,
            causes=[a.event, a.received, t.decision],
        )
        r.members[k] = result
        w.people[k].preferred_trade = r.skill
        w.people[k].preference_source = result
        hiring_desk.update(w, k, result, "")
    else:
        reason = f"{n} declined {k}'s application for {r.name}."
        result = w.emit(
            n,
            "application refused",
            reason,
            audience=[n, k],
            causes=[a.event, a.received, t.decision],
            urgent=k == w.player,
        )
        hiring_desk.update(w, k, result, reason)
    del w.civic.applications[k]


def reviews(w: World, ask: Ask, *, submit: Submit) -> None:
    shift_requests.reviews(w, ask, submit=submit)
    for n, a in list(w.civic.applications.items()):
        if a.expiry <= w.at:
            del w.civic.applications[n]
            reason = f"{n}'s application for {a.role} lapsed without an appointment."
            src = w.emit(n, "application lapsed", reason, causes=[a.event])
            hiring_desk.update(w, n, src, reason)
            continue
        new = not a.received and hiring_desk.authorized(w, a)
        if new:
            a.received = w.emit(
                a.recipient,
                "application read",
                f"{a.recipient} read {n}’s application for {a.role}.",
                audience=[a.recipient],
                causes=[a.event],
                until=a.expiry,
                urgent=a.recipient == w.player,
            )
        if new or a.reconsider <= w.at:
            a.reconsider = w.at + H
            consider(w, a, ask, submit=submit)


def release(w: World, n: str) -> None:
    for r in w.civic.posts:
        r.members.pop(n, None)
    w.civic.applications.pop(n, None)
    shift_requests.release(w, n)


def establish(w: World, n: str, skill: str, source: int) -> None:
    from .production import trade

    p = w.people[n]
    if p.preferred_trade == skill and p.preference_source and skill != trade(p.work):
        p.prior_work, p.work = p.work, skill
        w.emit(
            n,
            "livelihood",
            f"{n} began working in {skill}.",
            causes=[p.preference_source, source],
            public=True,
        )
