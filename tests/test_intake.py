"""A warning is useful only if the person can still do something about it."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import intake, play, production
from living_world.simulation.decisions import disabled


@pytest.mark.parametrize(
    ("n", "action", "minutes"), [("Jon", "carry water", 61), ("Kit", "travel for carry water", 87)]
)
def test_an_ordinary_wait_stops_while_the_suggested_remedies_fit_and_replays(
    tmp_path: Path, n: str, action: str, minutes: int
) -> None:
    w = opening(42, layout="districts") if n == "Kit" else opening()
    w.at = 18 * H
    db = Ledger(tmp_path)
    db.start("before", w)
    db.enter("before", "follow", n)
    _, early = db.run("follow", Command(kind="wait", until=DAY))
    assert early.at == 19 * H and early.waiting == DAY
    assert f"‘{action}’" in early.stop_reason and "‘eat 3’" in early.stop_reason
    assert f"{minutes} minutes" in early.stop_reason
    [note] = [e for e in db.history("follow", viewer=n) if e.kind == "intake warning"]
    assert set(note.audience) == {n} and note.urgent and note.until == DAY
    assert not early.economy.drink_credit.get(n) and not early.economy.eaten.get(n)
    for text in (action, "drink", "eat 3"):
        _, supplied = db.run("follow", Command(kind="action", text=text))
    assert supplied.at == early.at + (minutes + 15) * 60
    assert "You have had water today." in play.inquiry(supplied, "health")
    assert not intake.reminder(supplied, n)
    rev, after = Ledger(tmp_path).run("follow", Command(kind="wait", until=DAY))
    assert after.at == DAY
    assert (
        "Yesterday you ate 3 portions and had water." in play.notebook(after)["Eating and drinking"][0]
    )
    assert not after.people[n].thirst and not after.people[n].hunger
    assert db.replay("follow") == rev
    after.check()


def thirsty(minutes: int) -> World:
    w = opening(42, layout="districts")
    w.at = DAY - minutes * 60
    play.enter(w, "Kit", "")
    return w


def test_last_known_journey_cannot_see_a_distant_empty_spring_or_omit_the_minute_to_drink() -> None:
    on_time = thirsty(87)
    late = thirsty(86)
    assert "travel for carry water" in on_time.stop_reason
    assert "travel for carry water" not in late.stop_reason and "eat 3" in late.stop_reason
    assert "travel for fetch water" in late.stop_reason
    play.step(late, Command(kind="action", text="travel for fetch water"), disabled)
    assert (
        late.at == DAY and late.economy.exposures["Kit"].drank == 1 and not late.economy.jar.get("Kit")
    )
    twin = on_time.model_copy(deep=True)
    spring = twin.economy.land[twin.people["Kit"].town].resources["water"]
    production.withdraw(spring, spring.stock)
    assert play.inquiry(on_time, "health") == play.inquiry(twin, "health")
    for w in (on_time, twin):
        play.step(w, Command(kind="action", text="travel for carry water"), disabled)
        assert w.people["Kit"].site == "Ford"
    assert on_time.at == DAY - 60 and not twin.economy.jar.get("Kit")
    play.step(on_time, Command(kind="action", text="drink"), disabled)
    assert on_time.at == DAY and on_time.economy.exposures["Kit"].drank == 1
    assert not intake.remedies(thirsty(14), "Kit")


def test_a_partial_purchase_and_a_later_meal_do_not_erase_the_cost_of_an_earlier_shortage() -> None:
    w = opening()
    n = "Jon"
    p = w.people[n]
    shop = p.town + " market"
    accounts.transfer(w, n, shop, "food", p.inventory["food"])
    pool = p.home + " pantry"
    accounts.transfer(w, pool, shop, "food", accounts.available(w, pool, "food"))
    price = w.economy.markets[p.town].prices["food"]
    accounts.transfer(w, n, shop, "coins", p.coins - price)
    play.enter(w, n, "")
    for end in (DAY, 2 * DAY):
        while w.at < end:
            play.step(w, Command(kind="wait", until=end), disabled)
            if w.at % DAY == 19 * H and end > DAY:
                assert "death" in w.stop_reason
    loss = w.economy.impairment[n]
    assert loss > 0 and "went without water" in play.inquiry(w, "health")
    assert "buy 1 food" in play.inquiry(w, "health")
    for action in ("buy 1 food", "eat"):
        play.step(w, Command(kind="action", text=action), disabled)
    info = play.inquiry(w, "what have I eaten?")
    assert "eaten 1 of today's 3" in info and "2 more portions" in info
    assert f"recover {loss} health" in info and p.health == 100 - loss
    w.check()
