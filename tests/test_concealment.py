"""A missing object can be apparent without its taker being known."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, play, politics


@pytest.mark.parametrize("condition", ["watchful", "occupied", "elsewhere", "asleep"])
def test_anonymous_loss_and_better_evidence_use_one_draw(tmp_path: Path, condition: str) -> None:
    w = opening(2)
    witness = w.people["Nell"]
    witness.skills["watch"] = 1
    if condition == "occupied":
        clock.begin(w, Task(actor="Nell", verb="write", target="Alys", item="I can read this."))
    if condition == "elsewhere":
        witness.site = "Mill"
    if condition == "asleep":
        clock.begin(w, Task(actor="Nell", verb="rest", units=1))
    play.enter(w, "Ada", "")
    before = w.people["Ada"].inventory["food"]
    clock.begin(w, Task(actor="Mira", verb="steal", target="Ada", item="food"))
    db = Ledger(tmp_path)
    db.start("loss", w)
    rev, after = db.run("loss", Command(kind="wait", until=H))
    assert after.at == 120 and after.streams["theft:Mira"] == 2
    assert after.people["Ada"].inventory["food"] == before - 1
    [truth] = [e for e in db.history("loss") if e.kind == "theft"]
    assert truth.check and truth.check.result == "cost" and truth.check.dice == [5, 2]
    assert all(side.dice == truth.check.dice for side in truth.check.comparisons.values())
    [private] = [e for e in db.history("loss", viewer="Mira") if e.kind == "theft"]
    assert private.check and not private.check.comparisons and not private.observations
    assert "Ada" not in truth.audience and not truth.met
    [seen] = [e for e in db.history("loss", viewer="Ada") if e.number == truth.number]
    assert seen.text == after.stop_reason == "Someone took something from Ada."
    assert not seen.actor and not seen.resolution and not seen.check and not seen.changes
    assert not any("Mira" in m.text for m in after.people["Ada"].memories)
    assert not politics.fresh_evidence(after, "Ada", "Mira")
    sight = truth.for_viewer(witness.name)
    testimony = after.people[witness.name].beliefs.get("Mira / theft")
    if condition == "watchful":
        assert sight and sight.actor == "Mira" and not sight.check
        assert testimony and testimony.sources()[0].event == truth.number
    elif condition == "occupied":
        assert sight and not sight.actor and not testimony
    else:
        assert not sight and not testimony and witness.name not in truth.check.comparisons
    with pytest.raises(Invalid):
        play.step(after, Command(kind="action", text="arrest Mira"), decisions.disabled)
    assert not after.civic.imprisoned and db.replay("loss") == rev


@pytest.mark.parametrize("watch", [0, 3])
def test_a_bystander_can_notice_tampering_without_learning_the_address_or_contents(watch: int) -> None:
    w = opening(4)
    w.people["Bess"].skills["stealth"] = 3
    w.people["Nell"].skills["watch"] = watch
    text = "Are you still in port?"
    clock.begin(w, Task(actor="Alys", verb="write", target="Ruan", item=text))
    clock.advance(w, H)
    play.enter(w, "Bess", "")
    play.step(w, Command(kind="action", text="intercept letter for Ruan"), decisions.disabled)
    [e] = [e for e in w.events if e.kind == "letter intercepted"]
    assert text in e.text and e.check and e.check.result == "success"
    glimpse = e.for_viewer("Nell")
    if watch:
        assert glimpse and glimpse.text == "Someone slipped a letter out of the post."
        assert not glimpse.check and not glimpse.actor and not glimpse.causes
    else:
        assert not glimpse
    assert not w.people["Nell"].mailbox and not w.people["Ruan"].mailbox
    assert all(text not in m.text for m in w.people["Nell"].memories)
    w.check()


def test_another_incident_cannot_replace_the_one_the_official_acted_on() -> None:
    w = opening(4)
    clock.begin(w, Task(actor="Mira", verb="steal", target="Ada", item="food"))
    clock.advance(w, 120)
    incident = politics.fresh_evidence(w, "Ada", "Mira")
    assert incident and w.people["Ada"].bonds["Mira"].resentment
    arrest = Task(actor="Ada", verb="arrest", target="Mira")
    clock.begin(w, arrest)
    assert arrest.agreement == incident
    replacement = w.emit("Mira", "theft", "A second incident.", audience=["Mira", "Ada"])
    w.civic.suspicion["Ada"]["Mira"] = replacement
    clock.advance(w, arrest.due)
    assert not w.civic.imprisoned and not w.civic.adjudicated
    assert politics.fresh_evidence(w, "Ada", "Mira") == replacement
    w.check()
