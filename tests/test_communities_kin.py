"""The counterfactuals here move the clock only across family transitions."""

import pytest
from operations import complete_activity

from living_world.domain.accounts import totals
from living_world.domain.invariants import check_kin
from living_world.domain.state import DAY, YEAR, H, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, kin, migration
from living_world.simulation.clock import advance, begin, travel


def _accept(w: World, n: str, k: str, kind: str, item: str = "") -> None:
    assert complete_activity(w, n, kind, item, k, 1)
    assert complete_activity(w, k, "accept", "", n, 1)


def _day(w: World, day: int) -> None:
    # Resolve actual appointments before isolating the slower family transitions.
    if w.tasks:
        advance(w, max(t.due for t in w.tasks.values()))
    assert not w.tasks and w.at <= day * DAY
    w.at = day * DAY
    for p in w.people.values():
        if p.alive:
            p.labor = 8
    kin.daily(w, submit=clock.begin)


def test_family_consent_birth_and_next_generation() -> None:
    w = opening()
    p = w.people["Alys"]
    q = w.people["Ruan"]
    assert not kin.eligible(w, p.name, q.name, "family")
    assert not kin.eligible(w, p.name, "Kit", "partner")
    assert not kin.eligible(w, p.name, "Fara", "partner")
    assert kin.related(w, "Kit", "Effie")
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "partner", "", "Kit", 1)
    _accept(w, p.name, q.name, "partner")
    assert q.partner == p.name and p.partner == q.name
    _accept(w, p.name, q.name, "family")
    assert p.pregnancy and p.pregnancy.other == q.name
    conception = p.pregnancy.event
    assert not kin.eligible(w, p.name, q.name, "family")
    old = totals(w)
    _day(w, 266)
    assert p.pregnancy.warned
    _day(w, 279)
    assert p.pregnancy and not p.children
    _day(w, 280)
    child = w.people[p.children[0]]
    assert not p.pregnancy and w.society.births == 1 and p.recover_until == 336
    assert child.generation == 1 and child.age == 0 and child.parents == [p.name, q.name]
    assert child.coins == 0 and not child.inventory and totals(w) == old
    assert child.aptitude != q.aptitude and child.traits != p.traits and not child.skills
    assert conception in w.events[child.origin - 1].causes
    assert q.children == [child.name]
    _day(w, 281)
    advance(w, w.at + 3600)
    assert not child.care_root and w.tasks[p.name].target == child.name
    advance(w, w.at + 7200)
    assert p.labor == 2 and child.care_root
    assert len(child.memories) > 0
    old_events = w.serial
    kin.daily(w, submit=clock.begin)
    assert old_events == w.serial
    _day(w, 280 + 18 * YEAR)
    assert not child.guardian
    assert not kin.eligible(w, p.name, child.name, "partner")
    other = w.people["Nell" if not child.gestates else "Sol"]
    _accept(w, child.name, other.name, "partner")
    _accept(w, child.name, other.name, "family")
    _day(w, 560 + 18 * YEAR)
    grandchild = w.people[child.children[0]]
    assert grandchild.generation == 2
    assert child.origin in w.events[grandchild.origin - 1].causes
    assert kin.related(w, p.name, grandchild.name)
    check_kin(w)


def test_withdrawal_and_competing_partners() -> None:
    w = opening()
    assert complete_activity(w, "Alys", "partner", "", "Ruan", 1)
    _accept(w, "Ruan", "Sela", "partner")
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    assert len(w.society.offers) == 1
    complete_activity(w, "Ruan", "decline", "", "Alys", 1)
    assert not w.people["Alys"].partner
    assert complete_activity(w, "Sela", "separate", "", "Ruan", 1)
    assert not w.people["Sela"].partner and not w.people["Ruan"].partner
    assert w.people["Sela"].court_after > 0
    with pytest.raises(Invalid):
        kin.separate(w, "Sela", "Ruan")
    assert w.society.separations == 1


