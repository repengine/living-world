"""An addressed remark and an exchange share acoustics and timing but differ in participation."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, conversation, decisions, play


@pytest.mark.parametrize("scheduled", [True, False])
def test_an_address_can_reach_someone_during_their_own_work(tmp_path: Path, scheduled: bool) -> None:
    w = opening()
    n, k = "Nell", "Bess"
    play.enter(w, n, "")
    job = Task(actor=k, verb="record", item="Remember the price, then wait.")
    clock.begin(w, job)
    db = Ledger(tmp_path)
    db.start("discussion", w)
    words = "See the rain, then decide."
    text = f"tell {k}, {words}"
    if scheduled:
        _, pending = db.run("discussion", Command(kind="order", text="in 10 seconds, " + text))
        assert not any(e.kind == "speech" for e in pending.events)
        rev, after = db.run("discussion", Command(kind="wait", until=35))
    else:
        rev, after = db.run("discussion", Command(kind="action", text=text))
    [message] = [e for e in after.events if e.kind == "speech"]
    assert (
        words in message.text
        and message.resolution
        and message.resolution.elapsed == conversation.duration(words)
    )
    assert message.at == message.resolution.elapsed + (10 if scheduled else 0)
    assert message.resolution.participants == [n] and set(message.met) == {n, k}
    assert not any(e.kind == "reply" for e in after.events)
    assert words not in str(message.for_viewer("Iona"))
    assert after.tasks[k] == job
    assert not after.people[n].record and not after.people[k].record
    assert db.replay("discussion") == rev


def test_presence_and_the_listeners_own_words_remain_required() -> None:
    w = opening()
    play.enter(w, "Bess", "")
    with pytest.raises(Invalid, match="reply"):
        clock.begin(w, Task(actor="Nell", target="Bess", verb="speak", words="Close the shop?"))
    with pytest.raises(Invalid):
        play.step(
            w,
            Command(kind="action", target="Alys", text="tell Nell, Good morning."),
            decisions.disabled,
        )
    w.people["Nell"].site = "Inn"
    with pytest.raises(Invalid):
        play.step(w, Command(kind="action", text="tell Nell, Good morning."), decisions.disabled)
    assert not w.replies
