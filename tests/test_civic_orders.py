"""Only evidence reaching a resident may change the decision to petition."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, World, timestamp
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, directions, notices, plans, production


def away_from_board(kind: str) -> World:
    w = opening(layout="districts")
    w.at = 3 * H
    p = w.people["Alys"]
    p.site = "Market" if kind == "grain" else "Ford"
    w.people["Mira"].site = "Market"
    w.people["Ada"].site = "Hall"
    w.people["Jon"].site = "Inn"
    if kind == "grain":
        p.hunger = 4
        shop = p.town + " market"
        accounts.consume(w, shop, "food", accounts.available(w, shop, "food"))
        w.ways[p.town]["Harbor"].closed_until = 2 * DAY
    else:
        pool = w.economy.land[p.town].resources["water"]
        production.withdraw(pool, pool.stock)
    directions.observe(w, p.name, 0)
    if kind == "water":
        complete_activity(w, p.name, "move", "Market")
    for stop in ("Square", "Inn"):
        complete_activity(w, p.name, "move", stop)
    w.check()
    return w


@pytest.mark.parametrize(("kind", "officer"), [("grain", "Mira"), ("water", "Ada")])
def test_hidden_order_and_petition(kind: str, officer: str) -> None:
    first = away_from_board(kind)
    n = "Alys"
    second = first.model_copy(deep=True)
    complete_activity(second, officer, "reserve", kind)
    [order] = [e for e in second.events if e.kind == kind + " order"]
    assert not order.for_viewer(n)
    for state in (first, second):
        clock.advance(state, 4 * H)
        assert state.people[n].site == "Inn"
        assert "cannot check" in decisions.shared_record(state, n, "Jon", {kind, "order"})
    assert first.people[n] == second.people[n]
    assert [e.for_viewer(n) for e in first.events if e.for_viewer(n)] == [
        e.for_viewer(n) for e in second.events if e.for_viewer(n)
    ]
    results = []
    comparisons = []
    for state in (first, second):
        plans.review(state, n, decisions.disabled, submit=clock.begin)
        decision = next(
            e for e in state.events if e.kind == "decision" and e.actor == n and e.at == 4 * H
        )
        comparisons.append(decision.comparison)
        leaves = n in state.journeys
        clock.advance(state, 5 * H)
        filings = [o.subject for o in state.civic.hearings if o.person == n]
        results.append((decision.choice, leaves, filings))
        state.check()
    assert results[0] == ("petition for " + kind, True, [kind])
    # Later discovery at the hall can affect the outcome. The earlier choice is still private.
    assert results[0][:2] == results[1][:2], results
    assert comparisons[0] == comparisons[1] and comparisons[0]
    assert results[1][2] == []
    assert second.people[n].order_reports[kind + " " + second.people[n].town].active


@pytest.mark.parametrize(
    ("kind", "officer", "desk", "board", "cancel"),
    [
        ("grain", "Mira", "Market", "Harbor", "cancel"),
        ("water", "Ada", "Hall", "Ford", "abolish"),
    ],
)
def test_order_survives_missed_change_but_a_local_check_corrects_it(
    kind: str, officer: str, desk: str, board: str, cancel: str
) -> None:
    w = opening(layout="districts")
    p = w.people["Alys"]
    n = p.name
    w.people[officer].site = p.site = desk
    complete_activity(w, officer, "reserve", kind)
    key = kind + " " + p.town
    seen = p.order_reports[key]
    assert (
        seen.active
        and seen.until
        and seen.source in [e.number for e in w.events if e.kind == kind + " order"]
    )
    p.site = "Inn"
    complete_activity(w, officer, "reserve", cancel)
    assert p.order_reports[key] == seen and notices.known_order(w, n, kind)
    assert not notices.known_order(w, officer, kind)
    w = World.model_validate_json(w.model_dump_json())
    later = w.model_copy(deep=True)
    # A renewal the next day is also invisible at the inn. The old
    # deadline only ends the authority the witness actually saw.
    later.at += DAY
    complete_activity(later, officer, "reserve", kind)
    later.at = seen.until
    assert notices.known_order(later, officer, kind)
    assert not notices.known_order(later, n, kind)
    assert later.people[n].order_reports[key] == seen
    w.people[n].site = board
    assert not notices.known_order(w, n, kind)
    assert w.people[n].order_reports[key] == seen
    directions.observe(w, n, 0)
    w.people[n].site = "Inn"
    assert not notices.known_order(w, n, kind)
    corrected = w.people[n].order_reports[key]
    assert corrected.source > seen.source and not corrected.active
    w.check()


def test_an_actual_reply_passes_only_the_witnessed_order(tmp_path: Path) -> None:
    w = opening(layout="districts")
    p = w.people["Jon"]
    w.people["Mira"].site = p.site = "Market"
    w.people["Alys"].site = "Inn"
    complete_activity(w, "Mira", "reserve", "grain")
    p.site = "Inn"
    complete_activity(w, "Mira", "reserve", "cancel")
    db = Ledger(tmp_path)
    db.start("base", w)
    _, start = db.enter("base", "listener", actor="Alys")
    assert not notices.known_order(start, "Alys", "grain")
    rev, after = db.run("listener", Command(kind="say", text="Is there a grain order?", target="Jon"))
    report = after.people["Alys"].order_reports["grain " + p.town]
    assert report.reporter == "Jon" and report.active
    assert report.at == p.order_reports["grain " + p.town].at < after.at
    reply = after.current_event(report.source)
    assert reply and timestamp(report.at) in reply.text and timestamp(report.until) in reply.text
    assert db.replay("listener") == rev