def test_adoptive_ties_and_guardians() -> None:
    w = opening()
    child = w.people["Effie"]
    b = bond(child, "Alys")
    b.trust = -1
    refused = w.model_copy(deep=True)
    _accept(refused, "Alys", "Iona", "adopt", child.name)
    assert refused.people[child.name].guardian == "Iona" and refused.society.adoptions == 0
    b.trust = 11
    _accept(w, "Alys", "Iona", "adopt", child.name)
    assert child.guardian == "Alys" and child.home == w.people["Iona"].home
    # The new carer is a resident. Obtain the delegate's agreement before moving in.
    assert complete_activity(w, "Alys", "send", child.name, "Ruan", 1)
    assert child.home == w.people["Iona"].home and w.society.lodging[child.name].consent
    assert complete_activity(w, "Alys", "send", child.name, "Ruan", 1)
    assert child.guardian == "Alys" and child.home == w.people["Alys"].home
    assert kin.related(w, child.name, "Alys")
    assert child.parents == ["Iona", "Ewan", "Alys"]
    kin.death(w, "Alys", "illness")
    assert child.guardian in {"Iona", "Ewan"}
    assert not kin.eligible(w, "Alys", "Ruan", "partner")
    assert not kin.eligible(w, "Alys", "nobody", "partner")
    w.check()


def test_illness_warning_and_a_caregiver() -> None:
    w = opening()
    p = w.people["Meg"]
    p.born = -30 * 1600
    w.player = p.name
    _day(w, 30)
    assert p.danger_since == 30 and w.stopping == p.danger_event and p.frail
    assert "Death" in w.events[p.danger_event - 1].text
    assert w.people["Nara"].labor == 8
    w.stopping = 0
    w.routines = True
    w.at += H
    t = Task(actor="Nara", verb="care", target=p.name)
    begin(w, t)
    advance(w, t.due)
    assert p.care_day == 30 and p.bonds["Nara"].gratitude > 0 and w.people["Nara"].labor == 7
    with pytest.raises(Invalid):
        begin(w, Task(actor="Nara", verb="care", target="Meg"))
    _day(w, 33)
    assert p.alive and p.danger_since == 30 and not p.labor
    _day(w, 34)
    event = next(e for e in w.events if e.kind == "health crisis")
    assert event.check and event.check.input["circumstance"] == 1
    assert p.care_root in event.causes
    assert not w.ended
    w.check()


def test_will_creditors_dependents_and_succession() -> None:
    w = opening()
    p = w.people["Ewan"]
    q = w.people["Kit"]
    w.player = p.name
    debt = p.debts["Mira"]
    opening_balance = totals(w)
    before = w.people["Mira"].coins
    original = q.coins
    cash = p.coins
    complete_activity(w, p.name, "will", "", q.name, 1)
    assert p.will == q.name
    kin.death(w, p.name, "illness")
    assert not p.alive and not p.coins and not p.debts
    assert not w.people["Iona"].partner and w.people["Iona"].widowed == p.name
    assert w.people["Mira"].coins == before + min(cash, debt)
    assert q.coins == original + max(0, cash - debt)
    assert q.debts.get("Mira", 0) == max(0, debt - cash)
    assert w.society.estates[p.name] == q.name
    assert not w.civic.custody["lease"] and "no commander" in w.civic.records["lease"]
    assert not w.ended and w.stopping
    assert totals(w) == opening_balance
    serial = w.serial
    kin.death(w, "Ewan", "duplicate notification")
    assert w.serial == serial
    w.check()


def test_pass_on_unpaid_debts_and_reassign_creditor() -> None:
    w = opening()
    account = w.people["Giles"]
    account.debts["Odo"] = account.coins + 12
    w.economy.loan_due["Giles"] = {"Odo": 14}
    w.people["May"].debts["Giles"] = 8
    w.economy.loan_due["May"] = {"Giles": 21}
    kin.bequeath(w, "Giles", "Willa")
    kin.death(w, "Giles", "wounds")
    assert w.people["Willa"].debts["Odo"] == 12
    assert w.people["May"].debts == {"Willa": 8}
    assert w.economy.loan_due["Willa"] == {"Odo": 14}
    assert w.economy.loan_due["May"] == {"Willa": 21}
    assert w.economy.fields["Giles plot"].owner == "Willa"
    assert w.economy.fields["old pasture"].owner == "Hugh"
    kin.bequeath(w, "Willa", "Ari")
    source = w.people["Willa"].estate_source
    kin.death(w, "Willa", "old age")
    assert source in w.events[w.people["Ari"].estate_source - 1].causes
    assert w.economy.fields["Giles plot"].owner == "Ari"
    w.check()


