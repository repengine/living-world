"""Real branch persistence, isolation and private work across process lifetimes."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world.application.answers import Receipt
from living_world.application.journal import Ledger
from living_world.application.library import JOURNAL, home
from living_world.browser import player
from living_world.browser.server import create
from living_world.domain import DAY, Conflict, Invalid, digest
from living_world.domain.inference import Unavailable
from living_world.domain.state import Command, Person
from living_world.infrastructure.inference import STANDARD, InferenceRecord
from living_world.settings.coast import opening
from living_world.simulation.decisions import MODEL, Question

ORIGIN = {"origin": "http://testserver"}


def test_standalone_library_keeps_previous_histories_separate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("LIVING_WORLD_HOME", raising=False)
    previous = tmp_path / ".dnd-engine" / "v4"
    Ledger(previous).start("original", opening())
    before = (previous / JOURNAL).read_bytes()

    assert home() == tmp_path / ".living-world"
    monkeypatch.setenv("LIVING_WORLD_HOME", "")
    assert home() == tmp_path / ".living-world"
    default = Ledger(home())
    assert default.lines() == []
    default.start("standalone", opening())
    monkeypatch.setenv("LIVING_WORLD_HOME", str(tmp_path / "custom"))
    assert home() == tmp_path / "custom"
    assert Ledger(home()).lines() == []
    assert default.lines() == ["standalone"]
    assert (previous / JOURNAL).read_bytes() == before


def test_distinct_accounts_and_stable_lives(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    w = opening()
    bess = w.people["Bess"].identity
    assert w.individual(bess).name == "Bess"
    with pytest.raises(Invalid):
        w.individual(0)
    for entrant in (
        Person(name="bess", town=w.towns[0]),
        Person(name="outside", town=w.towns[0]),
        w.individual(bess),
    ):
        with pytest.raises(Invalid):
            w.admit(entrant)
    ledger.start("coast", w)
    _, v = ledger.enter("coast", "visit", visitor="Robin")
    assert v.individual(bess) == w.individual(bess)
    assert v.events[-1].actor_id == v.people["Robin"].identity == 61
    assert ledger.replay("visit") == 1
    v.roll[0] = v.roll[1]
    with pytest.raises(Invalid):
        v.check()
    w.economy.cash["Bess"] = 0
    with pytest.raises(Invalid, match="institutional"):
        w.check()


def test_accepted_request_retains_original_checkpoint(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("root", opening())
    command = Command(kind="advance", until=31 * DAY)
    rev, w = ledger.run("root", command, expected=0, token="once")
    assert rev == 2
    ledger.run("root", Command(kind="advance", until=32 * DAY), expected=2, token="two")
    other = Ledger(tmp_path)
    result, original = other.run("root", command, expected=0, token="once")
    assert (result, digest(original)) == (rev, digest(w))
    assert other.load("root")[1].day == 32 and other.replay("root") == 3
    with pytest.raises(Conflict):
        other.run("root", command, expected=3, token="once")
    with pytest.raises(Invalid):
        other.run("root", command, token="once")
    with pytest.raises(Invalid):
        other.run("root", Command(kind="action", text="sing"), expected=3, token="three")
    other.run("root", Command(kind="advance", until=33 * DAY), expected=3, token="three")
    assert other.replay("root") == 4


def test_restart_in_two_unfinished_lives(tmp_path: Path) -> None:
    calls: list[str] = []

    def receive(q: Question) -> Receipt:
        calls.append(q.key())
        if len(calls) <= 2:
            raise Unavailable("Actor unavailable")
        return Receipt(
            role=q.role,
            actor=q.actor,
            sample=InferenceRecord(
                model=STANDARD,
                text='{"choice":1,"words":"I remember."}',
                input_tokens=7,
                output_tokens=4,
                seconds=0.2,
            ),
        )

    world = opening()
    world.local = True
    world.model = MODEL
    ledger = Ledger(tmp_path, provider=receive)
    ledger.start("coast", world, title="A shared history")
    with TestClient(player(ledger)) as client:
        for mode, name, story in [("resident", "Kit", 2), ("visitor", "Robin", 3)]:
            response = client.post(
                "/?story=1", data=dict(revision="0", kind=mode, target=name, text=name), headers=ORIGIN
            )
            assert response.status_code == 200
            res = client.post(
                f"/?story={story}",
                data=dict(
                    revision="1",
                    kind="say",
                    target="Bess",
                    text=f"Good morning from {name}.",
                    token="hi",
                ),
                headers=ORIGIN,
            )
            assert res.status_code == 409 and "Resume turn" in res.text
    again = Ledger(tmp_path, provider=receive)
    listed = {b.story: b.line for b in again.shelf()}
    assert sum(b.pending for b in again.shelf()) == 2
    with TestClient(player(again)) as client:
        for number, actor, other in [(3, "Robin", "Kit"), (2, "Kit", "Robin")]:
            branch = listed[number]
            with pytest.raises(Conflict):
                again.run(
                    branch,
                    Command(kind="say", text=f"Good morning from {actor}.", target="Bess"),
                    expected=1,
                    token="hi",
                )
            assert "Unfinished turn" in client.get(f"/?story={number}").text
            res = client.post(
                f"/?story={number}", data=dict(revision="1", kind="resume"), headers=ORIGIN
            )
            assert res.status_code == 200
            journal = client.get(f"/?story={number}&page=journal").text
            assert (
                f"Good morning from {actor}." in journal
                and f"Good morning from {other}." not in journal
            )
            assert again.replay(branch) == 2
            assert again.usage(branch)["failed"] == 1
    assert calls == [calls[0], calls[1], calls[1], calls[0]] and calls[0] != calls[1]
    assert not any(b.pending for b in again.shelf())
    assert again.load("coast")[1] == world


def test_private_records_and_public_bookmarks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVING_WORLD_HOME", str(tmp_path))
    ledger = Ledger(tmp_path)
    ledger.start("private", opening())
    with pytest.raises(Invalid):
        ledger.enter("private", "no", actor="Bess", title="Research")
    assert ledger.lines() == ["private"]
    with TestClient(create()) as c:
        assert c.get("/?story=1").status_code == 404
        assert "private" not in c.get("/").text
        for name, seed in [("", "42"), ("Another", "-1")]:
            assert (
                c.post(
                    "/",
                    data=dict(kind="found", text=name, revision="0", seed=seed, mode="policy"),
                    headers=ORIGIN,
                ).status_code
                == 409
            )
        assert (
            c.post(
                "/",
                data=dict(kind="found", text="A quiet sea", revision="0", seed="42", mode="policy"),
                headers=ORIGIN,
            ).status_code
            == 200
        )
        root = ledger.shelf()[0].line
        assert root not in c.get("/").text
        assert (
            c.post(
                "/?story=1", data=dict(kind="advance", days="0", revision="0"), headers=ORIGIN
            ).status_code
            == 409
        )
        assert (
            c.post(
                "/?story=1",
                data=dict(kind="advance", days="33", revision="0", token="a"),
                headers=ORIGIN,
            ).status_code
            == 200
        )
        assert (
            c.post(
                "/?story=1",
                data=dict(
                    kind="resident", text="A life", target="Bess", base="0", day="15", revision="2"
                ),
                headers=ORIGIN,
            ).status_code
            == 200
        )
        assert (
            c.post(
                "/?story=2", data=dict(kind="mark", text="<Remember>", revision="2"), headers=ORIGIN
            ).status_code
            == 200
        )
    with TestClient(create()) as c:
        assert "&lt;Remember&gt;" in c.get("/?story=2&page=branches").text
        assert (
            c.post(
                "/?story=2",
                data=dict(kind="fork", text="Try again", revision="2", base="2"),
                headers=ORIGIN,
            ).status_code
            == 200
        )
        assert "&lt;Remember&gt;" not in c.get("/?story=3&page=branches").text
        assert (
            c.post(
                "/?story=3",
                data=dict(kind="inquiry", text="Who is here?", revision="0", token="ask"),
                headers=ORIGIN,
            ).status_code
            == 200
        )
    assert [b.label for b in ledger.shelf()] == ["Try again", "A life", "A quiet sea"]
    assert all(ledger.replay(b.line) == b.revision for b in ledger.shelf())
    assert ledger.load(root)[1].day == 33
    with pytest.raises(Conflict):
        ledger.mark(root, 0, "old")
    with pytest.raises(Invalid):
        ledger.mark(root, 2, " ")
