"""Who may act for an employer, under what post, term and spending limit."""

from ..domain import Invalid, content_digest
from ..domain.accounts import cash
from ..domain.presence import at_service, capable_adult, free_listener
from ..domain.resources import Allowance, Batch
from ..domain.state import Post, World


def signer(w: World, town: str, public: bool) -> str:
    return w.civic.leaders.get(town, "") if public else w.economy.markets[town].delegate


def term(w: World, town: str, n: str, days: int) -> Allowance:
    budget = days * 5 * sum(p.town == town and p.alive and not p.away for p in w.people.values())
    return Allowance(author=n, expires=w.day + days, limit=budget)


def founding_terms(w: World, town: str, n: str, public: bool = False) -> None:
    """Pre-existing posts have the same finite terms as a new authorization."""
    payer = town if public else town + " market"
    w.economy.hiring[payer] = term(w, town, n, 30)


def at_desk(w: World, town: str, n: str, public: bool) -> bool:
    return (
        signer(w, town, public) == n
        and capable_adult(w, town, n)
        and n not in w.tasks
        and at_service(w, n, "council" if public else "market")
    )


def mandate(w: World, town: str, n: str, public: bool) -> str:
    if not at_desk(w, town, n, public):
        raise Invalid("Only the present officeholder can sign for this account.")
    return town if public else town + " market"


def renew(w: World, town: str, n: str, days: int = 30, *, public: bool = False) -> None:
    """Contracted pay is separate from trade, procurement and public relief."""
    payer = mandate(w, town, n, public)
    if not 1 <= days <= 30:
        raise Invalid("Choose between one and thirty days of paid shifts.")
    h = term(w, town, n, days)
    h.signed = w.emit(
        n,
        "payroll terms",
        f"{n} posts {days} days of shifts for {payer}, up to {h.limit} coins.",
        town=town,
        public=True,
        changes={"limit": h.limit, "expires": h.expires},
    )
    w.economy.hiring[payer] = h


def revoke(w: World, town: str, n: str, public: bool = False) -> None:
    payer = mandate(w, town, n, public)
    h = w.economy.hiring.get(payer)
    if not h or h.revoked or h.expires <= w.day:
        raise Invalid("There is no open hiring authority.")
    h.revoked = True
    w.emit(
        n,
        "payroll terms",
        f"{n} closes new shifts for {payer}. Existing wages still stand.",
        town=town,
        public=True,
        causes=[h.signed],
    )


def authority(w: World, town: str, public: bool = False) -> Allowance | None:
    h = w.economy.hiring.get(town if public else town + " market")
    if (
        not h
        or h.revoked
        or h.author != signer(w, town, public)
        or h.expires <= w.day
        or h.committed >= h.limit
    ):
        return None
    return h


def position(w: World, town: str, skill: str) -> Post | None:
    return next((r for r in w.civic.posts if r.town == town and r.skill == skill), None)


def member(w: World, n: str, skill: str) -> bool:
    r = position(w, w.people[n].town, skill)
    return bool(r and n in r.members)


def authorization(w: World, n: str, skill: str, account: str = "") -> str | None:
    """A restricted duty applies to every sponsor. A post on one payroll binds only its work."""
    town = w.people[n].town
    post = position(w, town, skill)
    if post is None or (post.scope == "payroll" and account and account != town + " market"):
        return ""
    if n not in post.members:
        return None
    # Preserve the agreed wage if terms for new applicants change, but never
    # transfer a shift to a replacement appointment or issuing institution.
    return content_digest([town, post.name, post.skill, post.scope, post.public, n, post.members[n]])


def authorized(w: World, n: str, skill: str) -> bool:
    """Screening a local payroll offer before a particular batch is quoted."""
    return authorization(w, n, skill) is not None


def holds(w: World, b: Batch) -> bool:
    return b.appointment == authorization(w, b.worker, b.skill, b.account)


def wage(w: World, n: str, skill: str) -> tuple[str, int]:
    p = w.people[n]
    town = p.town
    key = town + " market"
    if role := position(w, town, skill):
        return (town if role.public else key), role.wage
    payer = key
    due = 3 + int(p.skills.get(skill, 0) > 0) + int(p.skills.get(skill, 0) >= 3)
    # As the local purse runs low the merchant offers a smaller wage. A day of work
    # already promised is still paid or carried in arrears.
    if skill in {"service", "haul", "trade"}:
        if w.treasury[town] > 600 and w.civic.leaders.get(town):
            payer = town
        elif cash(w, key) < 100:
            due = min(due, 3)
    if payer == key and cash(w, key) < 100:
        due = max(2, due - 1)
    if p.age < 18:
        due -= 1
    return payer, due


def meals(w: World, town: str, n: str, agent: str, limit: int, *, withdraw: bool = False) -> None:
    """Offer one named person a spending power. They choose whether to use it."""
    mandate(w, town, n, True)
    previous = w.economy.relief_authority.get(town)
    if withdraw:
        if not previous or previous.revoked or previous.expires <= w.day:
            raise Invalid("There is no open relief budget.")
        previous.revoked = True
        w.emit(
            n, "relief terms", f"{n} closed the relief budget.", causes=[previous.signed], public=True
        )
        return
    if not (
        0 < limit <= cash(w, town) and capable_adult(w, town, agent) and free_listener(w, n, agent)
    ):
        raise Invalid("A present eligible deputy and a budget within the available funds are required.")
    source = w.emit(
        n,
        "relief terms",
        f"{n} authorized {agent} to release up to {limit} public coins for meals until midnight.",
        audience=[n, agent],
        changes={"limit": limit},
        causes=[previous.signed if previous else 0],
    )
    w.economy.relief_authority[town] = Allowance(
        author=n, agent=agent, signed=source, expires=w.day + 1, limit=limit
    )


def meal_budget(w: World, town: str) -> Allowance | None:
    terms = w.economy.relief_authority.get(town)
    if terms and terms.author == signer(w, town, True) and not terms.revoked and terms.expires > w.day:
        return terms
    return None
