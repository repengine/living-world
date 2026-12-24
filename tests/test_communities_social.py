"""Personal consequences, explicit consent, stories and cooperative work."""

import pytest
from operations import complete_activity

from living_world.domain.accounts import totals, transfer
from living_world.domain.state import DAY, Invalid, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, kin, recovery, relationships, social
from living_world.simulation.production import withdraw


def _days(w: World, days: int) -> None:
    for _ in range(days):
        boundary = (w.day + 1) * DAY
        if clock.deadlines(w):
            # This isolated social control cannot skip pending work, even a new
            # kind of appointment created by an earlier encounter.
            clock.advance(w, boundary)
        else:
            w.at = boundary
            for p in w.people.values():
                if p.alive:
                    p.labor = 8
            # Account for actual intervals in this isolated social control.
            recovery.settle(w)
            kin.daily(w, submit=clock.begin)
            social.daily(w, submit=clock.begin)
        clock.advance(w, w.at + 3600)
        while w.tasks or w.travel:
            clock.advance(
                w, min([*(t.due for t in w.travel.values()), *(t.due for t in w.tasks.values())])
            )
        w.check()


def test_aid_and_reciprocity_change_real_balances() -> None:
    w = opening()
    p = w.people["Alys"]
    q = w.people["Ruan"]
    before = p.coins, q.coins
    assert "work" not in social.VERBS
    assert not p.bonds and not q.bonds
    assert complete_activity(w, p.name, "aid", "coins", q.name, 2)
    assert before == (p.coins + 2, q.coins - 2)
    b = q.bonds[p.name]
    assert b.obligation == 1 and b.gratitude and b.trust > 0
    assert not p.bonds[q.name].gratitude
    old = b.model_dump_json()
    relationships.react(w, q.name, p.name, "aid", b.last)
    assert old == b.model_dump_json()
    assert complete_activity(w, q.name, "aid", "", p.name, 1)
    assert b.obligation == 0
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "aid", "coins", q.name, 999)
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "aid", "coins", q.name, 0)
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "aid", "food", "Odo", 1)
    with pytest.raises(Invalid):
        relationships.react(w, p.name, q.name, "aid", w.serial + 1)
    w.check()


def test_two_different_witnesses_and_no_automatic_forgiveness() -> None:
    w = opening()
    p = w.people["Alys"]
    q = w.people["Sela"]
    p.traits["pride"] = 10
    q.traits["pride"] = 90
    source = w.emit("Bran", "damage", "Bran damaged the net.", audience=[p.name, q.name])
    for witness in [p.name, q.name]:
        relationships.react(w, witness, "Bran", "harm", source)
    assert p.bonds["Bran"].resentment < q.bonds["Bran"].resentment
    assert "Bran" not in w.people["Hale"].reputation
    complete_activity(w, p.name, "forgive", "", "Bran", 1)
    assert p.bonds["Bran"].resentment == 0 and q.bonds["Bran"].resentment > 0
    assert p.bonds["Bran"].remembered_harm == source
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "forgive", "", "Bran", 1)


def test_gossip_and_correction_follow_the_actual_chain() -> None:
    w = opening()
    known = totals(w)
    assert complete_activity(w, "Alys", "accuse", "Sela", "Ruan", 1)
    assert complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
    listener = w.people["Hale"]
    witness = w.people["Ruan"]
    assert listener.reputation["Sela"] < 0
    report = listener.gossip[-1]
    assert report.source == "Ruan" and report.origin != report.heard
    assert report.confidence < witness.gossip[-1].confidence
    assert not report.invented and "Sela" not in listener.bonds
    assert not w.people["Sela"].gossip and not w.people["Nell"].gossip
    before = listener.reputation["Sela"]
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "correct", "Sela", "Hale", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Nell", "gossip", "Sela", "Hale", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Nell", "accuse", "Nell", "Hale", 1)
    assert complete_activity(w, "Alys", "correct", "Sela", "Ruan", 1)
    assert witness.reputation["Sela"] == 0
    assert witness.bonds["Alys"].trust < 0
    assert listener.reputation["Sela"] == before
    assert complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
    assert report.corrected and listener.reputation["Sela"] == 0
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
    assert totals(w) == known and "theft" not in w.counters


