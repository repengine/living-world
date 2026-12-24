"""Civic action, contested supplies, law and livelihoods."""

from .campaign import Report, Turn, World, resolve
from .domain import DAY, Invalid
from .mechanics import draw


def credit(w: World, t: Turn, person: str, amount: str, repay: bool) -> None:
    pc = w.pc
    other = w.people[person]
    debt = pc.debts.get(person, 0)
    if repay:
        if not debt or pc.coins < debt:
            raise Invalid("Choose an outstanding debt you can repay in full.")
        pc.coins -= debt
        other.coins += debt
        del pc.debts[person]
        other.tie(w.player).feelings["trust"] = "repaid a loan"
        t.emit(w, "LoanRepaid", f"You pay {person} the last of the {debt} {w.currency} you owed.")
        return
    if not amount.isdecimal() or len(amount) > 2 or not 1 <= int(amount) <= 5:
        raise Invalid("Ask for a loan of one to five currency units.")
    value = int(amount)
    if debt:
        raise Invalid("Repay your existing debt first.")
    tie = other.tie(w.player)
    if (
        other.age < 18
        or other.coins < value + 3
        or tie.feelings.get("trust") not in ("kept a promise", "repaid a loan", "willing to help")
        or "resentment" in tie.feelings
    ):
        t.emit(w, "LoanDeclined", f"{person} declines to lend you money.")
        return
    pc.debts[person] = value
    other.coins -= value
    pc.coins += value
    t.emit(
        w,
        "LoanMade",
        f"{person} lends you {value} {w.currency}. You agree to repay the full amount in person.",
    )


def settle_estate(w: World, name: str, heir: str | None) -> None:
    deceased = w.people[name]
    for creditor, balance in sorted(deceased.debts.items()):
        paid = min(balance, deceased.coins)
        w.people[creditor].coins += paid
        deceased.coins -= paid
    deceased.debts.clear()
    for borrower, p in w.people.items():
        loan = p.debts.pop(name, 0)
        if loan and heir and borrower != heir:
            p.debts[heir] = p.debts.get(heir, 0) + loan
            if heir not in p.known:
                p.known.append(heir)


def notice(w: World, t: Turn, kind: str, source: str, text: str) -> None:
    w.news.append(Report(claim=text, source=source, when=w.at, status="reported"))
    t.emit(w, kind, text, source, [])


def complete_project(w: World, t: Turn, name: str) -> None:
    g = w.groups[name]
    g.finished = True
    place = w.places[g.site]
    if w.dispute and w.dispute.sponsor == name:
        place.detail = place.detail.replace(w.dispute.old_detail, g.project, 1)
    else:
        place.detail += " " + g.project
    notice(w, t, "PublicNotice", name, g.project)


def mediate(w: World, t: Turn) -> None:
    d = w.dispute
    assert d and w.can_mediate()
    sponsor = w.groups[d.sponsor]
    other = w.groups[d.opponent]
    if not other.supply:
        raise Invalid("The other institution needs supplies to settle the dispute.")
    other.supply -= 1
    d.mediated = True
    sponsor.progress = max(10, sponsor.progress)
    complete_project(w, t, d.sponsor)
    w.pc.achievements.append(w.craft)
    t.emit(
        w,
        "Settlement",
        f"You give up a paid shift to present the inspection. {d.opponent} releases the spare parts to {d.sponsor}. {sponsor.project}",
    )


def investments(w: World, t: Turn, bids: dict[str, int]) -> None:
    # Everyone bids against one supply. Settle scarce capacity by rotating priority.
    names = sorted(bids)
    if not names:
        return
    shift = w.lived_days % len(names)
    order = names[shift:] + names[:shift]
    supply = w.stock
    for n in order:
        g = w.groups[n]
        spend = min(g.funds, bids[n], supply, max(0, 10 - g.progress))
        supply -= spend
        g.funds -= spend
        g.progress += spend
        t.emit(w, "FactionDecision", f"{n} commits {spend}.", n, [])
        if g.progress >= 10:
            complete_project(w, t, n)
    w.stock = min(24, supply + draw(w, "background", 6))
    w.prices["shift"] = 4 if w.stock <= 4 else 3


