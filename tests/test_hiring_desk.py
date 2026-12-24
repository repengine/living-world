"""Meeting an applicant is insufficient to learn what they filed."""

import pytest
from operations import complete_activity
from test_opportunities import trade_post

from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, play, staffing


@pytest.mark.parametrize(
    ("office", "applicant", "role"), [("council", "Nell", "watch"), ("market", "Vera", "assistant")]
)
def test_papers_are_left_at_their_desk_and_cannot_be_answered_by_accident(
    office: str, applicant: str, role: str
) -> None:
    w = opening(both=False)
    if role == "assistant":
        trade_post(w)
        w.people[applicant].skills["weave"] = 2
    desk = staffing.name(w, "Greyhaven", role)
    official = staffing.vacancy(w, desk).issuer
    w.people[official].site = "Inn"
    play.enter(w, official, "")
    complete_activity(w, applicant, "apply", role)
    paper = w.civic.applications[applicant]
    filing = w.current_event(paper.event)
    assert filing and filing.audience == [applicant] and not paper.received
    assert not paper.known(official)
    falsified = w.model_copy(deep=True)
    falsified.civic.applications[applicant].received = paper.event
    with pytest.raises(Invalid, match="receipt"):
        falsified.check()
    complete_activity(w, applicant, "move", "Inn")
    assert w.people[official].site == w.people[applicant].site
    assert not any(applicant in line for line in play.notebook(w)["Staffing"])
    assert "appoint " + applicant not in play.suggestions(w)
    with pytest.raises(Invalid, match="current application"):
        clock.begin(w, Task(actor=official, verb="reject", target=applicant))
    with pytest.raises(Invalid, match="existing matter"):
        clock.schedule(w, Task(actor=official, verb="appoint", target=applicant), 600, "reply")
    with pytest.raises(Invalid, match=office):
        clock.begin(w, Task(actor=applicant, verb="withdrawal"))
    w = World.model_validate_json(w.model_dump_json())
    complete_activity(w, official, "move", "Square")
    seen = w.civic.applications[applicant].received
    receipt = w.current_event(seen)
    assert receipt and receipt.actor == official and receipt.audience == [official]
    assert receipt.causes == [paper.event] and receipt.at == w.at and not receipt.for_viewer("Sol")
    assert any(applicant in line for line in play.notebook(w)["Staffing"])
    assert "appoint " + applicant not in play.suggestions(w)
    complete_activity(w, applicant, "move", "Square")
    assert "appoint " + applicant in play.suggestions(w)
    play.step(w, Command(kind="action", text="appoint " + applicant), decisions.disabled)
    result = w.current_event(staffing.name(w, "Greyhaven", role).members[applicant])
    assert result and {seen, paper.event} <= set(result.causes) and result.actor == official
    assert result.resolution and result.resolution.elapsed == 120
    w.check()


def test_an_unseen_withdrawal_does_not_erase_a_dated_memory_from_afar() -> None:
    w = opening(both=False)
    play.enter(w, "Ada", "")
    complete_activity(w, "Nell", "apply", "watch")
    form = w.civic.applications["Nell"]
    assert form.received == form.event
    complete_activity(w, "Ada", "move", "Inn")
    before = play.notebook(w)["Staffing"]
    assert any("Nell" in line for line in before)
    complete_activity(w, "Nell", "withdrawal")
    assert "Nell" not in w.civic.applications and play.notebook(w)["Staffing"] == before
    assert not w.events[-1].for_viewer("Ada")
    complete_activity(w, "Ada", "move", "Square")
    assert "appoint Nell" not in play.suggestions(w)
    w.check()


def test_an_official_asleep_at_the_desk_and_an_applicant_asleep_during_the_reply() -> None:
    w = opening(both=False)
    play.enter(w, "Ada", "")
    clock.begin(w, Task(actor="Ada", verb="rest", units=1))
    complete_activity(w, "Nell", "apply", "watch")
    form = w.civic.applications["Nell"]
    assert not form.received and not any("Nell" in line for line in play.notebook(w)["Staffing"])
    clock.advance(w, H)
    assert form.received > form.event and w.stopping == form.received
    play.step(w, Command(kind="wait", until=H + 1), decisions.disabled)
    assert w.at == H + 1 and "appoint Nell" in play.suggestions(w)
    clock.begin(w, Task(actor="Ada", verb="appoint", target="Nell"))
    clock.begin(w, Task(actor="Nell", verb="rest", units=1))
    clock.advance(w, w.at + 120)
    assert w.at == H + 121 and "Ada" not in w.tasks
    assert "Nell" not in staffing.name(w, "Greyhaven", "watch").members
    assert w.events[-1].kind == "blocked" and "appoint Nell" not in play.suggestions(w)
    w.check()