def test_player_never_auto_accepts_or_pays() -> None:
    w = opening()
    w.player = "Alys"
    assert complete_activity(w, "Ruan", "visit", "", w.player, 1)
    assert w.stopping and w.society.offers[0].target == w.player
    social.daily(w, submit=clock.begin)
    social.daily(w, submit=clock.begin)
    assert not w.people[w.player].bonds
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "visit", "", w.player, 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "accept", "", w.player, 1)
    complete_activity(w, w.player, "decline", "", "Ruan", 1)
    assert w.people["Ruan"].bonds[w.player].kind == "refusal"
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "visit", "", w.player, 1)
    p = w.people[w.player]
    coins = p.coins
    complete_activity(w, p.name, "pledge", "coins", "Hale", 2)
    complete_activity(w, "Hale", "accept", "", p.name, 1)
    assert w.society.offers[-1].due == 3
    _days(w, 4)
    assert w.society.broken == 1 and p.coins == coins
    assert w.people["Hale"].bonds[p.name].resentment
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "fulfill", "", "Hale", 1)


def test_expiration_is_not_a_refusal() -> None:
    w = opening()
    w.player = "Ruan"
    complete_activity(w, "Alys", "gather", "", "Ruan", 1)
    _days(w, 4)
    assert not w.people["Alys"].bonds.get("Ruan")
    assert not w.society.broken
    assert "expired" in w.counters


def test_joint_work_requires_actual_contributions_by_both() -> None:
    w = opening()
    p = w.people["Ruan"]
    q = w.people["Alys"]
    complete_activity(w, p.name, "project", "gather", q.name, 1)
    complete_activity(w, q.name, "accept", "", p.name, 1)
    wild = w.economy.land[p.town].resources["wild"].stock
    from living_world.domain.state import H, Task
    from living_world.simulation import clock

    requested = w.at
    with pytest.raises(Invalid, match="Only the clock"):
        social.perform(w, Task(actor=p.name, verb="contribute", target=q.name), submit=clock.begin)
    clock.begin(w, Task(actor=p.name, verb="contribute", target=q.name))
    assert w.tasks[p.name].due == requested + 2 * H
    clock.advance(w, requested + 2 * H)
    store = w.society.offers[0].store
    assert w.economy.stock[store]["food"] > 0
    assert w.society.projects == 0 and p.labor < 7
    assert w.economy.land[p.town].resources["wild"].stock < wild
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "contribute", "", q.name, 1)
    clock.begin(w, Task(actor=q.name, verb="contribute", target=p.name))
    clock.advance(w, requested + 4 * H)
    assert store not in w.economy.stock
    assert w.society.projects == w.society.kept == 1 and not w.society.offers
    assert p.bonds[q.name].respect > 0 and q.bonds[p.name].respect > 0
    causes = next(e.causes for e in w.events if e.kind == "joint work")
    assert {e.actor for e in w.events if e.kind == "contribution" and e.number in causes} == {
        p.name,
        q.name,
    }
    assert w.at == requested + 4 * H
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "project", "invented", q.name, 1)
    w.check()


def test_terms_cannot_be_replaced_by_the_beneficiary() -> None:
    w = opening()
    p = w.people["Alys"]
    q = w.people["Hale"]
    before = p.coins
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "pledge", "silver", q.name, 1)
    complete_activity(w, p.name, "pledge", "coins", q.name, 3)
    complete_activity(w, q.name, "accept", "", p.name, 1)
    with pytest.raises(Invalid):
        complete_activity(w, q.name, "fulfill", "coins", p.name, 20)
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "contribute", "", q.name, 1)
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "fulfill", "food", q.name, 1)
    assert p.coins == before and w.society.kept == 0
    complete_activity(w, p.name, "fulfill", "", q.name, 1)
    assert p.coins == before - 3
    assert w.society.kept == 1
    w.check()


def test_gathering_requires_agreement_then_links_only_those_present() -> None:
    w = opening()
    w.player = "Hale"
    w.people["Jon"].traits["sociability"] = 100
    complete_activity(w, "Alys", "gather", "", "Ruan", 1)
    assert not w.people["Alys"].bonds
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    assert "gather" not in w.counters and not w.people["Alys"].bonds
    attendees = set(w.tasks)
    assert "Jon" in attendees and w.player not in attendees
    start = w.at
    clock.advance(w, start + 3599)
    assert not w.counters.get("gather") and attendees <= w.tasks.keys()
    clock.advance(w, start + 3600)
    gathering = next(e for e in w.events if e.kind == "gather")
    audience = gathering.audience
    assert set(audience) == attendees
    assert w.player not in audience and len(audience) > 2
    assert not w.people[w.player].bonds
    for witness in audience:
        assert w.people[witness].last_exchange == 0
    assert w.people["Ruan"].bonds["Alys"].last == gathering.number


