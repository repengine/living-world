"""A delayed response concerns a specific promise, claim or request."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain.state import Command, Invalid, Post, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, play, politics, staffing
from living_world.simulation.decisions import disabled


def instruction(w: World, words: str) -> Task:
    play.step(w, Command(kind="order", text="in 30 minutes, " + words), disabled)
    order = w.orders[-1]
    assert order.anchored and not order.roles and not order.holds and not order.locks
    assert order.target in play.notebook(w)["Instructions"][-1]
    return order


def perform(w: World, actor: str, verb: str, target: str = "", item: str = "") -> None:
    w.stopping = 0
    t = Task(actor=actor, verb=verb, target=target, item=item)
    clock.begin(w, t)
    if actor in w.tasks:
        clock.advance(w, t.due)
    assert not w.tasks and w.events[-1].kind != "blocked"


@pytest.mark.parametrize("replacement", ["", "pledge", "project"])
def test_an_order_cannot_accept_another_undertaking(tmp_path: Path, replacement: str) -> None:
    w = opening()
    play.enter(w, "Willa", "")
    perform(w, "Jori", "pledge", "Willa", "coins")
    order = instruction(w, "accept Jori")
    assert order.agreement == w.society.offers[0].event
    if replacement:
        perform(w, "Jori", "decline", "Willa")
        perform(w, "Jori", replacement, "Willa", "gather" if replacement == "project" else "coins")
        assert w.society.offers[0].event != order.agreement
    db = Ledger(tmp_path)
    db.start("reply", w)
    rev, after = db.run("reply", Command(kind="wait", until=order.due))
    assert Ledger(tmp_path).replay("reply") == rev
    [proposal] = after.society.offers
    assert not after.orders and after.at == order.due
    if replacement:
        assert not proposal.accepted and after.events[-1].kind == "missed order"
        assert "original" in after.events[-1].text
        assert "accept Jori" in play.suggestions(after)
        _, renewed = db.run("reply", Command(kind="action", text="accept Jori"))
        assert renewed.society.offers[0].accepted
    else:
        assert proposal.accepted and proposal.event in after.events[-1].causes


def test_a_vote_cannot_follow_the_sponsor_to_a_different_measure() -> None:
    w = opening()
    play.enter(w, "Ruan", "")
    politics.petition(w, "Alys", "levy", "")
    w.civic.hearings[0].due = 600
    order = instruction(w, "support Alys")
    clock.advance(w, 600)
    assert not w.civic.hearings
    politics.petition(w, "Alys", "relief", "")
    second = w.civic.hearings[0]
    assert order.agreement != second.source and "Ruan" in second.informed
    w.stopping = 0
    clock.advance(w, order.due)
    assert not w.orders and "Ruan" not in w.tasks and "Ruan" not in second.support
    assert w.events[-1].kind == "missed order"
    play.step(w, Command(kind="action", text="support Alys"), disabled)
    assert "Ruan" in second.support
    w.check()


def test_an_identical_new_application_requires_its_own_signature() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    loom = Post(
        town="Greyhaven", name="loom", skill="weave", wage=6, capacity=1, minimum=1, public=False
    )
    w.civic.posts.append(loom)
    w.people["Vera"].skills["weave"] = 2
    perform(w, "Vera", "apply", item="loom")
    order = instruction(w, "appoint Vera")
    perform(w, "Vera", "withdrawal")
    perform(w, "Vera", "apply", item="loom")
    assert (
        staffing.application(w, Task(actor="Mira", verb="appoint", target="Vera")).event
        != order.agreement
    )
    play.step(w, Command(kind="wait", until=order.due), disabled)
    assert w.at == order.due and w.events[-1].kind == "missed order"
    assert not loom.members and "Vera" in w.civic.applications and "Mira" not in w.tasks
    play.step(w, Command(kind="action", text="appoint Vera"), disabled)
    assert loom.members["Vera"] and "Vera" not in w.civic.applications
    w.check()


def test_a_repayment_order_cannot_be_reused_for_a_later_debt() -> None:
    w = opening()
    n, k = "Willa", "Jori"
    play.enter(w, n, "")
    w.people[n].debts[k] = 1
    order = instruction(w, "repay 1 Jori")
    assert not order.agreement  # predates retained events
    perform(w, n, "repay", k)
    assert not w.people[n].debts
    # A second promise for the same amount, in the same direction.
    w.people[n].debts[k] = 1
    w.economy.loan_source[n] = {k: w.emit(k, "loan", "New terms.", audience=[k, n])}
    before = w.people[n].coins
    clone = World.model_validate_json(w.model_dump_json())
    clock.advance(clone, order.due + 60)
    assert clone.people[n].coins == before and clone.people[n].debts[k] == 1
    assert clone.events[-1].kind == "missed order"
    clone.check()


@pytest.mark.parametrize(
    "words", ["accept Jori", "fulfill Jori", "host Jori", "appoint Jori", "answer Jori", "repay 1 Jori"]
)
def test_a_blank_instruction_to_answer_a_future_proposal_is_not_authority(words: str) -> None:
    w = opening()
    play.enter(w, "Willa", "")
    with pytest.raises(Invalid, match="existing matter"):
        instruction(w, words)
    assert not w.orders and not w.tasks and not w.at
