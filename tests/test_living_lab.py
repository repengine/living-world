import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world.domain import DAY, Invalid, digest
from living_world.domain.inference import Unavailable
from living_world.providers import Tokens
from living_world.societies import meter
from living_world.societies.living.__main__ import main
from living_world.societies.living.engine import Day, Ledger
from living_world.societies.living.report import browser, play, scene, summary
from living_world.societies.living.trial import LIMIT, LINE, reconcile, trial, usage
from living_world.societies.living.world import opening
from living_world.societies.model import Command
from living_world.societies.region.state import H
from living_world.societies.region.trial import Repeat
from living_world.societies.reports import journal


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def run(*args: str) -> str:
        main(["--home", str(tmp_path), *args])
        return capsys.readouterr().out

    a = Ledger(tmp_path)
    client = TestClient(browser(a, tmp_path))
    run("init")
    for args in (
        ["init", LINE],
        ["view"],
        ["trial"],
        ["trial", "--live"],
        ["fork"],
        ["run", "--rev", "0"],
    ):
        with pytest.raises(SystemExit):
            run(*args)
    with pytest.raises(Invalid):
        run("enter", "--actor", "Kit")
    run("run", "--until", "9")
    run("pause")
    assert json.loads(run("report"))["seconds"] == 9 * H
    assert int(run("replay")) > 9
    assert json.loads(run("usage"))["attempts"] == 0
    for tab in ("Viewpoint", "Life", "Economy", "Relationships", "Timeline", "Decisions"):
        assert "Greyhaven" in client.get("/", params=dict(tab=tab, person="Kit")).text
    run("fork", "--to", "Quay")
    run("enter", "Quay", "--actor", "Kit")
    for op in ("view", "life", "economy", "social"):
        assert run(op, "Quay")
    assert "Quay" in run("compare", "--to", "Quay")
    assert "Ewan" in run("play", "Quay", "--text", "say to Ewan: Another tide?")
    assert "I heard" in run("wait", "Quay", "--until", "10")
    assert "hands shake" not in run("view", "Quay")
    run("play", "Quay", "--text", "go to Fields")
    run("play", "Quay", "--text", "pause")
    run("play", "Quay", "--text", "resume")
    run("play", "Quay", "--text", "cancel")
    assert int(run("replay", "Quay")) > 4


def test_non_player_gap_and_player_restore(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    w = opening()
    s = Day(w)
    cmd = Command(kind="advance", until=90 * DAY + 9 * H)
    while w.at < cmd.until:
        s.step(cmd)
        s.events.clear()
    assert w.people["Ari"].age == 21 and not w.player and w.people["Giles"].shortfalls
    # Keep the long in-memory stress separate from the real recorded parent.
    a.start("region", opening())
    _, parent = a.run("region", Command(kind="advance", until=DAY + 9 * H))
    for name, other in (("Visitor", "Fara"), ("Kit", "Ewan")):
        a.fork("region", name)
        a.run(name, Command(kind="enter", actor=name))
        prompts = [
            play("say to " + other + ": How is business?"),
            Command(kind="wait", until=34 * H),
            play("eat"),
            play("go to Quay"),
            Command(kind="wait", until=35 * H),
            play("mark a chalk stripe"),
            Command(kind="wait", until=36 * H),
            play("rest"),
            Command(kind="wait", until=37 * H),
            play("go to Inn"),
            Command(kind="wait", until=38 * H),
            play("say to Dain: How much for a meal?"),
            Command(kind="wait", until=39 * H),
            play("go to Yard"),
            Command(kind="wait", until=40 * H),
            play("say to Bess: Need a hand?"),
            Command(kind="wait", until=41 * H),
            play("return"),
            Command(kind="wait", until=42 * H),
            play("eat"),
        ]
        for c in prompts:
            before = a.load(name)[1].serial
            rev, after = a.run(name, c)
            seen = scene(a, name, before)
            assert "hands shake" not in str(seen) and after.player == name
        assert a.replay(name) == rev and "Quay/mark" in after.facts
        events, replies = journal(a, name, rev)
        assert sum(e.kind == "report" and name in e.audience for e in events) >= 2
        assert all(
            x["actor"] != name for x in replies if x["line"] == name and x["role"] != "Adjudicator"
        )
        assert after.people["Ewan"].days_worked >= parent.people["Ewan"].days_worked
        assert digest(a.load("region")[1]) == digest(parent)


def test_player_errors(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    a.start("test", opening())
    a.fork("test", "branch")
    with pytest.raises(Invalid):
        a.run("branch", Command(kind="enter", actor="Mainland"))
    a.run("branch", Command(kind="enter", actor="Kit"))
    a.run("branch", play("go to Yard"))
    for cmd in (
        play("eat"),
        play("rest"),
        play("say to Ewan: "),
        Command(kind="action", text="{}"),
        Command(kind="action", actor="Bess", text="{}"),
    ):
        with pytest.raises(Invalid):
            a.run("branch", cmd)


def test_live_shape_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    count = 0

    def fake(prompt: str, usage: list[Tokens], model: str) -> str:
        nonlocal count
        count += 1
        if count == 2:
            assert "json_invalid" in prompt
        usage.append(Tokens(input=14000, cached=11000, output=200, reasoning=25))
        assert model == "gpt-6-luna" and "one JSON" in prompt
        return '{"intent":"Go on"}' if count > 1 else "malformed"

    monkeypatch.setattr(meter, "run_client", fake)
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=5, reset=4000000000))
    trial(tmp_path)
    a = Ledger(tmp_path)
    assert a.load(LINE)[1].at == DAY
    assert usage(tmp_path)["attempts"] == count
    with Repeat(tmp_path, LIMIT).connect() as db:
        assert (
            "json_invalid" in db.execute("SELECT issues FROM format_errors WHERE slot=0").fetchone()[0]
        )
    assert usage(tmp_path)["accepted"] == count - 1
    assert summary(a, LINE)["unpublished"] == 0
    assert "dispatch" in TestClient(browser(a, tmp_path)).get("/?tab=Usage").text
    with pytest.raises(Invalid):
        trial(tmp_path)
    runner = Repeat(tmp_path, LIMIT)
    with runner.connect() as db:
        db.execute("UPDATE audit SET actor='Bad'")
    with pytest.raises(Invalid):
        reconcile(a, runner)


