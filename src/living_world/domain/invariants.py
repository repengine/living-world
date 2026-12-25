"""Cross-record conditions required of every restored or published world."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import DAY, Invalid, accounts, credit
from .calendar import H
from .presence import ADULT as ADULT
from .resources import JAR, PANTRY, Circular, Posting

if TYPE_CHECKING:
    from .state import World
    from .ties import Notice

FAMILY = {"partner", "family", "adopt"}


def _ancestry(w: World, n: str) -> set[str]:
    found = {n}
    frontier = [n]
    for _ in range(3):
        frontier = [x for k in frontier for x in w.people[k].parents if x not in found]
        found.update(frontier)
    return found


def related(w: World, x: str, y: str) -> bool:
    a, b = w.people[x], w.people[y]
    return (
        x == y
        or a.guardian == y
        or b.guardian == x
        or y in a.raised_by
        or x in b.raised_by
        or bool(set(a.raised_by).intersection(b.raised_by))
        or bool(_ancestry(w, x) & _ancestry(w, y))
        or (a.guardian != "" and a.guardian == b.guardian)
    )


def _valid_mail(w: World, m: Notice) -> bool:
    """Check the address, original deadline and chain of sealed forwarding legs."""
    if m.kind == "statement" or m.statement:
        a = m.statement
        return bool(
            a
            and m.kind == "statement"
            and a.valid(w)
            and a.change >= 0
            and m.subject == a.creditor
            and m.recipient == a.debtor
            and a.issued == m.source
            and a.at == m.posted
            and m.text == a.words()
            and m.collection in w.ways.get(m.town, {})
            and not (m.address or m.relays or m.answers or m.reply_to or m.account or m.pickup)
        )
    if m.reply_to or m.answers:
        if m.kind != "letter" or not 0 < m.answers < m.reply_to < m.source:
            return False
        writer = w.people.get(m.subject)
        if not writer:
            return False
        retained = writer.received(m.recipient, m.reply_to)
        if retained and retained.posting != m.answers:
            return False
        question = w.current_event(m.reply_to)
        if question and (
            question.actor != m.subject
            or question.kind != "letter received"
            or question.counterparty != m.recipient
            or m.answers not in question.causes
        ):
            return False
        reply = w.current_event(m.source)
        if reply and (
            reply.actor != m.subject
            or reply.counterparty != m.recipient
            or reply.kind != "letter sent"
            or m.reply_to not in reply.causes
        ):
            return False
    if m.account:
        sender = w.people.get(m.subject)
        if (
            not sender
            or m.kind != "letter"
            or m.reply_to
            or m.text != m.account.describe(m.subject)
            or m.account.subject not in w.people
            or sender.sent_account(m.recipient, m.source) != m.account
        ):
            return False
    if m.at_desk is not None and (
        m.kind not in {"letter", "returned"} or not m.sent <= m.at_desk <= w.at
    ):
        return False
    if m.kind == "registration":
        return (
            not m.relays
            and m.recipient == m.subject
            and m.address in w.towns
            and m.collection in w.ways.get(m.town, {})
        )
    if m.collection:
        return False
    if m.kind not in {"letter", "returned"}:
        return (
            m.kind in {"birth", "death", "inheritance", "consignment"}
            and not m.relays
            and not m.address
        )
    if m.address not in w.towns or not m.due <= m.expires or m.sent >= m.due:
        return False
    town, at, event, registered = m.address, m.posted, m.source, 0
    for leg in m.relays:
        if (
            leg.town != town
            or leg.destination not in w.towns
            or leg.destination == town
            or not at < leg.sent <= w.at
            or not event < leg.event <= w.serial
            or not registered < leg.registration < leg.event
        ):
            return False
        town, at, event, registered = leg.destination, leg.sent, leg.event, leg.registration
    return True


def check_kin(w: World) -> None:
    """Check both ends of relationships and all unresolved bids on restore."""
    for n, p in w.people.items():
        if p.focus:
            p.focus.check(w, n)
        p.development.check(w, n)
        if p.partner:
            q = w.people.get(p.partner)
            if (
                not p.alive
                or not q
                or not q.alive
                or q.partner != n
                or min(p.age, q.age) < ADULT
                or related(w, n, p.partner)
            ):
                raise Invalid("Invalid partnership")
        if p.pregnancy and (
            not p.alive
            or p.age < ADULT
            or not p.gestates
            or p.pregnancy.other not in w.people
            or p.pregnancy.other == n
        ):
            raise Invalid("Invalid pregnancy")
        if (
            p.guardian
            and (p.guardian not in w.people or n == p.guardian)
            or any(k not in w.people or town not in w.towns for k, town in p.host_directory.items())
            or not set(p.unannounced) <= set(p.children)
            or any(k in p.bonds for k in p.unannounced)
            or any(
                k not in w.people or w.people[k].alive or not 0 < src <= w.serial
                for k, src in p.losses.items()
            )
            or any(
                subject not in w.society.probate
                or n not in w.society.probate[subject].claimants
                or not 0 < src <= w.serial
                for subject, src in p.inheritances.items()
            )
            or n in p.parents
            or n in p.children
            or any(k == n or k not in w.people for k in p.raised_by)
            or len(p.parents) != len(set(p.parents))
            or len(p.children) != len(set(p.children))
            or (p.will and (p.will == n or p.will not in w.people))
            or (p.died >= 0 and p.alive)
            or any(x not in w.people or n not in w.people[x].children for x in p.parents)
            or any(x not in w.people or n not in w.people[x].parents for x in p.children)
            or p.mentorship
            and (
                p.mentorship.teacher not in w.people
                or p.mentorship.teacher == n
                or not 0 <= p.mentorship.since <= p.mentorship.last <= w.day
                or not 0 < p.mentorship.practice < p.mentorship.source <= w.serial
            )
            or any(k == n or k not in w.people for k in p.bonds)
        ):
            raise Invalid("Invalid family or acquaintance")
        p.check_sources(n, w.serial, w.at)
        p.check_history(w, n)
        for skill, ex in p.practice.items():
            ex.check(w, n, skill)
        if any(
            not 0 < c.event <= w.serial
            or key not in p.bonds
            or c.last_review > w.serial
            or c.awaiting not in {"", "forgive", "ask about harm"}
            or c.reconsider
            and (
                not c.last_review < c.reconsider <= w.serial
                or (news := w.current_event(c.reconsider))
                and n not in news.audience
            )
            or c.settled > w.serial
            for key, c in p.concerns.items()
        ):
            raise Invalid("Missing experience behind a concern")
    for requester, a in w.appeals.items():
        if (
            requester != a.person
            or requester not in w.people
            or a.author not in a.witnesses
            or len(a.witnesses) != len(set(a.witnesses))
            or (a.peer and a.peer not in a.witnesses)
            or any(k not in a.witnesses for k in (*a.pledged, *a.refused, *a.attempts))
            or any(not a.source < event <= w.serial for event in a.causes)
            or not set(a.witnesses) <= w.people.keys()
            or not 0 < a.source <= w.serial
            or not a.heard(a.author, a.source)
            or any(
                index != a.source
                and index not in a.causes
                or not set(readers) <= w.people.keys()
                or (e := w.current_event(index)) is not None
                and e.audience != readers
                for index, readers in a.received.items()
            )
            or any(
                not a.heard(k, src)
                for responses in (a.promises, a.refusals, a.blocked, a.attempts)
                for k, src in responses.items()
            )
            or a.amount < 1
            or a.contingent
            and a.item not in {"water", "food"}
            or a.intake
            and (not a.contingent or not a.source < a.intake <= w.serial or requester not in a.informed)
            or a.informed
            and (not a.intake or not set(a.informed) <= set(a.witnesses) | {a.person})
        ):
            raise Invalid("Invalid request or evidence of intake")
    for ward, c in w.care_plans.items():
        if (
            c.ward != ward
            or c.ward not in w.people
            or c.carer not in w.people
            or c.carer == ward
            or not 0 < c.source <= w.serial
            or c.day > w.day
            or min(c.need, c.delivered, c.missed, c.eaten) < 0
            or any(
                ref and not c.source < ref <= w.serial for ref in (c.delivery, c.decision, c.settled)
            )
        ):
            raise Invalid("Invalid dependent care history")
        report = c.report
        if report and (
            not c.source <= report.source <= w.serial
            or not c.day * DAY <= report.at <= min(w.at, (c.day + 1) * DAY)
            or min(report.consumed, report.missing, report.received) < 0
            or report.received > c.delivered
            or c.settled
            and report.source > c.settled
            or c.settled
            and report.source == c.settled
            and report.consumed != c.eaten
        ):
            raise Invalid("Invalid report to the carer")
    pairs = set()
    if {s for s in w.economy.stock if s.startswith("joint store ")} != {
        o.store for o in w.society.offers if o.store
    }:
        raise Invalid("Joint store without a matching agreement.")
    for offer in w.society.offers:
        pair = frozenset((offer.actor, offer.target))
        if (
            len(pair) != 2
            or not pair <= w.people.keys()
            or pair in pairs
            or not 0 < offer.event <= w.serial
            or not 0 <= offer.accepted <= w.serial
            or not 0 <= offer.delivered < offer.units
            or bool(offer.delivered) != bool(offer.receipts)
            or offer.receipts
            and (
                not offer.accepted
                or offer.kind != "pledge"
                or offer.receipts != sorted(set(offer.receipts))
                or not all(offer.accepted < src <= w.serial for src in offer.receipts)
            )
            or offer.town not in w.towns
            or offer.site not in w.ways[offer.town]
            or offer.kind not in FAMILY | {"visit", "gather", "pledge", "project"}
            or any(not w.people[k].alive for k in pair)
            or (
                offer.accepted
                and (
                    offer.due <= 0
                    or offer.kind not in {"pledge", "project"}
                    or offer.accepted <= offer.event
                )
            )
            or offer.plot
            and (offer.plot not in w.economy.fields or offer.item != "till" or not offer.beneficiary)
            or bool(offer.store) != bool(offer.accepted and offer.kind == "project" and not offer.plot)
            or offer.store
            and (
                offer.store != f"joint store {offer.event}"
                or offer.store not in w.economy.stock
                or not offer.goods.keys() <= offer.contributions.keys()
                or {
                    k: sum(row.get(k, 0) for row in offer.goods.values())
                    for row in offer.goods.values()
                    for k in row
                }
                != accounts.possessed(w, offer.store)
            )
            or not (offer.contributions.keys() | offer.impediments.keys()) <= pair
            or any(
                not offer.accepted < source <= w.serial
                for source in (*offer.contributions.values(), *offer.impediments.values())
            )
        ):
            raise Invalid("Invalid agreement")
        pairs.add(pair)
    for guest, stay in w.society.stays.items():
        if (
            guest not in w.people
            or stay.offer.host not in w.people
            or guest == stay.offer.host
            or stay.home not in w.economy.homes
            or not stay.site
            or not 0 <= stay.admitted <= w.at < stay.until
            or stay.until != stay.admitted + DAY
            or not stay.offer.source < stay.source <= w.serial
        ):
            raise Invalid("Invalid guest accommodation.")
    for n, seat in w.society.lodging.items():
        if (
            n not in w.people
            or seat.host not in w.people
            or (
                seat.home not in w.economy.homes
                and not (
                    not seat.home
                    and not seat.site
                    and seat.due > 0
                    and not seat.consent
                    and seat.return_town in w.towns
                    and seat.request == seat.source
                )
            )
            or (seat.return_town and seat.return_town not in w.towns)
            or not 0 <= seat.request <= seat.source
            or seat.town not in w.towns
            or any(k not in w.people for k in seat.companions)
            or (seat.guardian and seat.guardian not in w.people)
            or not 0 < seat.source <= w.serial
            or not 0 <= seat.consent <= w.serial
            or seat.moving
            and (
                not seat.consent
                or seat.declined
                or not any(
                    trip.party
                    and trip.party.invitation
                    and trip.party.invitation.consent.get(n) == seat.consent
                    for trip in w.journeys.values()
                )
            )
        ):
            raise Invalid("Invalid lodging arrangement")
    for key, d in w.society.deposits.items():
        if (
            d.town not in w.towns
            or d.site not in w.ways[d.town]
            or d.owner not in w.people
            and d.owner not in w.towns
            or not 0 < d.source <= w.serial
            or key not in w.economy.cash
            or key not in w.economy.stock
        ):
            raise Invalid("Unaccounted property")
    for p in w.people.values():
        for source, learned in p.freight_reports.items():
            learned.check(source, w.at, w.serial)
        for source, pickup in p.pickups.items():
            if (
                source != pickup.deposit.source
                or not 0 < source < pickup.evidence <= w.serial
                or pickup.deposit.site not in w.ways.get(pickup.deposit.town, {})
                or pickup.deposit.owner not in {p.name, pickup.deposit.town}
            ):
                raise Invalid("Unattributed collection report.")
    for town, entries in w.society.forwarding.items():
        if town not in w.towns or any(
            k not in w.people
            or address.destination not in w.towns
            or not 0 < address.filing < address.receipt <= w.serial
            for k, address in entries.items()
        ):
            raise Invalid("Invalid forwarding registration.")
    credit.reconcile(w)
    for notice in w.society.notices:
        if notice.loss:
            notice.loss.check(notice.shipment, w.at, w.serial)
            if (
                notice.loss.status != "lost"
                or notice.loss.evidence != notice.source
                or notice.kind != "consignment"
                or notice.pickup
                or notice.loss.buyer != notice.town + " market"
            ):
                raise Invalid("Invalid consignment loss notice.")
        if (
            notice.pickup
            and (
                notice.kind != "consignment"
                or notice.pickup.deposit.source != notice.shipment
                or notice.pickup.evidence != notice.source
                or notice.pickup.deposit.owner not in {notice.recipient, notice.town}
            )
            or not _valid_mail(w, notice)
            or notice.town not in w.towns
            or notice.posted > w.at
            or notice.posted >= notice.due
            or notice.subject not in w.people
            or notice.recipient not in w.people
            or not 0 < notice.source <= w.serial
        ):
            raise Invalid("Invalid family notice or postal route")
    for hearing in w.civic.hearings:
        if any(
            reader not in w.people or not 0 < hearing.source <= receipt <= w.serial
            for reader, receipt in hearing.informed.items()
        ):
            raise Invalid("A hearing needs the reader's own receipt.")
    for n, estate in w.society.probate.items():
        if (
            n not in w.people
            or w.people[n].alive
            or w.society.estates.get(n) != estate.heir
            or (estate.heir and estate.heir not in w.people)
            or any(k not in w.people for k in estate.claimants)
            or not 0 < estate.event <= w.serial
            or not 0 <= estate.resolved <= w.serial
        ):
            raise Invalid("Invalid succession record")


def verify_water(w: World) -> None:
    e = w.economy
    if (
        e.collected != sum(e.jar.values()) + sum(e.cisterns.values()) + e.spilled + e.consumed_water
        or any(n not in w.people or not 0 <= v <= JAR for n, v in e.jar.items())
        or any(h not in e.homes or not 0 <= v <= PANTRY for h, v in e.cisterns.items())
    ):
        raise Invalid("Unbalanced drinking stores")
    seen: set[str] = set()
    for t in accounts.reservations(w):
        if t.obstacle:
            continue
        if t.verb == "drink" and (
            t.units != 1
            or t.water
            or t.due - t.started + t.elapsed != 60
            or (
                accounts.free_jar(w, t.actor) < 0
                if t.proof == t.actor
                else (
                    t.proof not in e.homes
                    or not e.cisterns.get(t.proof)
                    or accounts.free_cistern(w, t.proof) < 0
                )
            )
        ):
            raise Invalid("Missing reserved drink.")
        hauling = t.verb in {"fetch", "carry"} or t.verb == "answer" and t.item == "water"
        if hauling != bool(t.water):
            raise Invalid("A water trip needs exactly one load.")
        if not (c := t.water):
            continue
        if (
            min(c.draw, c.shared) < 0
            or c.draw + c.shared > JAR
            or not c.draw + c.shared
            or t.effort != int(bool(c.draw))
            or not c.draw
            and not t.handoff
            or t.due - t.started + t.elapsed != (H if c.draw else t.handoff)
            or accounts.free_jar(w, t.actor) < 0
        ):
            raise Invalid("Invalid water reservation.")
        if t.verb == "fetch":
            if (
                c.servings != t.clients
                or t.proof not in {"", "bring", "jar"}
                or set(t.roles) != (set() if t.proof == "bring" else set(t.clients) - {t.actor})
                or any(k not in w.people for k in t.clients)
                or c.draw + c.shared != len(t.clients)
                or bool(c.shared) != (t.proof == "jar")
                or c.recipient != (t.actor if t.proof == "bring" else "")
                or c.recipient
                and accounts.room(w, c.recipient) < 0
                or seen.intersection(t.clients)
            ):
                raise Invalid("Invalid or duplicated drinking claim.")
            seen.update(t.clients)
        elif (
            c.servings
            or t.clients
            or c.recipient not in (e.homes if c.household else w.people)
            or c.draw + c.shared != t.units
            or accounts.room(w, c.recipient, c.household) < 0
        ):
            raise Invalid("Invalid jar capacity.")
    if any(accounts.free_water(w, t) < 0 for t in w.towns):
        raise Invalid("Water promises exceed available supply.")
    if e.collected != sum(e.water_used.get(t + " drink", 0) for t in w.towns):
        raise Invalid("Missing water collection record")
    for town in w.towns:
        taken = sum(v for k, v in e.water_used.items() if k.startswith(town + " "))
        sources = e.land[town].resources["water"].drawn + sum(
            j.drawn for j in e.projects.values() if j.town == town
        )
        if taken > sources:
            raise Invalid("Water use exceeds withdrawals")
    for job in e.projects.values():
        if (
            job.stored != job.captured - job.drawn - job.lost
            or min(job.stored, job.drawn, job.condition, job.remaining) < 0
            or job.source > w.serial
        ):
            raise Invalid("Unbalanced collection project")


def check_loads(w: World) -> None:
    e = w.economy
    carts = set()
    if {label for label in e.stock if label.startswith("load ")} != {
        a.account for a in e.loads.values()
    }:
        raise Invalid("A load has no carrier.")
    for n, load in e.loads.items():
        b = load.order
        if (
            n not in w.people
            or not w.people[n].alive
            or w.people[n].town != load.town
            or not 0 <= load.authority <= load.source <= w.serial
            or not load.source
            or load.author not in w.people
            or load.cart
            and (
                load.cart in carts
                or load.cart in e.occupied
                or e.markets[load.town].carts.get(load.cart) != load.capacity
            )
            or load.capacity <= 0
            or load.outbound
            and (b or load.author != n or load.performance)
            or sum(load.manifest.values()) > load.capacity
            or load.manifest != accounts.possessed(w, load.account)
            or load.performance
            and not load.source < load.performance <= w.serial
            or b
            and (
                b.container
                or b.account != load.town + " market"
                or b.worker != n
                or b.town != load.town
            )
        ):
            raise Invalid("A carrier has lost the entrusted goods, authorization or transport.")
        if load.expectation:
            if not b or not load.performance or load.expectation.payer != b.payer:
                raise Invalid("Only completed work can travel with a wage expectation.")
            load.expectation.check(w, n, b.skill)
        if load.cart:
            carts.add(load.cart)


def check_markets(w: World) -> None:
    def check(note: Posting) -> None:
        if (
            note.town not in w.towns
            or note.author not in w.people
            or not note.sent < note.expires
            or note.sent > w.at
            or not 0 <= note.mandate <= note.source <= w.serial
            or any(qty < 0 for qty in (*note.demand.values(), *note.surplus.values()))
            or any(v <= 0 or note.remaining(k) < 0 for k, v in note.committed.items())
            or not note.bids.keys() >= note.demand.keys() | note.surplus.keys()
            or any(value <= 0 for value in note.bids.values())
        ):
            raise Invalid("Invalid market posting.")

    def check_letter(packet: Circular) -> None:
        check(packet.terms)
        if (
            packet.destination not in w.towns
            or packet.destination == packet.terms.town
            or not packet.sent + DAY <= packet.due <= packet.expires
        ):
            raise Invalid("Invalid trade circular in transit.")
        revision = packet.revision
        if revision and (
            not packet.terms.sent <= revision.sent <= w.at
            or revision.reply != "statement"
            and revision.expires > packet.terms.expires
            or not max(revision.request, revision.sale, revision.answers) < revision.source <= w.serial
            or (revision.reply in ("decline", "accept", "statement")) != bool(revision.answers)
            or revision.reply != "statement"
            and revision.releases
            or revision.units < sum(revision.releases.values())
            or any(
                not revision.answers < x < revision.source or qty <= 0
                for x, qty in revision.releases.items()
            )
            or not revision.item
            or revision.units <= 0
            or revision.price <= 0
            or packet.terms.source
            != (revision.request if revision.reply in ("decline", "accept") else revision.sale)
        ):
            raise Invalid("Invalid reply to market posting.")

    for town, market in w.economy.markets.items():
        for source, entry in market.inbound.items():
            entry.check(source, w.at, w.serial)
            if entry.buyer != town + " market":
                raise Invalid("Wrong buyer in the freight register.")
        if note := market.posting:
            check(note)
            if note.town != town:
                raise Invalid("Wrong register for market posting.")
        for issuer, report in market.news.items():
            if report.terms.town != issuer or report.revision or not report.receipt:
                raise Invalid("Invalid trade circular at market.")
        permitted: dict[int, int] = {}
        for report in [*market.news.values(), *market.correspondence]:
            check_letter(report)
            if report.destination == town:
                if report.due > w.at or not report.source < report.receipt <= w.serial:
                    raise Invalid("Invalid trade circular at market.")
                if report.revision and report.revision.reply == "accept":
                    permitted[report.source] = report.revision.units
            elif report.terms.town != town or report.receipt or not report.revision:
                raise Invalid("Invalid market letter.")
        if any(
            not 0 < sum(used.values()) <= permitted.get(key, 0)
            or any(not key < x <= w.serial or qty <= 0 for x, qty in used.items())
            for key, used in market.filled.items()
        ) or len({x for used in market.filled.values() for x in used}) != sum(
            len(used) for used in market.filled.values()
        ):
            raise Invalid("Invalid use of a revised order.")
    for packet in w.economy.circulars:
        check_letter(packet)
        if packet.receipt:
            raise Invalid("Invalid trade circular in transit.")


def check_economy(w: World) -> None:
    check_markets(w)
    w.economy.shipments.check(w.economy.freight, w.economy.outside_routes)
    if any(
        h.offer
        and (h.offer.host not in w.people or not 0 <= h.offer.source <= w.serial or h.offer.fee <= 0)
        for h in w.economy.homes.values()
    ):
        raise Invalid("Invalid public room tariff.")
    if any(h.beds < 0 or h.pantry_capacity < 0 for h in w.economy.homes.values()):
        raise Invalid("Negative accommodation or pantry space.")
    accounts.verify(w)
    check_loads(w)
    if any(
        not 0 <= day <= w.day
        or any(not item or item == "coins" or units <= 0 for item, units in local.items())
        for market in w.economy.markets.values()
        for day, local in market.issues.items()
    ):
        raise Invalid("Invalid daily market issues.")
    verify_water(w)
    e = w.economy
    c = w.civic
    if any(
        key not in c.records
        or key not in c.custody
        or grant.town not in w.towns
        or not 0 <= grant.authority <= w.serial
        or not 0 <= grant.performance <= w.serial
        or (grant.last_period >= 0) != bool(grant.performance)
        for key, grant in c.concessions.items()
    ) or any(
        key not in c.records
        or survey.parcel not in e.fields
        or survey.prior not in w.people
        or survey.recorded not in w.people
        or not 0 <= survey.settled <= w.serial
        for key, survey in c.surveys.items()
    ):
        raise Invalid("Invalid title or service record")
    if (
        len({(r.town, r.name) for r in c.posts}) != len(c.posts)
        or len({(r.town, r.skill) for r in c.posts}) != len(c.posts)
        or any(
            r.town not in w.towns
            or not r.name
            or not r.skill
            or len(r.members) > r.capacity
            or any(
                n not in w.people or not w.people[n].alive or src < 0 or src > w.serial
                for n, src in r.members.items()
            )
            for r in c.posts
        )
        or any(
            n != proposal.applicant
            or n not in w.people
            or proposal.recipient not in w.people
            or not 0 < proposal.event <= w.serial
            or proposal.town not in w.towns
            or proposal.expiry <= w.at
            for n, proposal in c.applications.items()
        )
    ):
        raise Invalid("Invalid staffing authority")
    if e.land.keys() != set(w.towns) or e.markets.keys() != set(w.towns):
        raise Invalid("Missing regional resources")
    for town, land in e.land.items():
        if sum(f.strips for f in e.fields.values() if f.town == town) > land.farmland:
            raise Invalid("Land assigned twice")
        for body in land.resources.values():
            if (
                not 0 <= body.stock <= body.limit
                or body.stock != body.limit + body.recovered - body.drawn
            ):
                raise Invalid("Unbalanced natural reserve")
    if any(
        x.strips <= 0
        or not 0 <= x.sown <= x.strips
        or x.town not in w.towns
        or not 0 <= x.soil <= 100
        or x.owner not in w.people
        and x.owner not in w.towns
        for x in e.fields.values()
    ):
        raise Invalid("Invalid holding")
    if any(
        not 0 <= x.condition <= x.original
        or x.town not in w.towns
        or x.site
        and x.site not in w.ways[x.town]
        or x.depot
        and (
            x.site
            or x.depot not in w.society.deposits
            or x.owner != w.society.deposits[x.depot].owner
            or x.town != w.society.deposits[x.depot].town
        )
        or x.maker not in w.people
        or x.source > w.serial
        or x.owner not in w.people
        and x.owner not in w.towns
        for x in e.assets.values()
    ):
        raise Invalid("Invalid tool")
    if w.edition == "E2" and any(
        label + " roof" not in e.assets or e.assets[label + " roof"].tool != "roof" for label in e.homes
    ):
        raise Invalid("Missing roof")
    if any(n not in w.people or not 0 < src <= w.serial for n, src in e.last_experience.items()):
        raise Invalid("Missing learning source")
    if any(
        not (0 < x.source <= w.serial and 0 <= x.sent <= w.at and x.sent < x.due and x.units > 0)
        for x in e.freight
    ) or any(q < 0 for q in e.demand.values()):
        raise Invalid("Invalid outside order")


def check_journeys(w: World) -> None:
    if any(
        q.person not in w.people
        or q.actor not in w.people
        or q.due <= w.at
        or (q.topic == "appeal" and not q.waiting_for)
        or q.waiting_for
        and (
            q.waiting_for not in w.people
            or q.topic not in {"drink", "appeal"}
            or q.waiting_for == q.person
            or q.appointment
        )
        or q.appointment is not None
        and (
            q.topic not in {"food", "drink"}
            or q.appointment.town not in w.towns
            or not q.appointment.destination
            or q.due >= q.appointment.by
        )
        or not 0 < q.source <= w.serial
        for q in w.revisit
    ) or len({q.key() for q in w.revisit}) != len(w.revisit):
        raise Invalid("Lost the reason or time for reconsideration.")
    for q in w.revisit:
        if q.topic == "promise" and (
            q.actor == q.person
            or not (view := w.people[q.actor].requests.get(q.person))
            or q.source != view.promised
        ):
            raise Invalid("The appointment needs this helper's reply to the request.")
    for work in (w.tasks, w.suspended):
        for activity in work.values():
            activity.check_expectation(w)
    for n, j in w.journeys.items():
        for stop in j.intended():
            if stop.task:
                stop.task.check_expectation(w)
        if (
            (attendee := w.tasks.get(n))
            and attendee.verb == "attend"
            and (
                not j.stops
                or not (request := j.stops[0].task)
                or not attendee.answers(request)
                or attendee.decision != j.decision
            )
        ):
            raise Invalid("The traveler is attending a different appointment.")
        if j.party:
            members = j.party.members
            active = w.tasks.get(n) or w.suspended.get(n) or w.travel.get(n)
            if (
                j.party.leader != n
                or len(set(members)) != len(members)
                or not set(members) <= w.people.keys()
                or j.party.destination not in w.towns
                or j.party.local_stop
                and (
                    j.party.invitation
                    or j.party.destination != j.town
                    or not j.party.others
                    or not j.stops
                    or any(s.task for s in j.stops)
                    or (j.inquiry.stops if j.inquiry else j.stops)[-1].destination != j.party.local_stop
                )
                or not active
                or active.verb == "move"
                and active.participants != j.party.others
                or active.verb == "travel"
                and any(
                    w.people[k].alive
                    and (
                        k not in w.travel
                        or w.travel[k].agreement != j.source
                        or w.travel[k].due != active.due
                    )
                    for k in members
                )
            ):
                raise Invalid("The traveling party has become detached.")
        if (
            n not in w.people
            or j.town != w.people[n].town
            or not j.stops
            or not 0 <= j.started <= w.at
            or j.result is not None
            and (j.result.journey != j.source or any(not step.optional for step in j.stops))
            or not 0 < j.source <= w.serial
            or any(
                (a.review == "meeting") != (a.meeting is not None)
                or a.meeting
                and (
                    a.meeting.person not in w.people
                    or a.meeting.person == n
                    or not 0 < a.meeting.source <= w.serial
                    or (event := w.current_event(a.meeting.source))
                    and (
                        event.actor != n
                        or event.kind
                        != ("volunteer" if a.meeting.purpose == "promise" else "care decision")
                    )
                    or not a.destination.startswith("site:")
                )
                or (a.review == "shelter") != (a.sleep is not None)
                or a.sleep
                and not (a.sleep.started <= w.at and a.sleep.before > a.sleep.started)
                or (a.review == "materials") != (a.mending is not None)
                or a.mending
                and (
                    a.mending.who not in w.people
                    or a.mending.source > w.serial
                    or a.mending.home
                    and a.mending.home not in w.economy.homes
                )
                or a.task
                and (a.task.actor != n or a.task.journey or a.task.started or a.task.roles)
                for a in j.stops
                + (j.inquiry.stops if j.inquiry else [])
                + ([j.onward] if j.onward else [])
            )
            or sum(
                n in tasks and tasks[n].journey == j.source
                for tasks in (w.tasks, w.suspended, w.travel)
            )
            != 1
        ):
            raise Invalid("The journey has lost its traveler or purpose.")
    for tasks in (w.tasks, w.suspended, w.travel):
        if any(
            t.journey and (n not in w.journeys or w.journeys[n].source != t.journey)
            for n, t in tasks.items()
        ):
            raise Invalid("A leg has no journey.")
        if any(
            (t.delivery or t.collected)
            and (
                n not in w.journeys
                or not w.journeys[n].matches_errand(t)
                or t.collected
                and not w.journeys[n].source < t.collected <= w.serial
            )
            for n, t in tasks.items()
        ):
            raise Invalid("A collection no longer matches its delivery.")
    for p in w.people.values():
        if any(
            town not in w.ways
            or not 0 < d.seen <= w.serial
            or any(not 0 < source <= d.seen for source in d.sources.values())
            or not d.destinations.keys() <= d.sources.keys()
            or d.board is not None
            and (
                d.board.site not in w.ways[town]
                or d.board.at > w.at
                or not 0 < d.board.source <= w.serial
                or (board_source := w.current_event(d.board.source)) is not None
                and (
                    board_source.kind != "directions"
                    or board_source.actor != p.name
                    or board_source.site != d.board.site
                    or board_source.town != town
                    or board_source.at > d.board.at
                )
                or d.board.bids.keys() != d.board.prices.keys()
                or any(price <= 0 for price in (*d.board.prices.values(), *d.board.bids.values()))
            )
            or any(
                key not in w.economy.land[town].resources
                or report.source > w.serial
                or report.day > w.day
                or key != "water"
                and bool(report.work)
                or (observed := w.current_event(report.source)) is not None
                and (
                    observed.actor != p.name
                    or observed.kind != "source observed"
                    or p.name not in observed.audience
                    or observed.site != report.site
                    or observed.town != town
                    or observed.changes.get(key) != report.available
                )
                for key, report in d.surveyed.items()
            )
            for town, d in p.directions.items()
        ):
            raise Invalid("Missing directions or observation.")
