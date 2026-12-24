"""What people know when asking for permanent lodging or setting out to move."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.resources import RoomOffer
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, directions, lodging, play, postage
from living_world.simulation.decisions import disabled

GUEST = "Ruan"
HOST = "May"


def shortage(thirst: int = 5) -> World:
    w = opening()
    w.at = DAY - 1
    p = w.people[GUEST]
    p.thirst = thirst
    p.contacts[HOST] = 0
    p.addresses[HOST] = "Alderwick"
    return w


def test_a_new_offer_requires_a_real_sighting_and_projections_do_not_teach() -> None:
    w = opening(layout="districts")
    p = w.people[GUEST]
    home = w.economy.homes["Counting house"]
    k = home.delegate
    home.offer = RoomOffer(host=k, fee=2, source=0)
    w.people[k].site = "Harbor"
    p.site = "Square"
    assert "Counting house" in directions.preview(w, GUEST).rooms
    assert k not in lodging.hosts(w, GUEST)
    with pytest.raises(Invalid, match="address"):
        postage.address(w, GUEST, k)
    directions.learn(w, GUEST)
    assert k in lodging.hosts(w, GUEST)
    assert postage.address(w, GUEST, k) == home.town
    w.check()


@pytest.mark.parametrize("problem", ["wrong town", "absent", "missing return"])
def test_a_letter_binds_both_addresses_and_silence_does_not_mean_refusal(problem: str) -> None:
    w = shortage(2)
    target = w.people[HOST]
    if problem == "wrong town":
        target.town = "Greyhaven"
        target.site = "Inn"
    if problem == "absent":
        target.away = True
    clock.advance(w, DAY + 2 * H)
    h = w.society.lodging[GUEST]
    assert h.host == HOST and h.town == "Alderwick" and not h.home and not h.site
    assert h.return_town == "Greyhaven"
    w.check()
    stale = w.model_copy(deep=True)
    stale.society.lodging[GUEST].return_town = ""
    with pytest.raises(Invalid, match="lodging"):
        stale.check()
    clock.advance(w, 2 * DAY)
    if problem == "missing return":
        assert h.consent and h.home == target.home
        w.people[GUEST].town = "Alderwick"
    else:
        assert h.request == h.source and not h.consent and not h.home
    clock.advance(w, 3 * DAY)
    assert "Waiting for word" in lodging.notes(w, GUEST)[0]
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor=GUEST, verb="relocate", target=HOST))
    clock.advance(w, h.expires * DAY)
    [expiry] = [e for e in w.events if e.actor == GUEST and e.kind == "lodging lapsed"]
    assert expiry.causes == [h.request] and w.people[GUEST].lodging_evidence[HOST] == expiry.number
    assert not any(e.kind == "lodging reply" for e in w.events if e.actor == GUEST)
    assert GUEST not in w.society.lodging
    w.check()


@pytest.mark.parametrize("refused", [True, False])
def test_a_refusal_and_an_unavailable_room_can_both_prompt_another_request(refused: bool) -> None:
    w = shortage()
    if refused:
        w.people[HOST].reputation[GUEST] = -96
    else:
        w.economy.homes["Orchard house"].beds = 1
    clock.advance(w, 3 * DAY)
    p = w.people[GUEST]
    [answer] = [e for e in w.events if e.kind == "lodging reply" and e.actor == GUEST]
    assert p.lodging_evidence[HOST] == answer.number
    assert (p.lodging_retry[HOST] - w.day) == (7 if refused else 2)
    clock.advance(w, 4 * DAY + 2 * H)
    h = w.society.lodging[GUEST]
    assert h.host == "Bo" and not h.consent
    assert answer.number in next(e.causes for e in w.events if e.number == h.request)
    clock.advance(w, 7 * DAY)
    assert p.home == w.people["Bo"].home and p.town == "Alderwick"
    w.check()


def test_a_distant_loss_of_beds_requires_an_actual_failed_trip_before_reconsideration(
    tmp_path: Path,
) -> None:
    w = shortage()
    clock.advance(w, 2 * DAY + H)
    h = w.society.lodging[GUEST]
    assert h.consent and h.due
    db = Ledger(tmp_path)
    for branch in ("open", "lost"):
        start = w.model_copy(deep=True)
        if branch == "lost":
            start.economy.homes[h.home].beds = 1
        db.start(branch, start)
        _, crossing = db.run(branch, Command(kind="advance", until=3 * DAY + 2 * H))
        assert GUEST in crossing.travel and HOST not in crossing.people[GUEST].lodging_retry
        rev, after = db.run(branch, Command(kind="advance", until=4 * DAY + 2 * H))
        p = after.people[GUEST]
        assert p.town == h.town and GUEST not in after.travel
        if branch == "open":
            assert p.home == h.home and GUEST not in after.society.lodging
        else:
            assert p.home == "Salt steps"
            events = db.history(branch, limit=after.serial)
            [blocked] = [e for e in events if e.number == p.lodging_evidence[HOST]]
            assert blocked.kind == "journey impeded" and blocked.at > crossing.at
            fresh = after.society.lodging[GUEST]
            assert fresh.host != HOST and blocked.number in next(
                e.causes for e in events if e.number == fresh.request
            )
        after.check()
        assert db.replay(branch) == rev


def relocated() -> World:
    w = opening()
    w.at = DAY - 1
    p = w.people[GUEST]
    p.thirst = 5
    w.services[p.town]["post"] = "Yard"
    return w


@pytest.mark.parametrize(
    "reason", ["willing", "prior regard", "no postage", "closed", "no reachable host"]
)
def test_a_household_can_prefer_a_nearby_host_or_have_no_reachable_alternative(reason: str) -> None:
    w = relocated()
    p = w.people[GUEST]
    if reason in {"no postage", "no reachable host"}:
        accounts.transfer(w, GUEST, "outside", "coins", p.coins)
    if reason == "no reachable host":
        w.people["Fara"].site = "Inn"
    if reason == "prior regard":
        p.reputation["Fara"] = 72
    if reason == "closed":
        w.ways[p.town]["Yard"].closed_until = 4 * DAY
    before = p.coins
    clock.advance(w, DAY + 2 * H)
    reviews = [e for e in w.events if e.kind == "housing decision" and e.actor == GUEST]
    if reason == "no reachable host":
        assert not reviews and GUEST not in w.society.lodging
        assert any(
            e.actor == GUEST and e.kind == "no lodging" and e.changes["unaffordable"] == 2
            for e in w.events
        )
    elif reason == "willing":
        assert reviews[0].choice == "Bo" and reviews[0].changes["candidates"] == 2
        assert p.coins == before - 2
        assert any(
            e.actor == GUEST
            and e.kind == "lodging request"
            and e.at == DAY + 75 * 60
            and e.site == "Yard"
            for e in w.events
        )
        assert not w.society.lodging[GUEST].consent
    else:
        assert reviews[-1].choice == "Fara"
        if reason == "closed":
            assert reviews[0].choice == "Bo" and reviews[-1].causes
        assert p.coins == before and GUEST not in w.society.lodging
        [reply] = [e for e in w.events if e.actor == "Fara" and e.kind == "lodging refused"]
        assert p.lodging_evidence["Fara"] == reply.number and GUEST in reply.audience
    w.check()


@pytest.mark.parametrize("failure", ["interrupted", "desk moved", "pass closed"])
def test_the_sender_keeps_the_fare_until_the_desk_accepts_the_request(failure: str) -> None:
    w = relocated()
    p = w.people[GUEST]
    before = p.coins
    clock.advance(w, DAY)
    assert w.tasks[GUEST].item == "Yard" and p.coins == before
    if failure == "desk moved":
        w.services[p.town]["post"] = "Mill"
    else:
        clock.advance(w, DAY + 30 * 60)
        t = w.tasks[GUEST]
        assert t.holds == {GUEST: {"coins": 2}} and p.coins == before - 2
        w.blocked["road"] = 4
        if failure == "interrupted":
            activities.stop(w, GUEST, suspend=True)
            assert p.coins == before
            with pytest.raises(Invalid, match="route"):
                activities.resume(w, GUEST)
    clock.advance(w, DAY + 2 * H)
    assert p.coins == before and GUEST not in w.society.lodging
    if failure != "interrupted":
        assert p.next_move == 2 and any(
            e.number == p.about_move and e.kind == "journey impeded" for e in w.events
        )
        assert not p.lodging_retry
    w.check()


def test_player_uses_the_post_and_a_late_submission_misses_the_nightly_round() -> None:
    w = opening(layout="districts")
    w.at = 19 * H
    play.enter(w, GUEST, "")
    p = w.people[GUEST]
    assert any("travel for shelter Bo" in note for note in play.notebook(w)["My household"])
    before = p.coins
    with pytest.raises(Invalid, match="sorting desk"):
        play.step(w, Command(kind="action", text="shelter Bo"), disabled)
    assert w.at == 19 * H and p.coins == before
    play.step(w, Command(kind="action", text="travel for shelter Bo"), disabled)
    assert p.site == "Inn" and p.coins == before - 2 and w.at == 20 * H + 12 * 60
    grant = w.society.lodging[GUEST]
    assert grant.due == 2 and not grant.home
    clock.advance(w, DAY)
    assert not grant.consent and not grant.home
    w.check()


@pytest.mark.parametrize("hunger,can_share", [(4, True), (5, False)])
def test_the_same_request_gets_a_different_answer_when_the_host_is_still_short(
    hunger: int, can_share: bool
) -> None:
    w = opening()
    w.at = 22 * H - 1
    p, q = w.people[GUEST], w.people["Fara"]
    q.hunger = hunger
    p.reputation[q.name] = 72
    p.thirst = 5
    clock.advance(w, DAY + 2 * H)
    [meal] = [e for e in w.events if e.actor == q.name and e.kind == "meal"]
    [request] = [e for e in w.events if e.actor == p.name and e.kind == "lodging request"]
    [reply] = [
        e for e in w.events if e.actor == q.name and e.kind in {"lodging offer", "lodging refused"}
    ]
    assert meal.at < request.at == reply.at and request.number in reply.causes
    assert q.hunger == hunger - 2 and q.thirst == 1
    assert (reply.kind == "lodging offer") == can_share
    assert (p.name in w.society.lodging) == can_share
    w.check()
