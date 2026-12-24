"""A reason to notice another person's work does not supply their skill or facilities."""

from pathlib import Path

import pytest
from test_dependents import CHILD, G, short

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, methods, production


@pytest.mark.parametrize("condition", ["visible", "away", "busy day", "supplied"])
def test_a_hungry_observer_can_find_work_outside_their_trade(condition: str, tmp_path: Path) -> None:
    w = short(poor=True)
    p = w.people[G]
    town = p.town
    p.labor = 4 if condition == "busy day" else 5
    if condition == "supplied":
        accounts.endow(w, G, 0, {"food": 3})
    wild = w.economy.land[town].resources["wild"]
    production.withdraw(wild, wild.stock)
    w.services[town]["market"] = "Inn"
    if condition == "away":
        w.people["Sol"].site = "Fields"
        for item in ("pasture", "herd"):
            w.economy.land[town].resources[item].location = "Fields"
        w.services[town]["water"] = "Fields"
    assert "graze" not in methods.familiar(w, G)
    shift = Task(actor="Sol", verb="work", item="graze", work_for="private")
    clock.begin(w, shift)
    db = Ledger(tmp_path)
    db.start("care", w)
    _, w = db.run("care", Command(kind="advance", until=shift.due - 1))
    assert "graze" not in methods.familiar(w, G)
    _, w = db.run("care", Command(kind="advance", until=shift.due))
    p = w.people[G]
    care = w.care_plans[CHILD]
    assert not p.skills.get("graze") and "graze" not in p.practice
    if condition in {"visible", "busy day"}:
        source = w.people["Sol"].routine.outcome
        assert methods.familiar(w, G)["graze"] == source
        note = p.examples["Sol"]["graze"]
        assert "food" in note.text and "wool" in note.text
        seen = next(e for e in w.events if e.number == source).for_viewer(G)
        assert seen and not seen.changes and not seen.beneficiary
        if condition == "visible":
            assert care.choice == "work for food" and not care.delivered
            choice = next(e for e in w.events if e.kind == "meal plan" and e.actor == G)
            assert choice.choice == "graze" and source in choice.causes
            task = w.tasks[G]
            assert task.batch and task.batch.improvised and task.batch.rank == 0
            assert task.due == shift.due + 5 * H and not p.inventory["food"]
            rev, done = db.run("care", Command(kind="advance", until=task.due))
            assert done.care_plans[CHILD].delivered == 3 and done.people[CHILD].inventory["food"] == 3
            worker = done.people[G]
            assert worker.practice["graze"].count == 1 and not worker.labor
            assert worker.inventory["wool"] == 1 and not worker.inventory["food"]
            assert db.replay("care") == rev
            return
    else:
        assert "graze" not in methods.familiar(w, G)
    assert "work for food" not in care.options
    assert care.choice == ("provide" if condition == "supplied" else "ask for help")


@pytest.mark.parametrize("worker,skill,item", [("Bess", "build", "boards"), ("Ewan", "fish", "fish")])
@pytest.mark.parametrize("heard", [False, True])
def test_a_request_can_make_a_demonstration_relevant(
    worker: str, skill: str, item: str, heard: bool
) -> None:
    w = opening(42, False)
    n, k = "Nell", "Tarn"
    p = w.people[n]
    if skill == "build":
        for owner in n, worker:
            accounts.endow(w, owner, 0, {"wood": 2})

    def ask() -> None:
        reply = Task(actor=n, verb="speak", target=worker, words="What's your job?")
        clock.begin(w, reply)
        clock.advance(w, reply.due)

    ask()
    told = p.examples[worker][skill]
    assert told.occurrence == "reply" and skill not in methods.familiar(w, n)
    if heard:
        request = Task(actor=k, verb="request", target=n, item=item, units=2)
        clock.begin(w, request)
        clock.advance(w, request.due)
        assert p.requests[k].item == item
    shift = Task(actor=worker, verb="work", item=skill, work_for="private")
    clock.begin(w, shift)
    clock.advance(w, shift.due)
    ask()
    known = methods.familiar(w, n)
    assert (skill in known) == heard
    works = list(methods.producing(w, n, item))
    assert bool(works) == heard
    if heard:
        [offer] = works
        assert offer.evidence == (known[skill],) == (w.people[worker].routine.outcome,)
        assert not offer.batch.rank and offer.batch.hours > shift.effort
    assert not p.skills.get(skill) and not p.practice
    w.check()


def test_requests_use_the_settings_traded_goods_before_occupying_a_listener() -> None:
    w = opening()
    with pytest.raises(Invalid, match="tradable supply"):
        clock.begin(w, Task(actor="Nell", verb="request", target="Ewan", item="miracle"))
    assert not w.tasks and not w.appeals and not w.at
    w.economy.familiar = ["weave"]
    n = "Bran"
    accounts.endow(w, n, 0, {"wool": 2})
    [cloth] = methods.producing(w, n, "cloth")
    assert cloth.batch.skill == "weave" and not cloth.batch.rank
    assert "gather" not in methods.familiar(w, n)
