"""A scheduled collection needs a real route, including the walk from the desk."""

import pytest

from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, directions, lodging, play, postage


def wait_for(w: World, at: int) -> None:
    while w.at < at:
        before = w.at
        play.step(w, Command(kind="wait", until=at), decisions.disabled)
        assert w.at > before


@pytest.mark.parametrize("late", [True, False])
def test_last_public_approach_must_fit_after_the_link_opens(late: bool) -> None:
    w = opening(layout="districts")
    n, k = "Alys", "Ruan"
    p, q = w.people[n], w.people[k]
    p.site = w.services[p.town]["post"]
    p.addresses[k] = q.town
    q.site = "Harbor"
    play.enter(w, k, "")
    link = w.ways[q.town][q.site]
    directions.learn(w, n)
    walk = directions.route(w, n, "site:" + q.site)
    assert walk.legs == (q.site,) and walk.seconds == 17 * 60
    due = 7 * H
    link.closed_until = due - walk.seconds + int(late)
    clock.begin(w, Task(actor=n, verb="write", target=k, item="Will you come back?"))
    wait_for(w, due - 1)
    assert not q.mailbox and not play.notebook(w)["Letters"]
    wait_for(w, due)
    assert bool(q.mailbox) != late
    if late:
        [letter] = [m for m in w.society.notices if m.recipient == k and m.kind == "letter"]
        assert letter.due == due + DAY
        wait_for(w, letter.due)
    [receipt] = q.mailbox
    assert receipt.at == due + int(late) * DAY and receipt.kind == "letter received"
    assert q.awaiting[n] == receipt.event
    w.check()


@pytest.mark.parametrize("which", ["outbound", "reply", "neither"])
def test_each_half_of_a_paid_lodging_request_has_to_reach_its_recipient(which: str) -> None:
    w = opening(layout="districts")
    n, k = "Ruan", "May"
    p, q = w.people[n], w.people[k]
    p.site = w.services[p.town]["post"]
    p.addresses[k] = q.town
    p.contacts[k] = 0
    play.enter(w, n, "")
    coins = p.coins
    play.step(w, Command(kind="action", text="shelter " + k), decisions.disabled)
    h = w.society.lodging[n]
    assert h.posted == H and p.coins == coins - postage.fee(answer=True)
    if which == "outbound":
        w.ways[q.town][w.services[q.town]["post"]].closed_until = DAY + 1
    wait_for(w, DAY)
    assert bool(h.consent) == (which != "outbound")
    play.step(w, Command(kind="action", text="walk to Harbor"), decisions.disabled)
    assert p.site == "Harbor"
    if which == "reply":
        w.ways[p.town][p.site].closed_until = 2 * DAY
    wait_for(w, 2 * DAY)
    assert h.consent and not h.declined
    note = lodging.notes(w, n)[0]
    if which == "neither":
        assert not h.due and h.home in note
    else:
        assert h.due and "Waiting for word" in note and h.home not in note
        wait_for(w, 3 * DAY)
        assert not h.due and h.home in lodging.notes(w, n)[0]
    w.check()


def test_a_private_destination_is_not_an_implied_permit_for_a_carrier() -> None:
    w = opening(layout="districts")
    p = w.people["Vera"]
    p.site = "Keep"
    w.at = 6 * H
    assert not postage.reachable(w, p.name, p.town, p.town, 0)
    w.ways[p.town][p.site].protected = False
    assert postage.reachable(w, p.name, p.town, p.town, 0)
