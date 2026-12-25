"""Family ties determine who should be told. They do not convey observations."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.knowledge import observed
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import Pregnancy
from living_world.settings.coast import opening
from living_world.simulation import clock, correspondence, decisions, kin, play


@pytest.mark.parametrize("where", ["asleep", "other street", "beside"])
def test_a_parent_can_learn_of_a_birth_once_in_person_or_later_by_post(where: str) -> None:
    w = opening(layout="districts")
    n, k = "Iona", "Ewan"
    p = w.people[k]
    p.site = "Square" if where == "other street" else w.people[n].site
    w.people[n].pregnancy = Pregnancy(other=k, due=1, event=w.emit(n, "expecting", "Expecting."))
    w.at = DAY - H
    if where == "asleep":
        clock.begin(w, Task(actor=k, verb="rest", units=2))
    clock.advance(w, DAY)
    child = w.people[n].children[-1]
    [birth] = [e for e in w.events if e.kind == "birth"]
    here = where == "beside"
    assert (k in birth.audience) == here
    assert (child in p.known_children) == (child in p.bonds) == here
    queued = [m for m in w.society.notices if m.recipient == k and m.subject == child]
    assert len(queued) == int(not here)
    if queued:
        assert queued[0].source == birth.number and queued[0].due == 2 * DAY
    clock.advance(w, DAY * 2 - 1)
    assert (child in p.known_children) == here
    clock.advance(w, 2 * DAY)
    assert child in p.known_children and child in p.bonds
    later = [
        e for e in w.events if e.actor == k and e.kind == "family notice" and birth.number in e.causes
    ]
    assert len(later) == int(not here)
    w.check()


def test_a_wakeful_witness_and_sleeping_relative_learn_of_the_same_loss_at_different_times() -> None:
    w = opening(layout="districts")
    n = "Iona"
    partner, child = w.people["Ewan"], w.people["Kit"]
    child.site = partner.site = w.people[n].site
    clock.begin(w, Task(actor=partner.name, verb="rest", units=2))
    kin.death(w, n, "illness")
    [loss] = [e for e in w.events if e.kind == "death"]
    assert child.losses[n] == loss.number and child.grief and n in child.inheritances
    assert partner.name not in loss.audience and not partner.grief and partner.known_partner == n
    assert n not in partner.inheritances and not partner.estate_source
    assert not play.claims(w, child.name)
    clock.advance(w, DAY)
    [news] = [
        e
        for e in w.events
        if e.actor == partner.name and loss.number in e.causes and e.kind == "family notice"
    ]
    assert partner.losses[n] == news.number and not partner.known_partner and partner.grief
    assert partner.inheritances[n] == partner.estate_source > news.number
    assert child.losses[n] == loss.number
    w.check()


def test_meeting_the_heir_cannot_replace_receipt_of_the_estate_terms() -> None:
    w = opening(layout="districts")
    n, k = "Iona", "Kit"
    for name in (k, "Ewan"):
        w.people[name].site = "Inn"
    kin.death(w, n, "illness")
    assert w.society.probate[n].heir == "Ewan"
    assert not play.claims(w, k)
    with pytest.raises(Invalid, match="claim"):
        clock.begin(w, Task(actor=k, verb="contest", target=n))
    w = World.model_validate_json(w.model_dump_json())
    w.at = DAY
    correspondence.deliver(w)
    assert play.claims(w, k) == [n]
    learned = w.people[k].inheritances[n]
    assert any(e.number == learned and e.kind == "family notice" for e in w.events)
    clock.begin(w, Task(actor=k, verb="contest", target=n))
    clock.advance(w, w.tasks[k].due)
    assert w.society.probate[n].ruling == "held"
    ruling = w.current_event(w.society.probate[n].event)
    assert ruling and learned in ruling.causes
    w.check()


def test_a_glimpse_cannot_become_firsthand_evidence_when_the_journal_turns_over(tmp_path: Path) -> None:

    w = opening()
    play.enter(w, "Kit", "")

    play.step(w, Command(kind="say", target="Ewan", text="Look over here."), decisions.disabled)
    [speech] = [e for e in w.events if e.kind == "speech"]
    n = "Iona"
    assert speech.for_viewer(n) and not observed(w, n, speech.number)
    assert any(m.event == speech.number for m in w.people[n].memories)
    db = Ledger(tmp_path)
    db.start("room", w)
    _, w = db.load("room")
    assert not w.current_event(speech.number)
    assert not observed(w, n, speech.number) and observed(w, "Ewan", speech.number)


@pytest.mark.parametrize("player", [True, False])
@pytest.mark.parametrize("present", [True, False])
def test_receiving_family_news_preserves_control_of_the_response(player: bool, present: bool) -> None:
    w = opening(layout="districts")
    p = w.people["Ewan"]
    p.site = w.people["Iona"].site if present else "Square"
    if player:
        play.enter(w, p.name, "")
    kin.death(w, "Iona", "illness")
    if not present:
        assert "Iona" not in p.losses and not p.grief and p.known_partner == "Iona"
        assert p.name not in w.reconsider
        w.at = DAY
        correspondence.deliver(w)
    source = p.losses["Iona"]
    news = w.current_event(source)
    assert news and news.kind == ("death" if present else "family notice")
    assert not p.known_partner and p.inheritances["Iona"] > source
    clock.advance(w, w.at + 60)
    reactions = [
        e for e in w.events if e.actor == p.name and source in e.causes and e.channel == "inference"
    ]
    if player:
        assert not p.grief and not p.development.outlook and not reactions
    else:
        assert p.grief and p.development.outlook["bereavement"].event == source
        assert {e.kind for e in reactions} >= {"personal review", "decision"}
        assert all(e.at == news.at and not e.for_viewer("Kit") for e in reactions)
    w.check()
