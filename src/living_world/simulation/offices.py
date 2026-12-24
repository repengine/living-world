"""Eligibility, election and succession to a settlement office."""

from ..domain.presence import capable_adult
from ..domain.state import World
from . import freight, notices


def local(w: World, town: str) -> list[str]:
    return [n for n in w.living() if w.people[n].town == town and n not in w.travel]


def eligible(w: World, town: str) -> list[str]:
    return [n for n in w.living() if capable_adult(w, town, n)]


def officeholder(w: World, town: str, post: str) -> str:
    return w.civic.leaders[town] if post == "chair" else w.economy.markets[town].delegate


def handover(w: World, town: str, post: str, winner: str, source: int) -> None:
    """The public ledger stays in town. No transfer of private cash, cargo or a personal pledge."""
    c = w.civic
    holder = officeholder(w, town, post)
    if holder == winner:
        return
    key = post + " " + town
    last = c.service.get(key, 0)
    record = c.records.get(key, "No recent report.")
    event = w.emit(
        winner or holder,
        "handover",
        f"{town} {post}. {holder or 'Vacant'} → {winner or 'vacant'}. "
        f"The books remain in {town}. {record}",
        town=town,
        site=w.services[town]["council"],
        public=True,
        audience=[],
        causes=[source, last],
    )
    if post == "chair":
        if holder != winner and (terms := w.economy.relief_authority.get(town)):
            terms.revoked = True
        c.leaders[town] = winner
    else:
        freight.handover(w, town, winner, event)
    c.service[key] = event
    c.custody[key] = winner
    if winner and notices.at_office(w, winner, town):
        p = w.people[winner]
        p.readings[key] = record
        if key not in p.known_docs:
            p.known_docs.append(key)
        if p.focus:
            p.focus.next_review = w.day


def succession(w: World, n: str, event: int) -> None:
    c = w.civic
    for town in w.towns:
        for post in ("chair", "delegate"):
            if officeholder(w, town, post) == n:
                elect(w, town, event, post)
    for key, k in c.custody.items():
        if k != n:
            continue
        if title := c.concessions.get(key):
            c.custody[key] = ""
            c.records[key] = f"The {title.name} has no commander. Its crew may nominate a successor."
            title.authority = w.emit(
                n,
                "vacancy",
                c.records[key],
                town=title.town,
                site=w.services[title.town]["council"],
                public=True,
                causes=[event],
            )
        else:
            c.custody[key] = w.society.estates.get(n, "")
    c.imprisoned.pop(n, None)
    c.sentences.pop(n, None)
    w.appeals.pop(n, None)


def willing_candidate(w: World, n: str, post: str) -> bool:
    """The burden of a second office raises the threshold for accepting it."""
    p = w.people[n]
    other = officeholder(w, p.town, "chair" if post == "delegate" else "delegate")
    burden = 25 * int(other == n) + 10 * int(p.hunger >= 3)
    return (
        n != w.player
        and p.health >= 30
        and p.traits.get("ambition", 50) + p.traits.get("diligence", 50) >= 90 + burden
    )


def elect(w: World, town: str, source: int, post: str = "chair", volunteer: str = "") -> None:
    """Vacancy or successful recall. Only a self-nomination can place the player on a slate."""
    c = w.civic
    residents = eligible(w, town)
    incumbent = officeholder(w, town, post)
    if not residents and not incumbent:
        # A vacant office cannot call its own election. The weekly review
        # will try again when someone becomes eligible or moves back.
        return
    choices = [
        n for n in residents if n != incumbent and (n == volunteer or willing_candidate(w, n, post))
    ]
    counts = dict.fromkeys(choices, 0)
    if choices:
        for n in residents:
            if n == w.player:
                if n == volunteer and n in choices:
                    counts[n] += 1
                continue

            def score(k: str, n: str = n) -> int:
                p = w.people[k]
                b = w.people[n].bonds.get(k)
                regard = b.trust + b.respect - b.resentment if b else 0
                return (
                    regard
                    + w.people[n].reputation.get(k, 0)
                    + 8 * p.skills.get("trade" if post == "delegate" else "service", 0)
                    + p.traits.get("diligence", 50) // 4
                    + min(25, p.age // 2)
                    + int(p.home == w.people[n].home) * 6
                )

            counts[max(choices, key=score)] += 1
    winner = max(counts, key=counts.__getitem__) if counts and max(counts.values()) else ""
    if post == "chair":
        c.mandate[town] = min(95, 40 + 50 * counts.get(winner, 0) // max(1, len(residents)))
    result = (
        f"{winner} accepts the {post} post with {counts[winner]} votes in {town}."
        if winner
        else f"No one takes the vacant {post} post in {town}."
    )
    vote = w.emit(
        winner or incumbent,
        "election",
        result,
        town=town,
        site=w.services[town]["council"],
        public=True,
        audience=[],
        causes=[source],
        changes=counts,
    )
    handover(w, town, post, winner, vote)
