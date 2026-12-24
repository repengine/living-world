"""Changing the hiring desk should change who has to go where, including after learning."""

from pathlib import Path

import pytest
from test_reconsideration import opening_for

from living_world.application.journal import Ledger
from living_world.domain.state import Command, H, Task, World
from living_world.simulation import clock, decisions, play


def council(skill: str, worker: str, n: str) -> World:
    w = opening_for(skill, worker)
    role = w.civic.posts[-1]
    role.public = True
    role.members["Bess"] = 0
    w.people["Bess"].skills[skill] = 1
    w.services["Greyhaven"]["council"] = "Inn"
    for person in (n, "Bess"):
        w.people[person].site = "Inn"
    p = w.people[n]
    assert skill not in p.skills and not p.development.discoveries and worker not in p.contacts
    return w


@pytest.mark.parametrize(
    ("skill", "worker", "n"), [("fish", "Ewan", "Sol"), ("repair", "Iona", "Sela")]
)
def test_qualification_can_prompt_a_return_but_cannot_reserve_a_place(
    tmp_path: Path, skill: str, worker: str, n: str
) -> None:
    # The player resigns. Nobody assigns the other person's trip, discovery, teacher or application.
    db = Ledger(tmp_path)
    db.start("home", council(skill, worker, n))
    db.enter("home", "change", "Bess")
    db.run("change", Command(kind="action", text="quit assistant"))
    _, out = db.run("change", Command(kind="wait", until=11 * H + 15 * 60))
    p = out.people[n]
    lead = next(d for d in p.development.discoveries.values() if d.offer.subject == "assistant")
    assert lead.offer.site == "Inn" and p.site == "Square" and p.skills[skill] == 1
    assert n not in out.civic.applications and n not in out.civic.posts[-1].members
    step = out.tasks[n]
    assert step.verb == "move" and step.item == "Inn" and step.due == out.at + 15 * 60
    rev, end = db.run("change", Command(kind="wait", until=12 * H))
    events = db.history("change", limit=end.serial)
    first, study, trip, file = [e for e in events if e.actor == n and e.kind == "decision"]
    assert (
        first.comparison and first.comparison.options["apply for assistant"].excluded == "unavailable"
    )
    assert first.at == 0 and lead.source in first.causes and lead.source in study.causes
    assert study.choice == f"ask {worker} to teach me {skill}" and study.site == "Square"
    learned = next(e for e in events if e.actor == n and e.kind == "learned" and e.skill == skill)
    assert trip.choice == "check the council about assistant" and learned.number in trip.causes
    assert trip.at == study.at + H and trip.comparison and lead.source in trip.causes
    assert "15 minutes" in trip.comparison.options[trip.choice].reason
    arrived = next(e for e in events if e.actor == n and e.kind == "arrived" and e.site == "Inn")
    assert arrived.resolution and arrived.resolution.elapsed == 900 and arrived.number < file.number
    assert file.choice == "apply for assistant" and file.at == arrived.at == step.due
    application = end.civic.applications[n]
    sent = events[application.event - 1]
    assert (
        sent.at == file.at + 300
        and sent.site == "Inn"
        and sent.resolution
        and sent.resolution.decision == file.number
    )
    assert n not in end.civic.posts[-1].members and not end.people[n].preferred_trade
    assert not file.for_viewer("Bess") and not sent.for_viewer(application.recipient)
    assert db.replay("change") == rev


def test_an_unseen_withdrawal_changes_what_is_found_on_arrival_not_the_decision_to_go() -> None:
    w = council("fish", "Ewan", "Sol")
    play.enter(w, "Bess", "")
    play.step(w, Command(kind="action", text="quit assistant"), decisions.disabled)
    n = "Sol"
    clock.advance(w, 10 * H + 1000)
    # Put the signer at the desk. Vary only the decision to close it.
    signer = w.civic.leaders["Greyhaven"]
    clock.begin(w, Task(actor=signer, verb="move", item="Inn"))
    clock.advance(w, w.tasks[signer].due)
    z = w.model_copy(deep=True)
    clock.begin(z, Task(actor=signer, verb="reserve", item="freeze staff"))
    revoke = next(e for e in z.events if e.kind == "payroll terms")
    assert not revoke.for_viewer(n)
    for sim in (w, z):
        clock.advance(sim, 11 * H + 15 * 60)
        assert sim.tasks[n].item == "Inn" and sim.people[n].site == "Square"
    left, right = (
        next(e for e in reversed(sim.events) if e.actor == n and e.kind == "decision") for sim in (w, z)
    )
    assert (
        left.choice == right.choice == "check the council about assistant"
        and left.changes == right.changes
    )
    assert revoke.number not in right.causes
    for sim in (w, z):
        clock.advance(sim, 12 * H)
        assert sim.people[n].site == "Inn"
        sim.check()
    assert n in w.civic.posts[-1].members and n not in z.civic.posts[-1].members
    blocked = next(
        d for d in z.people[n].development.discoveries.values() if d.offer.subject == "assistant"
    )
    decision = next(e for e in reversed(z.events) if e.kind == "decision" and e.actor == n)
    assert decision.choice == "keep my present routine" and blocked.withdrawn in decision.causes
    assert "apply for assistant" not in decision.changes
    assert not any(e.actor == n and e.kind == "application" for e in z.events)
