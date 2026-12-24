"""An earlier request may concern a need or a quantity to be delivered."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, play, production


@pytest.mark.parametrize("item", ["food", "water"])
@pytest.mark.parametrize("contingent", [False, True])
def test_a_chosen_delivery_still_has_to_meet_the_announced_terms(item: str, contingent: bool) -> None:
    w = opening(42, False)
    n, k = "Alys", "Ruan"
    w.at = 7 * H
    play.enter(w, k, "")
    appeals.open_request(w, n, item, 1, k, contingent=contingent, submit=clock.begin)
    a = w.appeals[n]
    complete_activity(w, k, "volunteer", "", n)
    assert (
        a.pledged == [k] and ("if still needed" in play.notebook(w)["Open requests"][0]) == contingent
    )
    if item == "water":
        for owner in (k, n):
            complete_activity(w, owner, "carry", "water")
        assert not a.intake and not w.economy.drink_credit.get(n)
        complete_activity(w, n, "drink", "water")
    else:
        complete_activity(w, n, "eat", "food", units=1)
        assert not a.intake and w.economy.eaten[n] == 1
        complete_activity(w, n, "eat", "food", units=2)
    assert bool(a.intake) == contingent
    assert k not in a.informed and play.notebook(w)["Open requests"]
    before = accounts.totals(w)

    def count(actor: str) -> int:
        return w.economy.jar.get(actor, 0) if item == "water" else w.people[actor].inventory["food"]

    donor, diner = count(k), count(n)
    clock.begin(w, Task(actor=k, verb="answer", target=n, item=item, units=1))
    if contingent:
        assert k not in w.tasks and w.events[-1].kind == "unneeded delivery"
        corrupt = w.model_copy(deep=True)
        corrupt.appeals[n].intake = a.source
        with pytest.raises(Invalid, match="evidence of intake"):
            corrupt.check()
        assert (
            a.intake in w.events[-1].causes
            and k in a.informed
            and not play.notebook(w)["Open requests"]
        )
        assert count(k) == donor and count(n) == diner and not a.attempts
        assert not w.counters.get("assistance")
    else:
        assert w.tasks[k].due == w.at + 60 and w.tasks[n].attending == "answer"
        clock.advance(w, w.at + 60)
        assert count(k) == donor - 1 and count(n) == diner + 1 and n not in w.appeals
        assert a.attempts[k] and w.counters["resolved"]
    assert accounts.totals(w) == before
    w.check()


def test_a_drink_after_a_shortage_preserves_a_later_opportunity_to_help(tmp_path: Path) -> None:
    # Only the physical shortage is imposed. Nobody is directed to ask, volunteer, fetch or eat.
    w = opening(42, False)
    spring = w.economy.land[w.towns[0]].resources["water"]
    production.withdraw(spring, spring.stock - 1)
    spring.growth = 20
    n, k = "Una", "Fara"
    db = Ledger(tmp_path)
    db.start("dry", w)
    _, asked = db.run("dry", Command(kind="advance", until=DAY + 5 * 60))
    a = asked.appeals[n]
    assert asked.people[n].thirst and a.peer == k and k in a.pledged and a.contingent and not a.intake
    assert asked.economy.missed_drinks == 29
    trust = asked.people[n].bonds[k].trust
    _, after = Ledger(tmp_path).run("dry", Command(kind="advance", until=a.due))
    closed = next(e for e in after.events if e.kind == "request lapsed" and e.actor == n)
    assert a.source in closed.causes and after.economy.drink_credit[n] == 1
    assert any(
        e.number in closed.causes and e.actor == n and e.kind == "collection" for e in after.events
    )
    assert after.people[n].bonds[k].trust == trust and n not in after.appeals
    assert not any(e.actor == n and e.kind == "unkept word" for e in after.events)
    rev, later = db.run("dry", Command(kind="advance", until=5 * DAY))
    c = later.care_plans[n]
    assert c.carer == k and c.choice == "buy at the stalls" and c.delivery > closed.number
    assert c.delivered == 3 and c.eaten == 3 and not c.missed
    assert later.economy.exposures[n].eaten == 3
    assert Ledger(tmp_path).replay("dry") == rev
    later.check()


@pytest.mark.parametrize(("supply", "verb"), [("water", "carry"), ("food", "give"), ("food", "aid")])
def test_only_an_explicit_answer_may_rely_on_the_recipients_request(supply: str, verb: str) -> None:
    n, k = "Ewan", "Mira"
    w = opening()
    play.enter(w, n, "")
    w.people[n].reputation[k] = -50
    appeals.open_request(w, n, supply, 1, addressed=True, submit=clock.begin)
    a = w.appeals[n]
    before = accounts.totals(w)
    with pytest.raises(Invalid, match="agree first"):
        clock.begin(w, Task(actor=k, verb=verb, target=n, item=supply))
    assert w.appeals[n].amount == 1 and not w.tasks and accounts.totals(w) == before
    complete_activity(w, k, "answer", supply, n)
    assert n not in w.appeals and a.attempts[k] and not w.people[k].requests[n].amount
    assert w.at == (H if supply == "water" else 60)
    [exchange] = [e.resolution for e in w.events if e.resolution and e.resolution.operation == "answer"]
    assert exchange.attended == {n: 60} and exchange.completed
    w.check()
