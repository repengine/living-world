"""Ordinary objects, their custody, actual teaching and local physical effects."""

import json
from pathlib import Path

import pytest

from living_world.application.answers import Receipt
from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.infrastructure.inference import STANDARD, InferenceRecord
from living_world.settings.coast import opening
from living_world.simulation import accommodation, activities, clock, kin, making, play, shelter
from living_world.simulation.decisions import MODEL, Question, Reply, disabled


def act(w: World, text: str) -> None:
    play.step(w, Command(kind="action", text=text), disabled)
    w.check()


def kit() -> World:
    w = opening()
    play.enter(w, "Kit", "")
    return w


def test_whittling_and_giving_an_actual_object_across_restarts(tmp_path: Path) -> None:
    w = kit()
    assert play.parse(w, "go to Wood", "", disabled).item == "Wood"
    assert play.parse(w, "buy wood", "", disabled).item == "wood"
    db = Ledger(tmp_path)
    db.start("toy", w)
    with pytest.raises(Invalid, match="1 wood"):
        db.run("toy", Command(kind="action", text="whittle a toy"))
    for text in ("buy 2 wood", "whittle a toy", "give the toy to Mira", "make another toy"):
        rev, w = Ledger(tmp_path).run("toy", Command(kind="action", text=text))
    first, second = w.workshop.pieces.values()
    assert first.owner == first.holder == "Mira" and first.maker == second.maker == "Kit"
    assert first.design == second.design and first.source > first.origin
    assert second.owner == "Kit" and second.quality > first.quality
    assert accounts.totals(w)["handmade objects"] == 2 and w.economy.consumed["wood"] >= 2
    assert "carve a toy from wood" in play.notebook(w)["My methods"]
    assert first.origin in next(
        e.causes for e in db.history("toy", limit=500) if e.number == second.origin
    )
    assert any(
        m.kind == "gift" and m.other == "Kit" and "toy" in m.text for m in w.people["Mira"].memories
    )
    assert w.people["Mira"].bonds["Kit"].obligation == 0
    assert db.replay("toy") == rev
    second.holder = "no such person"
    with pytest.raises(Invalid, match="custody"):
        w.check()


def test_a_material_reservation_and_nothing_else_survives_interruption() -> None:
    w = kit()
    act(w, "buy wood")
    before = accounts.totals(w)
    clock.begin(w, play.parse(w, "make a wooden badger", "", disabled))
    assert w.people["Kit"].inventory["wood"] == 0 and accounts.totals(w) == before
    clock.advance(w, w.at + H - 1)
    act(w, "interrupt")
    assert w.people["Kit"].inventory["wood"] == 1 and not w.workshop.learned
    w = World.model_validate_json(w.model_dump_json())
    act(w, "resume")
    assert w.at == 3 * H and w.people["Kit"].labor == 5 and len(making.carried(w, "Kit")) == 1
    w.people["Mira"].reputation["Kit"] = -50
    act(w, "give the badger to Mira")
    assert w.events[-1].kind == "declined" and making.carried(w, "Kit")
    clock.begin(w, play.parse(w, "give the badger to Ewan", "", disabled))
    assert w.tasks["Ewan"].verb == "attend" and w.tasks["Ewan"].due == w.at + 60
    with pytest.raises(Invalid):
        clock.travel(w, "Ewan", "Alderwick")
    clock.advance(w, w.at + 59)
    activities.stop(w, "Ewan")
    clock.travel(w, "Ewan", "Alderwick")
    clock.advance(w, w.at + 1)
    assert "Kit" not in w.tasks and making.carried(w, "Kit") and not making.carried(w, "Ewan")
    w.people["Kit"].will = "Mira"
    kin.death(w, "Kit", "a fall")
    assert making.carried(w, "Mira")[0].owner == "Mira"
    w.check()


def test_demonstrating_a_new_method_occupies_both_people() -> None:
    w = kit()
    act(w, "buy wood")
    act(w, "whittle a toy")
    accounts.transfer(w, "Greyhaven market", "Bess", "wood", 1)
    clock.begin(w, play.parse(w, "show Bess how to make a toy", "", disabled))
    assert w.tasks["Bess"].verb == "attend" and w.tasks["Kit"].due == w.tasks["Bess"].due
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor="Bess", verb="work", item="build"))
    clock.advance(w, w.at + 600)
    act(w, "interrupt")
    assert "Bess" not in w.tasks and "Bess" not in w.workshop.learned
    w = World.model_validate_json(w.model_dump_json())
    act(w, "resume")
    assert w.people["Bess"].labor == 7 and w.people["Kit"].labor == 4
    assert w.workshop.learned["Kit"] == w.workshop.learned["Bess"]
    source = w.workshop.learned["Bess"]["toy"]
    method = w.workshop.pieces[source].design
    clock.begin(w, Task(actor="Bess", verb="make", item="toy", design=method, agreement=source))
    clock.advance(w, w.at + 2 * H)
    assert making.carried(w, "Bess")[0].maker == "Bess" and w.people["Bess"].inventory["wood"] == 0
    w.check()