def test_private_preferences_change_help_and_family_planning() -> None:
    w = opening()
    p = w.people["Alys"]
    q = w.people["Ruan"]
    q.hunger = 1
    p.customs["sharing"] = 0
    p.traits["empathy"] = 0
    amount = q.inventory["food"]
    social._initiative(w, p.name, [p.name, q.name], submit=clock.begin)
    assert q.inventory["food"] == amount
    p.customs["sharing"] = 85
    social._initiative(w, p.name, [p.name, q.name], submit=clock.begin)
    assert q.inventory["food"] == amount
    clock.advance(w, w.tasks[p.name].due)
    assert q.inventory["food"] == amount + 1
    q.hunger = 0
    p.hunger = 3
    social._initiative(w, p.name, [p.name], submit=clock.begin)
    social._initiative(w, p.name, [p.name, q.name], submit=clock.begin)
    assert not w.society.offers
    p.hunger = 0
    complete_activity(w, p.name, "partner", "", q.name, 1)
    a = w.society.offers[-1]
    assert not social._willing(w, a)
    b = bond(q, p.name)
    b.first_day = -120
    b.familiarity = 4
    b.affection = b.trust = 30
    assert social._willing(w, a)
    complete_activity(w, q.name, "accept", "", p.name, 1)
    complete_activity(w, p.name, "family", "", q.name, 1)
    assert social._willing(w, w.society.offers[-1])
    q.hunger = 5
    assert not social._willing(w, w.society.offers[-1])


def test_offline_social_policies_age_and_reload() -> None:
    w = opening()
    _days(w, 365)
    copy = World.model_validate_json(w.model_dump_json())
    _days(w, 500)
    _days(copy, 500)
    assert copy.model_dump() == w.model_dump()
    assert w.society.unions and w.society.births and w.society.mentorships
    assert w.counters["visit"] and w.counters["lesson"] and w.counters["custom"]
    assert w.counters["testimony"]
    assert all(
        len(p.gossip) <= 8 and len(p.memories) <= 10 and len(p.milestones) <= 20
        for p in w.people.values()
    )


def _grudge() -> World:
    w = opening()
    shop = w.towns[0] + " market"
    for name, item, other in (("Alys", "grain", "Ruan"), ("Ruan", "fuel", "Alys")):
        p = w.people[name]
        transfer(w, name, shop, "food", p.inventory["food"])
        transfer(w, name, shop, "coins", p.coins)
        transfer(w, shop, name, item, 1)
        p.hunger = 4
        event = w.emit(
            other, "quarrel", f"{other} damaged {name}'s belongings.", audience=[name, other]
        )
        relationships.react(w, name, other, "harm", event)
    wild = w.economy.land[w.towns[0]].resources["wild"]
    withdraw(wild, wild.stock)
    w.check()
    return w


def test_resentful_neighbors_only_pool_their_supper_when_both_need_it() -> None:
    stuck = _grudge()
    choice = World.model_validate_json(stuck.model_dump_json())
    shop = choice.towns[0] + " market"
    price = choice.economy.markets[choice.towns[0]].prices["food"]
    transfer(choice, shop, "Ruan", "coins", price)
    # One private purse changes. Alys still sees the same neighbor and makes the same bid.
    for w in (stuck, choice):
        assert w.people["Ruan"].bonds["Alys"].resentment > 0
        social.daily(w, submit=clock.begin)
        assert not w.society.offers
        clock.advance(w, w.tasks["Alys"].due)
        assert w.society.offers[0].actor == "Alys" and w.society.offers[0].item == "supper"
    assert stuck.society.offers == choice.society.offers
    for w in (stuck, choice):
        _days(w, 2)
        w.check()
        assert w.people["Ruan"].bonds["Alys"].resentment > 0
        assert "shared supper" not in w.economy.stock
    assert stuck.society.projects == 1 and choice.society.projects == 0
    assert choice.counters["declined"] >= 1
    assert choice.people["Ruan"].inventory["fuel"] == choice.people["Alys"].inventory["grain"] == 1
    assert stuck.people["Ruan"].inventory["fuel"] == stuck.people["Alys"].inventory["grain"] == 0
    assert [stuck.people[x].inventory["food"] for x in ("Ruan", "Alys")] == [1, 1]
    assert [choice.people[x].inventory["food"] for x in ("Ruan", "Alys")] == [0, 0]
    assert stuck.people["Ruan"].bonds["Alys"].respect > choice.people["Ruan"].bonds["Alys"].respect


