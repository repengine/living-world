"""What people know when asking for permanent lodging or setting out to move."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.resources import RoomOffer
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, directions, lodging, postage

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