def test_a_custom_cover_protects_food_then_wears_out() -> None:
    w = opening()
    play.enter(w, "Ewan", "")
    act(w, "buy cloth")
    act(w, "sew a storm sheet from cloth")
    home = w.people["Ewan"].home
    roof = w.economy.assets[home + " roof"]
    roof.condition = 0
    control = w.model_copy(deep=True)
    act(w, "cover my roof with the storm sheet")
    assert not making.carried(w, "Ewan")
    item = next(iter(w.workshop.pieces.values()))
    assert item.installed == home and item.condition == 1
    for branch in (control, w):
        assert accommodation.vacant(branch, home, ["Ruan"]) == (branch is w)
        branch.weather["Greyhaven"] = "rain"
        end = branch.at + 6 * H
        clock.begin(branch, Task(actor="Ewan", verb="rest", units=6))
        while branch.at < end:
            branch.stopping = 0
            clock.advance(branch, end)
        assert branch.people["Ewan"].recovery.disturbed == (6 * H if branch is control else 0)
        shelter.weather(branch, {home: ["Ewan"]})
        shelter.exposure(branch)
        branch.check()
    store = home + " pantry"
    assert control.economy.stock[store]["food"] + 1 == w.economy.stock[store]["food"]
    assert not control.people["Ewan"].clothing.sheltered and w.people["Ewan"].clothing.sheltered
    assert not item.installed and not item.condition and not roof.condition
    assert not accommodation.vacant(w, home, ["Ruan"])
    shelter.weather(w, {home: ["Ewan"]})
    assert control.economy.stock[store]["food"] == w.economy.stock[store]["food"]
    w.check()


def test_a_label_cannot_grant_function_and_unknown_inputs_are_not_fabricated() -> None:
    w = kit()
    for text in (
        "carve a ship from gold",
        "braid a rope from boards",
        "make a toy from wood and give it to Kit",
        "make another toy",
        "make a toy from wood and line it with scrap",
        "trace a line in sand",
    ):
        with pytest.raises(Invalid):
            act(w, text)
    assert w.at == 0
    act(w, "buy wood")
    act(w, "carve a waterproof cover")
    with pytest.raises(Invalid, match="sewing"):
        act(w, "cover my roof with the waterproof cover")
    assert not w.economy.produced.get("waterproof cover", 0)
    assert "waterproof cover" in play.notebook(w)["Handmade objects"][0]
    assert making.design("assemble a clasp from scrap and bind it with wool")
    assert making.design("fold a pocket from cloth")


def test_visible_marks_have_a_place_and_a_physical_history() -> None:
    w = kit()
    act(w, "trace a spiral in the dust")
    assert "spiral" in play.scene(w) and making.see(w, "Ewan")
    act(w, "go to Wood")
    assert not making.see(w, "Kit")
    act(w, "go to Square")
    act(w, "trace two circles in dust")
    assert "spiral" not in play.scene(w) and "two circles" in play.scene(w)
    first, second = w.workshop.inscriptions
    assert first.replaced == second.source
    act(w, "erase the mark from dust")
    assert second.replaced and not making.see(w, "Ewan")
    assert w.at == 45 * 60


def test_local_translation_proposes_a_new_method_then_reuses_it_offline(tmp_path: Path) -> None:
    answers: list[str] = []

    def interpretation(q: Question) -> Receipt:
        assert (
            q.role == "interpret" and "carve" in q.prompt() and "words" in str(q.grammar()["required"])
        )
        assert w.people["Ewan"].protected[0] not in q.prompt()
        answers.append(q.key())
        return Receipt(
            actor=q.actor,
            role=q.role,
            sample=InferenceRecord(
                model=STANDARD,
                input_tokens=190,
                output_tokens=20,
                seconds=0.8,
                text=json.dumps(
                    {"choice": 2, "words": "carve a sea horse from wood and trim it with scrap"}
                ),
            ),
        )

    db = Ledger(tmp_path, interpretation)
    w = kit()
    act(w, "buy wood")
    act(w, "buy scrap")
    w.local, w.model = True, MODEL
    db.start("local", w)
    _, p = db.run(
        "local", Command(kind="action", text="I pare down the wood into a sea horse with metal trim")
    )
    assert "sea horse" in p.suggestion and p.at == w.at and not p.workshop.pieces
    rev, p = db.run("local", Command(kind="action", text="try that"))
    assert p.at == w.at + 3 * H and not p.suggestion and len(answers) == 1
    assert making.carried(p, "Kit")[0].design.inputs() == {"wood": 1, "scrap": 1}
    assert Ledger(tmp_path).replay("local") == rev and db.usage("local")["calls"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        "carve a royal charter from wood",
        "give all coins to Ada",
        "work chop then strike Mira",
        "declare victory",
        "steal food Ewan",
    ],
)
def test_model_cannot_choose_a_result_or_recipient(bad: str) -> None:
    w = kit()
    w.local, w.model = True, MODEL
    play.step(
        w, Command(kind="action", text="do something unusual"), lambda q: Reply(choice=2, words=bad)
    )
    assert not w.suggestion and not w.workshop.pieces and w.at == 0
    with pytest.raises(Invalid):
        act(w, "try that")
