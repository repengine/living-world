"""Publication, personal awareness, custody and reading are independent."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, freight, offices, play, politics, water


@pytest.mark.parametrize("site", ["Ford", "Inn"])
def test_expiry_is_visible_at_the_current_source_even_without_a_named_announcer(site: str) -> None:
    w = opening(layout="districts")
    town = w.towns[0]
    w.services[town]["water"] = site
    for n, place in [("Jon", "Ford"), ("Alys", "Inn"), ("Mira", site)]:
        w.people[n].site = place
    w.civic.service["water " + town] = w.emit("Ada", "priority", "An earlier decision.")
    w.economy.water_until[town] = 1
    w.at = DAY
    clock.begin(w, Task(actor="Mira", verb="rest", units=2))
    water.renewable(w, town)
    event = w.events[-1]
    assert event.kind == "water rights" and event.site == site and not event.actor
    assert ("Jon" in event.audience) == (site == "Ford")
    assert ("Alys" in event.audience) == (site == "Inn")
    assert "Mira" not in event.audience
    w.emit("", "notice", "An entry with no known place.", town=town, public=True)
    assert not w.events[-1].audience
    w.emit("Vera", "notice", "A record made elsewhere.", town=w.towns[1], public=True)
    assert not w.events[-1].audience


def test_an_order_lapsing_at_the_stalls_is_not_published_at_the_old_signers_house() -> None:
    w = opening(layout="districts")
    town = w.towns[0]
    n = "Mira"
    w.people[n].site = w.people["Jon"].site = w.services[town]["market"]
    freight.commission(w, n, True)
    w.people[n].site = w.people["Alys"].site = "Inn"
    w.at = (w.civic.service["expiry grain " + town] + 1) * DAY
    assert not freight.standing(w, town)
    event = w.events[-1]
    assert "lapsed" in event.text and "Jon" in event.audience and n not in event.audience
    assert "Alys" not in event.audience
    topic = {"grain", "order"}
    hidden = decisions.shared_record(w, n, "Alys", topic)
    w.civic.service["grain " + town] = 1
    assert decisions.shared_record(w, n, "Alys", topic) == hidden and "cannot check" in hidden
    for person in (n, "Alys"):
        w.people[person].site = w.services[town]["landing"]
    assert "standing" in decisions.shared_record(w, n, "Alys", topic)


def test_a_later_visit_distinguishes_public_notice_from_reading_a_record(tmp_path: Path) -> None:
    w = opening(layout="districts")
    town = w.towns[0]
    a, b = "Jon", "Alys"
    w.people[a].site = w.people[b].site = "Inn"
    w.people["Mira"].site = w.services[town]["council"]
    politics.petition(w, "Mira", "road", "Ada")
    case = w.civic.hearings[-1]
    key = "chair " + town
    entry = "The chair spent twelve yesterday."
    w.civic.records[key] = entry
    offices.handover(w, town, "chair", a, case.source)
    assert a not in case.informed and a not in w.events[-1].audience
    assert not decisions.conversation(w, a, b, "Hearing on the road?")
    play.enter(w, a, "")
    assert "support Mira" not in play.suggestions(w)
    assert "Mira" not in play.inquiry(w, "hearing") and not w.people[a].readings
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor=a, verb="inspect", item=key))
    db = Ledger(tmp_path)
    db.start("office", w)
    for where in ("Square", "Hall"):
        rev, now = db.run("office", Command(kind="action", text="walk to " + where))
    assert "support Mira" in play.suggestions(now)
    assert "inspect " + key in play.suggestions(now) and key not in now.people[a].readings
    [seen] = [e for e in db.history("office", viewer=a) if e.kind == "posting"]
    assert now.civic.hearings[0].informed[a] == seen.number
    assert case.source in seen.causes and seen.site == "Hall" and seen.at == now.at
    assert all(e.number != seen.number for e in db.history("office", viewer=b))
    rev, read = db.run("office", Command(kind="action", text="inspect " + key))
    assert read.people[a].readings[key] == entry and read.at == now.at + 900
    rev, back = db.run("office", Command(kind="action", text="walk to Square"))
    assert "Mira" in play.inquiry(back, "hearing") and "support Mira" not in play.suggestions(back)
    assert db.replay("office") == rev
    back.people[b].site = back.people[a].site
    assert any("Mira" in s for s in decisions.conversation(back, a, b, "Hearing on the road?"))
    assert not decisions.conversation(back, b, a, "Hearing on the road?")
    assert "inspect " + key not in play.suggestions(back)
    with pytest.raises(Invalid):
        clock.begin(back, Task(actor=a, verb="inspect", item=key))


def test_a_filing_on_the_closing_minute_retains_its_actual_notice() -> None:
    w = opening(layout="districts")
    n = "Jon"
    w.people[n].site = "Inn"
    w.people["Mira"].site = "Hall"
    politics.petition(w, "Mira", "road", "Ada")
    hearing = w.civic.hearings[-1]
    assert n not in hearing.informed
    # Already in the office when available again, in time to file.
    w.people[n].site = "Hall"
    hearing.due = 120
    clock.begin(w, Task(actor=n, verb="oppose", target="Mira"))
    assert w.tasks[n].due == hearing.due
    clock.advance(w, hearing.due)
    seen = next(e for e in w.events if e.kind == "posting" and e.actor == n)
    vote = next(e for e in w.events if e.kind == "testimony" and e.actor == n)
    assert seen.number in vote.causes and hearing.source in seen.causes