def test_claim_hearing_and_transmission_delay() -> None:
    w = opening()
    w.people["Kit"].town = w.towns[1]
    w.blocked["road"] = 3
    kin.death(w, "Iona", "old age")
    assert w.society.notices and not w.people["Kit"].grief
    assert all("Kit" not in e.audience for e in w.events if e.kind in {"death", "inheritance"})
    assert complete_activity(w, "Effie", "contest", "", "Iona", 1)
    before = w.people["Effie"].coins
    with pytest.raises(Invalid):
        kin.contest(w, "Effie", "Iona")
    _day(w, 2)
    assert w.society.probate["Iona"].ruling == "held"
    assert w.society.notices and not w.people["Kit"].grief
    _day(w, 3)
    assert not w.society.notices and w.people["Kit"].grief
    assert w.society.probate["Iona"].ruling == "adjusted"
    assert w.people["Effie"].coins > before
    w.check()


def test_departure_blockade_and_a_move() -> None:
    w = opening()
    p = w.people["Ruan"]
    cash = totals(w)
    with pytest.raises(Invalid):
        complete_activity(w, "Iona", "leave", "", units=12)
    with pytest.raises(Invalid):
        complete_activity(w, "Kit", "leave", "", units=12)
    packed = p.inventory["food"]
    exported = w.economy.stock["outside"].get("food", 0)
    assert complete_activity(w, p.name, "leave", "", "", 7)
    assert p.inventory["food"] == packed - 1 and w.economy.stock["outside"]["food"] == exported + 1
    assert not w.economy.eaten.get(p.name) and totals(w) == cash
    assert p.away and p.name not in w.living()
    w.blocked["outside"] = 8
    _day(w, 7)
    assert p.away
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "return", "", "", 1)
    _day(w, 8)
    assert not p.away and w.society.arrivals == 1
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "migrate", "Reed farm", units=1)
    w.player = p.name
    travel(w, p.name, w.towns[1])
    advance(w, w.travel[p.name].due)
    assert p.town == w.towns[1]
    assert complete_activity(w, p.name, "migrate", "", "", 1)
    assert p.former_home == "Salt steps" and p.former_town == w.towns[0]
    assert p.home in w.economy.homes and w.economy.consumed["food"] == 1
    assert p.inventory["food"] == packed - 2 and w.economy.eaten[p.name] == 1
    assert totals(w) == cash | {"food": cash["food"] - 1}
    w.check()


def test_autonomous_movement_and_mentoring_after_completed_instruction() -> None:
    w = opening()
    p = w.people["Sela"]
    p.traits["independence"] = 85
    p.hunger = 2
    p.born = -(25 * 360)
    p.contacts["Willa"] = 200
    p.addresses["Willa"] = "Alderwick"
    _day(w, 240)
    assert p.name not in w.travel and p.name not in w.society.lodging
    advance(w, w.tasks[p.name].due + H)
    assert w.society.lodging[p.name].host == "Willa"
    _day(w, 241)
    assert w.society.lodging[p.name].consent
    _day(w, 242)
    assert not p.seeking_home and p.name not in w.travel
    advance(w, w.tasks[p.name].due)
    assert p.seeking_home and p.name in w.travel
    advance(w, w.travel[p.name].due)
    assert p.former_home == "Yard loft" and p.town == w.towns[1]
    assert p.home == w.people["Willa"].home
    w = opening()
    child = w.people["Effie"]
    child.born = 242 - 30 * 150
    _day(w, 242)
    assert child.age == 12 and not child.mentorship
    tutor = w.tasks[child.name].target
    assert w.tasks[tutor].verb == "teach"
    advance(w, w.tasks[tutor].due)
    first = w.people[child.name].mentorship
    assert first and first.teacher == tutor and first.since == first.last == 242
    assert child.work == "student" and child.skills.get(first.skill, 0)
    assert first.practice in next(e.causes for e in w.events if e.number == first.source)
    begin(w, Task(actor=tutor, verb="move", item="Inn"))
    _day(w, 452)
    assert w.people[tutor].site == "Inn"
    assert not child.mentorship
    alternate = w.tasks[child.name].target
    assert alternate != tutor
    advance(w, w.tasks[alternate].due)
    later = w.people[child.name].mentorship
    assert later and later.teacher == alternate and later.source > first.source
    _day(w, 512)
    assert child.formation
    w.check()


