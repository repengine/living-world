"""People can see and remember terms without owning the market, the goods or each other's time."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, play, prices


def fields() -> World:
    w = opening(layout="districts")
    accounts.endow(w, "Jon", 0, {"grain": 4})
    accounts.endow(w, "Vera", 0, {"wool": 3})
    return w


def act(w: World, words: str) -> None:
    play.step(w, Command(kind="action", text=words), decisions.disabled)


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize(
    ("a", "b", "offer", "amount", "want", "received"),
    [
        ("Jon", "Vera", "grain", 4, "wool", 2),
        ("Ewan", "Iona", "boards", 2, "parts", 2),
    ],
)
def test_exact_terms_away_from_the_stalls_take_time_and_two_tenders(
    tmp_path: Path, ordered: bool, a: str, b: str, offer: str, amount: int, want: str, received: int
) -> None:
    w = opening(layout="districts")
    accounts.endow(w, a, 0, {offer: amount})
    accounts.endow(w, b, 0, {want: received})
    before = accounts.totals(w)
    db = Ledger(tmp_path)
    db.start("base", w)
    _, here = db.enter("base", "sale", actor=a)
    assert not prices.known(here, a) and not prices.known(here, b)
    assert "five minutes" in play.inquiry(here, "How can we barter?")
    request = f"barter {amount} {offer} for {received} {want} with {b}"
    if ordered:
        _, pending = db.run("sale", Command(kind="order", text="in 1 minute, " + request))
        assert request in play.notebook(pending)["Instructions"][-1]
        _, pending = db.run("sale", Command(kind="wait", until=359))
        assert pending.tasks[a].holds == {a: {offer: amount}, b: {want: received}}
        assert pending.tasks[b].attending == "barter"
        assert accounts.totals(pending) == before
        rev, after = db.run("sale", Command(kind="wait", until=360))
    else:
        rev, after = db.run("sale", Command(kind="action", text=request))
    [sale] = [e for e in db.history("sale", viewer=b) if e.kind == "barter"]
    assert sale.resolution and sale.resolution.elapsed == 300
    assert sale.resolution.attended == {b: 300} and sale.resolution.roles == {b: "attendee"}
    assert after.people[b].inventory[offer] == amount and after.people[a].inventory[want] == received
    assert not after.tasks and accounts.totals(after) == before
    assert Ledger(tmp_path).replay("sale") == rev


def test_a_changed_posting_can_only_influence_people_who_saw_it(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("origin", fields())
    _, early = db.enter("origin", "look", actor="Jon")
    barter = "barter 4 grain for wool with Vera"
    with pytest.raises(Invalid, match="seen"):
        act(early, barter)
    assert "not seen" in " ".join(decisions.conversation(early, "Vera", "Jon", "wool prices"))
    _, at_market = db.run("look", Command(kind="action", text="walk to Market"))
    assert "Current prices" in play.inquiry(at_market, "prices") and "sell for" in play.inquiry(
        at_market, "prices"
    )
    rev, back = db.run("look", Command(kind="action", text="walk to Fields"))
    assert Ledger(tmp_path).replay("look") == rev
    remembered = play.inquiry(back, "prices")
    assert "Last seen at Market" in remembered and "wool costs 2" in remembered
    assert "Visit the stalls at Market" in remembered and "Current prices at" not in remembered
    assert not prices.known(back, "Vera")
    back.economy.markets["Greyhaven"].prices["wool"] = 4
    assert play.inquiry(back, "prices") == remembered
    note = " ".join(decisions.conversation(back, "Jon", "Vera", "What are wool prices?"))
    assert "2 coins" in note and "4 coins" not in note
    unchanged = World.model_validate_json(back.model_dump_json())
    act(unchanged, barter)
    assert unchanged.people["Jon"].inventory["wool"] == 2
    # The seller, alone, walks to the new posting and returns.
    for site in ("Market", "Fields"):
        t = Task(actor="Vera", verb="move", item=site)
        clock.begin(back, t)
        for _ in back.ways[back.people["Vera"].town]:
            if "Vera" not in back.tasks:
                break
            clock.advance(back, back.tasks["Vera"].due)
        assert "Vera" not in back.tasks and back.people["Vera"].site == site
    assert prices.estimate(back, "Vera", "wool") == 4
    with pytest.raises(Invalid, match="will not exchange"):
        act(back, barter)
    assert "Vera" not in back.tasks and back.people["Jon"].inventory["grain"] == 4
    act(back, "barter 4 grain for 1 wool with Vera")
    assert back.people["Jon"].inventory["wool"] == 1
    back.check()


def test_terms_and_witnesses_cannot_be_invented_by_the_order_parser() -> None:
    w = fields()
    play.enter(w, "Jon", "")
    for text in (
        "barter grain",
        "barter grain for 0 wool with Vera",
        "barter 4 grain for 2 wool with Alys",
        "barter 2 grain for grain with Vera",
    ):
        with pytest.raises(Invalid):
            act(w, text)
        assert not w.at and not w.tasks
    assert not w.people["Jon"].directions


def test_empty_stalls_change_a_visitors_next_trip_but_are_not_a_permanent_fact(tmp_path: Path) -> None:
    w = fields()
    market = "Greyhaven market"
    accounts.consume(w, market, "parts", accounts.available(w, market, "parts"))
    db = Ledger(tmp_path)
    db.start("origin", w)
    db.enter("origin", "stock", actor="Jon")
    _, visit = db.run("stock", Command(kind="action", text="walk to Market"))
    assert prices.sold_out(visit, "Jon", "parts")
    assert "parts" in play.inquiry(visit, "prices").split("Sold out when observed")[1]
    accounts.make(visit, market, "parts", 1)
    assert not prices.sold_out(visit, "Jon", "parts")
    rev, away = db.run("stock", Command(kind="action", text="walk to Fields"))
    assert Ledger(tmp_path).replay("stock") == rev
    accounts.make(away, market, "parts", 1)
    assert prices.sold_out(away, "Jon", "parts") and not prices.sold_out(away, "Vera", "parts")
    away.at = DAY
    assert not prices.sold_out(away, "Jon", "parts")
