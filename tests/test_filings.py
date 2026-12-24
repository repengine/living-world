"""The public record distinguishes assent, time spent, delivery and its consequences."""

import pytest

from living_world.domain import accounts
from living_world.domain.state import H, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import activities, appeals, clock, politics


def docket(w: World, actor: str = "Alys", subject: str = "levy") -> int:
    """Leave this hearing ten minutes from its deadline, before the first shift."""
    politics.petition(w, actor, subject, "")
    hearing = w.civic.orders[-1]
    hearing.due = w.at + 600
    return politics.closing(hearing)


@pytest.mark.parametrize(
    "subject, sponsor, voter", [("levy", "Alys", "Ruan"), ("relief", "Cato", "Jon")]
)
def test_a_recorded_vote_requires_a_delivered_statement(subject: str, sponsor: str, voter: str) -> None:
    w = opening()
    closing = docket(w, sponsor, subject)
    bond(w.people[voter], sponsor).trust = 12
    busy = w.model_copy(deep=True)
    clock.begin(busy, Task(actor=voter, verb="audit"))
    remote = w.model_copy(deep=True)
    remote.people[voter].site = "Inn"
    for z in (busy, remote):
        clock.advance(z, 600)
        ballot = next(x for x in z.events if x.kind == "ballot")
        assert voter not in ballot.changes and not z.counters.get("testimony")
        assert z.civic.rate["Greyhaven"] == 6 and z.people[sponsor].coins == w.people[sponsor].coins
    coins = w.people[sponsor].coins
    clock.advance(w, closing)
    t = w.tasks[voter]
    assert t.due == 600 and t.verb == "support" and t.agreement == w.civic.orders[0].source
    assert w.civic.orders[0].support == [sponsor]
    assert next(e for e in w.events if e.number == t.decision).choice == "support"
    again = World.model_validate_json(w.model_dump_json())
    for z in (w, again):
        clock.advance(z, 600)
        vote = next(e for e in z.events if e.kind == "testimony" and e.actor == voter)
        assert vote.resolution and vote.resolution.elapsed == 120
        assert vote.number in next(e for e in z.events if e.kind == "ballot").causes
        if subject == "levy":
            assert z.civic.rate["Greyhaven"] == 5
        else:
            assert z.people[sponsor].coins == coins + 12
        z.check()
    assert again.model_dump_json() == w.model_dump_json()


def test_absence_refusal_abstention_and_interrupted_testimony_are_distinct() -> None:
    w = opening()
    w.people["Jon"].away = True
    closing = docket(w)
    w.people["Jon"].away = False
    bond(w.people["Jon"], "Alys").trust = 15
    bond(w.people["Mira"], "Alys").resentment = 12
    bond(w.people["Vera"], "Alys").trust = 3
    bond(w.people["Bess"], "Alys").trust = 9
    clock.advance(w, closing + 1)
    choices = {e.actor: e.choice for e in w.events if e.kind == "testimony decision"}
    assert "Jon" not in choices and choices["Vera"] == "abstain" and choices["Mira"] == "oppose"
    activities.stop(w, "Bess", suspend=True)
    clock.advance(w, w.at + 1)
    with pytest.raises(Invalid, match="no time"):
        activities.resume(w, "Bess")
    with pytest.raises(Invalid, match="no time"):
        clock.begin(w, Task(actor="Ruan", verb="support", target="Alys"))
    clock.advance(w, 600)
    ballot = next(e for e in w.events if e.kind == "ballot")
    assert ballot.changes == {"Alys": 1, "Mira": -1}
    docket(w)
    with pytest.raises(Invalid, match="new vote"):
        activities.resume(w, "Bess")
    w.check()


def test_meeting_people_seeing_books_and_holding_office() -> None:
    w = opening()
    w.people["Ada"].site = "Hall"
    with pytest.raises(Invalid, match="out of reach"):
        clock.begin(w, Task(actor="Ruan", verb="steal", target="Ada", item="food"))
    with pytest.raises(Invalid, match="council"):
        clock.begin(w, Task(actor="Ada", verb="divert"))
    clock.begin(w, Task(actor="Ruan", verb="audit"))
    with pytest.raises(Invalid, match="workspace"):
        clock.begin(w, Task(actor="Vera", verb="audit"))
    w.people["Ada"].site = "Square"
    clock.begin(w, Task(actor="Vera", verb="steal", item="food", target="Ada"))
    moved = w.model_copy(deep=True)
    moved.people["Ada"].site = "Hall"
    clock.advance(moved, 120)
    assert not moved.counters.get("theft") and not moved.streams.get("theft:Vera")
    clock.advance(w, 120)
    event = next(e for e in w.events if e.kind == "theft")
    assert event.check and event.check.dice and event.check.input["cursor"] == 0
    assert event.check.seed == w.seed and event.changes == {"food": 1}
    assert ("Ada" in event.audience) == (event.check.result != "success")
    w.check()


def test_delivery_requires_an_explanation_that_could_be_heard() -> None:
    w = opening()
    bond(w.people["Mira"], "Ruan").trust = 50
    appeals.open_request(w, "Ruan", "food", 1, "Mira")
    accounts.consume(w, "Mira", "food", w.people["Mira"].inventory["food"])
    clock.advance(w, 17 * H)
    assert w.tasks["Mira"].verb == "explain"
    assert not w.appeals["Ruan"].blocked
    interrupted = w.model_copy(deep=True)
    activities.stop(interrupted, "Mira")
    clock.advance(interrupted, 18 * H)
    assert not interrupted.appeals and interrupted.counters["unkept word"]
    clock.advance(w, 18 * H)
    seen = next(e for e in w.events if e.kind == "explanation")
    assert seen.resolution and seen.resolution.elapsed == 900
    assert w.appeals["Ruan"].revised and seen.number in w.appeals["Ruan"].causes
    w.check()