def test_invalid_checkpoints() -> None:
    w = opening()
    p = w.people["Iona"]
    p.partner = ""
    with pytest.raises(Invalid):
        check_kin(w)
    p.partner = "Ewan"
    p.guardian = p.name
    with pytest.raises(Invalid):
        check_kin(w)
    p.guardian = ""
    _accept(w, "Alys", "Ruan", "partner")
    _accept(w, "Alys", "Ruan", "family")
    w.people["Alys"].gestates = False
    with pytest.raises(Invalid):
        check_kin(w)
    w.people["Alys"].gestates = True
    complete_activity(w, "Ewan", "visit", "", "Jon", 1)
    w.society.offers.append(w.society.offers[0])
    with pytest.raises(Invalid):
        check_kin(w)


def test_a_parent_may_offer_a_home_but_the_player_never_moves_automatically() -> None:
    w = opening()
    _accept(w, "Alys", "Hale", "partner")
    _accept(w, "Alys", "Hale", "family")
    _day(w, 280)
    p = w.people["Alys"]
    q = w.people["Hale"]
    q.traits["loyalty"] = 100
    w.economy.homes[p.home].delegate = p.name
    w.player = q.name
    migration.consider(w, q.name, submit=clock.begin)
    assert p.home != q.home
    w.player = ""
    p.labor = 2
    migration.consider(w, q.name, submit=clock.begin)
    assert p.home != q.home and w.tasks[q.name].verb == "relocate"
    invite = next(e for e in w.events if e.kind == "offered lodging")
    # The other parent is no longer free to care for the child.
    p.labor = 0
    advance(w, w.tasks[q.name].due)
    assert p.home == q.home and q.former_home == "Shrine quarters"
    assert invite.number in w.events[q.formation - 1].causes
    before = q.labor
    child = w.people[p.children[0]]
    kin._dependent(w, child.name, 1, submit=clock.begin)
    assert q.labor == before and w.tasks[q.name].target == child.name
    advance(w, w.at + 7200)
    assert q.labor == before - 2 and child.care_day == w.day
    w.check()


def test_unclaimed_estate_and_unsupported_minor() -> None:
    w = opening(both=False)
    for n, q in w.people.items():
        if n not in {"Ewan", "Effie"}:
            q.away = True
    p = w.people["Ewan"]
    child = w.people["Effie"]
    child.guardian = p.name
    kin.death(w, p.name, "old age")
    assert not child.guardian
    assert "unaccompanied" in w.counters
    with pytest.raises(Invalid):
        kin.bequeath(w, "Effie", "Iona")
    w.check()
    w = opening(both=False)
    complete_activity(w, "Hale", "migrate", "", units=1)
    town = w.towns[0]
    food = w.people["Hale"].inventory["food"]
    initial = w.economy.stock[town + " market"]["food"]
    kin.death(w, "Hale", "illness")
    assert not w.society.estates["Hale"]
    assert w.economy.stock[town + " market"]["food"] == initial + food
    w.check()


def test_offline_away_route_and_unknown_claims() -> None:
    w = opening(both=False)
    p = w.people["Sela"]
    p.traits["independence"] = 100
    p.hunger = 2
    p.household_since = -181
    migration.consider(w, p.name, submit=clock.begin)
    assert not p.away
    advance(w, w.tasks[p.name].due)
    assert p.away
    _day(w, p.return_at // DAY)
    assert p.away
    advance(w, p.return_at)
    assert not p.away
    kin.death(w, "Ewan", "old age")
    w.society.probate["Ewan"].event = w.serial + 1
    with pytest.raises(Invalid):
        check_kin(w)


def test_guardianship_remains_part_of_family_history_after_adulthood() -> None:
    w = opening()
    child = w.people["Sil"]
    kin.death(w, "May", "illness")
    guardian = child.guardian
    assert guardian and guardian in child.raised_by and guardian not in child.parents
    child.born = 1 - YEAR * 18
    _day(w, 1)
    assert not child.guardian and kin.related(w, guardian, child.name)
    assert not kin.eligible(w, guardian, child.name, "partner")
    w.check()