def policy(w: World, t: Turn, votes: dict[str, int]) -> None:
    """A completed project leaves an institution with a continuing public role."""
    names = sorted(votes)
    if not names:
        return
    start = (w.lived_days // 7) % len(names)
    for n in names[start:] + names[:start]:
        g = w.groups[n]
        vote = votes[n]
        decision = "keeps its reserves"
        if vote == 1 and g.funds >= 2 and w.stock and g.supply < 6:
            g.funds -= 2
            g.supply += 1
            w.stock -= 1
            decision = "buys supplies on the open market"
        elif vote == 2 and g.supply and w.stock < 24:
            g.supply -= 1
            w.stock += 1
            g.morale = min(4, g.morale + 1)
            w.prices["rent"] = max(4, w.prices["rent"] - 1)
            decision = "opens its stores to local families"
        elif vote == 3 and g.funds >= 5:
            g.vacancy = w.at + DAY * 7
            decision = f"offers one shift at {g.site} for five {w.currency}"
        if g.decision != decision and vote and decision != "keeps its reserves":
            notice(w, t, "PublicNotice", n, f"{n} {decision}.")
        g.decision = decision
        t.emit(w, "FactionDecision", f"{n} {decision}.", n, [])


def contract(w: World, t: Turn, name: str) -> None:
    g = w.groups[name]
    if g.vacancy < w.at or g.funds < 5 or g.site != w.pc.place:
        raise Invalid("This shift is unavailable. Check the workplace and the posting date.")
    g.vacancy = 0
    g.funds -= 5
    w.pc.coins += 5
    g.morale = min(4, g.morale + 1)
    t.emit(w, "Contract", f"You complete a shift for {name} and take home five {w.currency}.")


def monthly(w: World, t: Turn) -> None:
    # Conditions in the wider region are only heard through dated bulletins.
    if w.lived_days % 30:
        return
    shipment = draw(w, "background", 4)
    w.stock = shipment * 5
    w.prices["rent"] = 8 if shipment == 1 else 5
    w.prices["shift"] = 4 if shipment == 1 else 3
    for g in w.groups.values():
        g.funds += shipment
        g.morale = max(0, min(4, g.morale + (1 if shipment >= 3 else -1)))
    source = next(iter(w.groups))
    text = [
        "A shipment has failed to arrive. Landlords raise rents and the yards need extra hands.",
        "A convoy arrived late. The market is opening again.",
        "Fresh supplies fill the warehouses.",
        "Traders have brought in a surplus this month.",
    ][shipment - 1]
    notice(w, t, "MarketReport", source, text)
    if w.pc.business:
        change = shipment * 2 - 3
        w.pc.coins = max(0, w.pc.coins + change)
        t.emit(
            w,
            "Business",
            f"{w.pc.business} closes the month with a balance change of {change:+} {w.currency}.",
        )


def witness(w: World, t: Turn, subject: str, report: str) -> None:
    observers = []
    for name, p in w.people.items():
        if p.alive and p.place == w.pc.place and name != subject:
            p.reputation.setdefault(subject, []).append(report)
            p.beliefs.append(Report(claim=report, source="witness", when=w.at))
            observers.append(name)
    t.emit(w, "Witnessed", report, subject, observers)


def civic(w: World, t: Turn, verb: str, group: str) -> None:
    g = w.groups[group]
    pc = w.pc
    if verb == "petition":
        if not w.has_evidence():
            raise Invalid("A petition requires evidence you can produce.")
        if not w.has_testimony():
            t.emit(w, "Petition", f"{group} needs a witness to corroborate your evidence.")
            return
        if w.inquiry:
            raise Invalid("A finding has already been issued.")
        w.inquiry = True
        text = f"After hearing testimony, {group} publishes a finding. {w.mystery.truth}"
        notice(w, t, "Judgment", group, text)
        for person in w.people.values():
            for belief in person.beliefs:
                if belief.claim == w.mystery.rumour:
                    belief.status = "disputed"
        t.emit(w, "Hearing", text)
    elif verb == "join":
        if pc.membership:
            raise Invalid("You already have an affiliation.")
        pc.membership = group
        t.emit(w, "Membership", f"You take service with {group}.")
    elif verb == "supply":
        if pc.coins < 2:
            raise Invalid("Supplies cost two currency units.")
        pc.coins -= 2
        g.supply += 1
        t.emit(w, "Supply", f"You send supplies to {group}.")
    else:
        if not pc.membership or pc.membership == group:
            raise Invalid("Choose another institution after taking service.")
        own = w.groups[pc.membership]
        if verb == "negotiate":
            check = resolve(
                w,
                "Persuasion",
                2,
                (
                    "Both delegations sign a truce.",
                    "An exchange of supplies buys a truce.",
                    "The delegation walks out.",
                ),
                int(own.supply > g.supply),
            )
            if check.result != "setback":
                g.truces.append(pc.membership)
                own.truces.append(group)
                if check.result == "cost":
                    own.supply = max(0, own.supply - 1)
        else:
            if group in own.truces or own.supply < 1 or not own.strength or not g.strength:
                raise Invalid("A truce or exhausted force prevents an engagement.")
            balance = (
                own.strength
                + own.morale
                + own.supply
                - (g.strength + g.morale + g.supply + int(pc.place == g.site))
            )
            check = resolve(
                w,
                "Fighting",
                2,
                (
                    "Your force holds the field.",
                    "Both forces withdraw with losses.",
                    "Your force retreats in disorder.",
                ),
                (balance > 0) - (balance < 0),
            )
            own.supply -= 1
            if check.result != "success":
                own.strength -= 1
            if check.result != "setback":
                g.strength -= 1
            notice(
                w,
                t,
                "BattleReport",
                pc.membership,
                f"Fighting broke out between {pc.membership} and {group} at {pc.place}.",
            )
        t.emit(w, "Conflict", check.delta, check=check)


def crime(w: World, t: Turn, name: str, thing: str) -> None:
    item = w.items[thing]
    check = resolve(
        w,
        "Stealth",
        1,
        (
            "You take the item unseen.",
            "You take it, but the owner sees you.",
            "The owner catches you in the act.",
        ),
    )
    if check.result != "setback":
        item.holder = w.player
    if check.result != "success":
        text = f"{w.player} was seen attempting to steal {thing} from {name}."
        witness(w, t, w.player, text)
        w.pc.allegations.append(text)
        w.people[name].tie(w.player).feelings["resentment"] = "attempted theft"
    t.emit(w, "Theft", check.delta, check=check)


def trial(w: World, t: Turn) -> None:
    if not w.pc.allegations:
        raise Invalid("No charges are outstanding.")
    charge = w.pc.allegations.pop(0)
    check = resolve(
        w,
        "Persuasion",
        2,
        (
            "You are acquitted.",
            "The court requires restitution.",
            "The court orders three days of confinement.",
        ),
    )
    if check.result == "cost":
        w.pc.coins = max(0, w.pc.coins - 4)
    if check.result == "setback":
        w.pc.plan = "captive"
        w.pc.court_release = w.at + 3 * DAY
    t.emit(w, "Trial", charge + " " + check.delta, check=check)
