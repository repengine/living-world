"""Civic action, contested supplies, law and livelihoods."""

from .domain import DAY, Invalid, Report, Turn, World
from .mechanics import draw, resolve


def notice(w: World, t: Turn, kind: str, source: str, text: str) -> None:
    w.news.append(Report(claim=text, source=source, when=w.at, status="reported"))
    t.emit(w, kind, text, source, [])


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
        spend = min(g.funds, bids[n], supply)
        supply -= spend
        g.funds -= spend
        g.progress += spend
        t.emit(w, "FactionDecision", f"{n} commits {spend}.", n, [])
        if g.progress >= 10:
            g.finished = True
            w.places[g.site].detail += " " + g.project
            notice(w, t, "PublicNotice", n, g.project)
    w.stock = min(24, supply + draw(w, "background", 6))
    w.prices["shift"] = 4 if w.stock <= 4 else 3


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
        evidence = [r.claim for r in pc.beliefs]
        if w.mystery.clue not in evidence:
            raise Invalid("A petition requires evidence you can produce.")
        if w.mystery.truth not in evidence:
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
        w.pc.calendar["release from confinement"] = w.at + 3 * DAY
    t.emit(w, "Trial", charge + " " + check.delta, check=check)
