"""Witnesses can perceive actions they cannot join, including across physical barriers."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world import browser
from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.perception import Volume
from living_world.domain.state import Command, Task, World
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, decisions, play

N, K, V, Z = "Ruan", "Alys", "Iona", "Bran"
WORDS = "I left it behind in the cabinet."


def setup_scene(here: str = "Harbor", there: str = "Inn") -> World:
    w = opening(layout="districts")
    for n in (N, K, Z):
        w.people[n].site = here
    w.people[V].site = there
    return w


@pytest.mark.parametrize("volume", ["private", "conversational", "projected"])
def test_reach_is_recorded_at_the_time_of_speech(tmp_path: Path, volume: Volume) -> None:
    w = setup_scene()
    play.enter(w, N, "")
    db = Ledger(tmp_path)
    db.start("dock", w)
    rev, after = db.run("dock", Command(kind="say", target=K, text=WORDS, volume=volume))
    [speech] = [e for e in db.history("dock") if e.kind == "speech"]
    assert speech.resolution and set(speech.met) == {N, K} and set(speech.audience) == {N, K}
    for n, heard in ((K, True), (V, volume == "projected"), (Z, volume != "private")):
        [visible] = [e for e in db.history("dock", viewer=n) if e.number == speech.number]
        assert (WORDS in visible.text) == heard
        [memory] = [m for m in after.people[n].memories if m.event == visible.number]
        assert (WORDS in memory.text) == heard and memory.shared == (n == K)
        assert not visible.observations
        if n != K:
            assert not visible.counterparty and not visible.met and visible.audience == [n]
            assert not visible.resolution and not visible.causes
            assert visible.channel == memory.via == ("sound" if heard else "sight")
            assert not any(
                WORDS in e.text for e in db.history("dock", viewer=n) if e.number != visible.number
            )
    assert not any(e.number == speech.number for e in db.history("dock", viewer="Mira"))
    assert db.replay("dock") == rev


@pytest.mark.parametrize(
    "condition",
    ["open", "beyond", "screen", "closed", "whisper", "walking", "asleep", "far", "other town"],
)
def test_only_what_arrives_can_stop_a_wait(tmp_path: Path, condition: str) -> None:
    w = setup_scene("Square", "Hall")
    play.enter(w, V, "")
    town = w.people[N].town
    line = w.ways[town]["Square"].lines["Hall"]
    if condition == "open":
        line.sight = True
    if condition == "beyond":
        line.metres = w.reach.conversation + 1
    if condition == "closed":
        line.sound = False
    if condition == "walking":
        clock.begin(w, Task(actor=V, verb="move", item="Square"))
    if condition == "asleep":
        clock.begin(w, Task(actor=V, verb="rest"))
    if condition == "far":
        w.people[V].site = "Market"
    if condition == "other town":
        w.people[V].town = w.towns[1]
    w.watches = ["cabinet"]
    talk = Task(
        actor=N,
        verb="speak",
        target=K,
        words=WORDS,
        volume="private" if condition == "whisper" else "conversational",
    )
    clock.begin(w, talk)
    assert not w.stopping
    db = Ledger(tmp_path)
    db.start("at the hall", w)
    rev, after = db.run("at the hall", Command(kind="wait", until=120))
    seen = [e for e in db.history("at the hall", viewer=V) if WORDS in e.text]
    hears = condition in {"open", "screen"}
    assert after.at == (talk.due if hears else 120)
    assert (WORDS in after.stop_reason) == hears and (WORDS in str(after.trail)) == hears
    assert any(WORDS in m.text for m in after.people[V].memories) == hears
    assert bool(seen) == hears
    if hears:
        [glimpse] = seen
        assert (glimpse.actor == N) == (condition == "open")
        if condition == "screen":
            assert not glimpse.site and not glimpse.actor and N not in glimpse.text
            assert not any(m.other == N and WORDS in m.text for m in after.people[V].memories)
    assert N not in play.nearby(after) and N not in play.listeners(after)
    assert db.replay("at the hall") == rev


@pytest.mark.parametrize(("verb", "kind"), [("give", "aid"), ("answer", "assistance")])
def test_a_witness_sees_a_transfer_without_access_to_its_private_terms(
    tmp_path: Path, verb: str, kind: str
) -> None:
    w = setup_scene()
    play.enter(w, V, "")
    w.watches = ["handed"]
    if verb == "answer":
        appeals.open_request(w, K, "food", 2, N, addressed=True, submit=clock.begin)
    task = Task(actor=N, verb=verb, target=K, item="food", units=2)
    before = w.people[K].inventory["food"]
    clock.begin(w, task)
    db = Ledger(tmp_path)
    db.start("at the inn", w)
    rev, after = db.run("at the inn", Command(kind="wait", until=120))
    assert after.at == task.due and after.people[K].inventory["food"] == before + 2
    [transfer] = [e for e in db.history("at the inn") if e.kind == kind]
    assert transfer.movement and transfer.movement.amount == 2 and "2 food" in transfer.text
    [sighting] = [e for e in db.history("at the inn", viewer=V) if e.number == transfer.number]
    assert sighting.text == after.stop_reason == f"{N} handed something to {K}."
    assert not sighting.movement and not sighting.changes and not sighting.causes
    assert not sighting.met and not sighting.resolution and not sighting.check
    [memory] = [m for m in after.people[V].memories if m.event == sighting.number]
    assert memory.text == sighting.text and not memory.shared
    assert "2 food" not in str(after.trail)
    assert not any("2 food" in line for line in decisions.personal(after, V))
    with pytest.raises(Invalid):
        play.step(after, Command(kind="action", text=f"give 1 food {N}"), decisions.disabled)
    assert after.people[N].inventory["food"] == w.people[N].inventory["food"]
    assert db.replay("at the inn") == rev


def test_browser_applies_volume_only_to_the_current_speakers_words(tmp_path: Path) -> None:
    w = setup_scene()
    play.enter(w, N, "")
    ledger = Ledger(tmp_path)
    ledger.start("wharf", w)
    app = browser.player(ledger, "wharf")
    headers = {"Origin": "http://testserver"}
    draft = {"kind": "say", "revision": "0", "target": K, "text": WORDS}
    with TestClient(app) as client:
        page = client.get("/")
        assert 'name="volume"' in page.text and 'value="private" selected' in page.text
        too_loud = client.post("/", headers=headers, data={**draft, "volume": "whole world"})
        assert too_loud.status_code == 409 and "how loudly" in too_loud.text and WORDS in too_loud.text
        assert ledger.load("wharf")[0] == 0
        accepted = client.post("/", headers=headers, data={**draft, "volume": "projected"})
        assert accepted.status_code == 200 and WORDS in accepted.text and f"{K} says" in accepted.text
    heard = ledger.history("wharf", viewer=V)
    assert sum(WORDS in e.text for e in heard) == 1
    assert not any(e.kind == "reply" for e in heard)
    assert ledger.replay("wharf") == 1


def test_sight_is_limited_at_the_moment_of_delivery() -> None:
    w = setup_scene()
    play.enter(w, V, "")
    town = w.people[N].town
    line = w.ways[town]["Harbor"].lines["Inn"]
    line.metres = w.reach.recognition
    first = Task(actor=N, verb="give", target=K, item="food", units=1)
    clock.begin(w, first)
    out_of_range = w.model_copy(deep=True)
    out_of_range.ways[town]["Harbor"].lines["Inn"].metres += 1
    for current in (w, out_of_range):
        clock.advance(current, first.due)
        [gift] = [e for e in current.events if e.kind == "aid"]
        assert (gift.for_viewer(V) is not None) == (current is w)
        assert current.people[K].inventory["food"] == w.people[K].inventory["food"]
        current.check()
    w.ways[town]["Inn"].lines["Harbor"] = line.model_copy()
    with pytest.raises(Invalid):
        w.check()


@pytest.mark.parametrize("blocked", [True, False])
def test_a_witness_to_repayment_cannot_infer_the_debt_or_its_settlement(blocked: bool) -> None:
    w = setup_scene()
    p = w.people[N]
    p.debts[K] = 5
    line = w.ways[p.town]["Harbor"].lines.get("Inn") or w.ways[p.town]["Inn"].lines["Harbor"]
    line.sight = not blocked
    play.enter(w, N, "")
    play.step(w, Command(kind="action", text=f"repay 3 {K}"), decisions.disabled)
    [paid] = [e for e in w.events if e.kind == "repayment"]
    assert p.debts[K] == 2 and paid.changes["debt"] == -3
    assert V not in paid.met and V not in paid.audience
    glimpse = paid.for_viewer(V)
    if blocked:
        assert not glimpse
    else:
        assert glimpse and glimpse.text == f"{N} handed something to {K}."
        assert not glimpse.changes and not glimpse.causes
    assert any(m.event == paid.number for m in w.people[V].memories) != blocked
    w.check()
