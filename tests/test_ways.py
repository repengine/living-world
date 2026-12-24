"""A requested outcome needs an actual route, authority and elapsed occupation."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, directions, play
from living_world.simulation.decisions import disabled


def do(w: World, text: str) -> None:
    play.step(w, Command(kind="action", text=text), disabled)
    w.check()


@pytest.mark.parametrize("seed,result", [(41, "success"), (42, "setback"), (47, "cost")])
def test_crossing_reaches_the_place_once_on_replay(tmp_path: Path, seed: int, result: str) -> None:
    db = Ledger(tmp_path)
    w = opening(seed)
    db.start("day", w)
    db.enter("day", "kit", "Kit")
    for text in ("request passage to Keep", "attempt cross the guarded bridge to the Keep"):
        rev, w = db.run("kit", Command(kind="action", text=text))
    check = next(e for e in db.history("kit") if e.check)
    assert check.check and check.check.result == result
    assert check.check.input["cursor"] == 0 and w.streams["crossing"] == len(check.check.dice) == 2
    assert w.at == 35 * 60
    assert w.people["Kit"].site == ("Square" if result == "setback" else "Keep")
    assert w.people["Kit"].labor == 8 - int(result == "cost")
    assert w.permits[0].source in check.causes and Ledger(tmp_path).replay("kit") == rev


def test_guard_cannot_be_bypassed_through_another_verb_or_a_stale_permit() -> None:
    w = opening()
    play.enter(w, "Kit", "")
    for text in (
        "walk to Keep",
        "go to the Keep",
        "cross the bridge to Keep",
        "cross a broken beam",
        "cross the canal to Keep",
    ):
        with pytest.raises(Invalid):
            do(w, text)
    assert w.at == 0 and not w.streams.get("crossing")
    w.people["Ada"].reputation["Kit"] = -10
    do(w, "ask for access to Keep")
    assert w.events[-1].kind == "permission refused" and not w.permits
    w.people["Ada"].reputation.clear()
    do(w, "request passage to the Keep from Ada")
    assert w.permits[0].authority == "Ada" and "permission" in directions.describe(w, "Kit")[-1]
    clock.begin(w, play.parse(w, "go to Keep", "", disabled))
    clock.advance(w, w.at + 600)
    do(w, "interrupt")
    assert w.suspended["Kit"].due == 1200
    clock.begin(w, Task(actor="Ada", verb="revoke passage", item="Keep", target="Kit"))
    clock.advance(w, w.at + 300)
    with pytest.raises(Invalid, match="permission"):
        do(w, "resume")
    assert not w.streams.get("crossing") and w.people["Kit"].site == "Square"
    w.check()


def test_crossing_rechecks_post_and_expiry_before_it_draws() -> None:
    w = opening()
    play.enter(w, "Kit", "")
    do(w, "request passage to Keep")
    w.permits[0].expires = w.at + 1200
    do(w, "walk to Keep")
    assert w.events[-1].kind == "blocked" and not w.streams.get("crossing")
    do(w, "request passage to Keep")
    w.civic.leaders["Greyhaven"] = "Mira"
    with pytest.raises(Invalid):
        do(w, "go to Keep")


def house() -> World:
    w = opening()
    w.economy.assets["Inn chambers roof"].condition = 0
    play.enter(w, "Ewan", "")
    return w


def test_roof_actually_reopens_spare_rooms_and_uses_a_real_board(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    w = house()
    db.start("room", w)
    for text in ("ask to repair the leaking inn roof", "buy boards", "walk to Inn"):
        rev, w = db.run("room", Command(kind="action", text=text))
    assert "spare rooms are closed" in play.scene(w)
    assert any("patching" in x for x in play.notebook(w)["Local routes"])
    control = w.model_copy(deep=True)
    do(control, "walk to Square")
    do(control, "shelter Fara")
    assert any(e.kind == "lodging unavailable" for e in control.events)
    paid = w.at
    rev, w = db.run("room", Command(kind="action", text="patch the leaking inn roof using boards"))
    assert w.at == paid + 2 * H and w.economy.assets["Inn chambers roof"].condition > 0
    assert "rain out" in play.scene(w) and w.people["Ewan"].inventory["boards"] == 0
    db.run("room", Command(kind="action", text="walk to Square"))
    rev, w = db.run("room", Command(kind="action", text="shelter Fara"))
    assert w.society.lodging["Ewan"].home == "Inn chambers" and w.society.lodging["Ewan"].consent
    assert Ledger(tmp_path).replay("room") == rev


def test_no_repairs_on_someone_elses_roof_after_withdrawal() -> None:
    w = house()
    do(w, "buy boards")
    with pytest.raises(Invalid, match="Visit the inn"):
        do(w, "patch the inn roof")
    do(w, "go to Inn")
    with pytest.raises(Invalid, match="permission"):
        do(w, "repair the inn roof")
    do(w, "ask to repair the inn roof")
    assert not w.permits  # owner is in the square
    do(w, "go to Square")
    do(w, "ask to repair the inn roof")
    do(w, "go to Inn")
    p = w.people["Ewan"]
    before = p.labor
    clock.begin(w, play.parse(w, "patch the inn roof", "", disabled))
    assert not p.inventory.get("boards")
    clock.advance(w, w.at + H)
    clock.begin(w, Task(actor="Fara", verb="revoke repairs", item="Inn chambers", target="Ewan"))
    clock.advance(w, w.at + H)
    assert p.inventory["boards"] == 1 and p.labor == before - 2
    assert w.permits[-1].revoked and not w.economy.assets["Inn chambers roof"].condition
    assert not w.economy.occupied and any(e.kind == "blocked" for e in w.events)
    w.check()


def test_expression_does_not_change_other_people_or_material_truth() -> None:
    w = opening()
    play.enter(w, "Kit", "")
    do(w, "I whistle a tune")
    assert w.at == 600 and w.events[-1].kind == "expression" and "Bess" in w.events[-1].audience
    assert not w.events[-1].check and not w.events[-1].changes
    with pytest.raises(Invalid):
        do(w, "sing and steal the crown")


def test_the_same_repair_permission_applies_to_an_ordinary_residence() -> None:
    w = opening()
    home = w.people["Mira"].home
    roof = w.economy.assets[home + " roof"]
    roof.condition = 0
    play.enter(w, "Ewan", "")
    do(w, "buy 2 wood")
    method = f"patch the roof at {home} with wood"
    with pytest.raises(Invalid, match="permission"):
        do(w, method)
    do(w, f"ask to repair the {home} roof")
    assert w.permits[-1].authority == "Mira" and w.permits[-1].subject == home
    start = w.at
    do(w, method)
    assert w.at == start + 2 * H and roof.condition > 0 and roof.maker == "Ewan"
    assert w.people["Ewan"].inventory["wood"] == 0
    assert w.economy.assets["Inn chambers roof"].maker != "Ewan"