def test_early_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    count = 0

    def fake(prompt: str, usage: list[Tokens], model: str) -> str:
        nonlocal count
        count += 1
        usage.append(Tokens(input=14500, cached=11000, output=100, reasoning=0))
        return '{"intent":"Stay"}'

    monkeypatch.setattr(meter, "run_client", fake)
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=2 * count, reset=4000000000))
    for _ in range(2):
        with pytest.raises(Unavailable):
            trial(tmp_path)
    assert count == 1 and usage(tmp_path)["weekly_change"] == 2


@pytest.mark.parametrize(
    "changes,allowed",
    [
        ([0, 1], False),
        ([0, 1, 0], False),
        ([0, 1, 0, 0], True),
        ([0, 1, 1, 0, 0], False),
        ([0, 2, 0, 0], False),
        ([0, 604800, 0, 0], False),
        ([0, -1, 0, 0], True),
    ],
)
def test_recheck_without_moving_window(tmp_path: Path, changes: list[int], allowed: bool) -> None:
    from living_world.societies.living.trial import DayTrial

    runner = DayTrial(tmp_path, LIMIT)
    with runner.connect() as db:
        for change in changes:
            db.execute(
                "INSERT INTO observations(observed,used,reset) VALUES (10000,6,?)", (20000 + change,)
            )

        def stable() -> bool:
            return runner.same_window(db.execute("SELECT * FROM observations ORDER BY seq").fetchall())

        assert stable() == allowed
        db.execute("UPDATE observations SET used=5 WHERE seq=2")
        assert not stable()


def test_pause_confirm_then_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from living_world.societies.living.minds import Private, view
    from living_world.societies.living.trial import DayTrial

    offsets = iter([0, 1, 0, 0, 0])
    runner = DayTrial(tmp_path, LIMIT)

    def fake(prompt: str, usage: list[Tokens], model: str) -> str:
        usage.append(Tokens(input=100, cached=0, output=20, reasoning=0))
        return '{"intent":"Stay"}'

    monkeypatch.setattr(meter, "run_client", fake)
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=6, reset=4000000000 + next(offsets)))
    task = Private(actor="Kit", view=view(opening(), "Kit"), question="Consider", role="Character")
    runner(task)
    with pytest.raises(Unavailable):
        runner(task)
    assert runner.report()["attempts"] == 1
    runner.record(0)
    runner(task)
    assert runner.report()["attempts"] == 2
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=8, reset=4000000000))
    with pytest.raises(Unavailable):
        runner(task)
    assert runner.report()["attempts"] == 2