def test_accepted_supper_fails_if_grain_is_gone_without_faking_betrayal() -> None:
    w = _grudge()
    social.daily(w, submit=clock.begin)
    clock.advance(w, w.tasks["Alys"].due)
    _days(w, 1)
    agreement = w.society.offers[0]
    assert agreement.accepted
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "contribute", "", "Alys", 1)
    transfer(w, "Alys", w.towns[0] + " market", "grain", 1)
    _days(w, 4)
    assert agreement.impediments and w.society.broken == 1
    assert w.people["Ruan"].inventory["fuel"] == 1
    assert w.people["Ruan"].bonds["Alys"].kind == "impeded"
    assert not w.society.projects
    w.check()


def test_withdraw_offer_and_reject_changed_location() -> None:
    w = opening()
    complete_activity(w, "Ruan", "partner", "", "Alys", 1)
    complete_activity(w, "Ruan", "decline", "", "Alys", 1)
    assert not w.society.offers and w.events[-1].kind == "withdrawal"
    assert not w.people["Alys"].bonds
    complete_activity(w, "Ruan", "project", "gather", "Alys", 1)
    for k in ["Alys", "Ruan"]:
        w.people[k].town = w.towns[1]
    with pytest.raises(Invalid):
        complete_activity(w, "Alys", "accept", "", "Ruan", 1)
    assert not w.society.offers[0].accepted


def test_retraction_survives_other_recent_reports_and_reload() -> None:
    w = opening()
    complete_activity(w, "Alys", "accuse", "Ruan", "Hale", 1)
    claim = w.people["Hale"].gossip[0].origin
    for n in [
        name
        for name in w.living()
        if name not in {"Ruan", "Alys", "Hale"} and w.people[name].town == w.people["Hale"].town
    ][:10]:
        source = w.emit(n, "aid", f"{n} helped Hale.", audience=[n, "Hale"])
        relationships.react(w, "Hale", n, "aid", source)
    w = World.model_validate_json(w.model_dump_json())
    p = w.people["Hale"]
    assert not any(r.origin == claim for r in p.gossip)
    complete_activity(w, "Alys", "correct", "Ruan", "Hale", 1)
    assert p.reports[claim].corrected and p.reputation["Ruan"] == 0
    before = w.model_dump()
    with pytest.raises(Invalid):
        complete_activity(w, "Alys", "correct", "Ruan", "Hale", 1)
    assert w.model_dump() == before


def test_direct_care_continues_without_new_obligations_for_every_meal() -> None:
    w = opening()
    for day in range(1, 5):
        w.at = day * DAY
        complete_activity(w, "Alys", "aid", "food", "Ruan", 1)
    p = w.people["Ruan"]
    assert p.bonds["Alys"].shared == 4 and p.bonds["Alys"].obligation == 1
    assert len(p.gossip) == 1
    w.check()


def test_correction_changes_willingness_to_help_without_exposing_the_truth() -> None:
    w = opening()
    helper = w.people["Alys"]
    hungry = w.people["Ruan"]
    helper.traits["empathy"] = 42
    helper.customs["sharing"] = 45
    hungry.hunger = 1
    before = hungry.inventory["food"]
    complete_activity(w, "Hale", "accuse", hungry.name, helper.name, 1)
    unchanged = World.model_validate_json(w.model_dump_json())
    complete_activity(w, "Hale", "correct", hungry.name, helper.name, 1)
    for branch in (w, unchanged):
        social._initiative(branch, helper.name, [helper.name, hungry.name], submit=clock.begin)
        if helper.name in branch.tasks:
            assert hungry.inventory["food"] == before
            clock.advance(branch, branch.tasks[helper.name].due)
        assert "theft" not in branch.counters
        branch.check()
    assert unchanged.people[hungry.name].inventory["food"] == before
    assert hungry.inventory["food"] == before + 1
    assert "Hale" not in hungry.reputation
