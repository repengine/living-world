import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world.domain import Invalid
from living_world.domain.inference import Unavailable
from living_world.providers import Tokens
from living_world.societies import meter
from living_world.societies.region.__main__ import main
from living_world.societies.region.engine import Regional
from living_world.societies.region.report import TABS, inspector, report
from living_world.societies.region.trial import LIMIT, LINE, Repeat, repeat
from living_world.societies.region.views import Packet


def test_interface(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def run(*args: str) -> str:
        main([*args, "--home", str(tmp_path)])
        return capsys.readouterr().out

    a = Regional(tmp_path)
    client = TestClient(inspector(a))
    assert "Create" in client.get("/").text
    run("init")
    for opts in (
        ["view"],
        ["run", "--live"],
        ["repeat"],
        ["init", LINE],
        ["fork"],
        ["enter", "--actor", "Jon"],
    ):
        with pytest.raises(SystemExit):
            run(*opts)
    run("run")
    run("pause")
    assert json.loads(run("report"))["seconds"] == 86400
    assert int(run("replay")) == 25
    assert json.loads(run("usage"))["attempts"] == 0
    for tab in TABS:
        assert "Greyhaven" in client.get("/", params=dict(tab=tab)).text
    assert "hands shake" not in client.get("/?tab=Viewpoint&person=Iona").text
    assert "hands shake" in client.get("/?tab=Viewpoint&person=Ewan").text
    run("fork", "--to", "play")
    run("enter", "play", "--actor", "Ewan")
    assert "hands shake" in run("view", "play")
    run("action", "play", "--text", '{"act":"travel","travel":"Keep","intent":"Go inland"}')
    assert "due" in client.get("/?line=play").text


def fake(prompt: str, usage: list[Tokens], model: str) -> str:
    assert model == "gpt-6-luna" and "one JSON" in prompt
    usage.append(Tokens(input=14000, cached=11500, output=100, reasoning=20))
    return '{"intent":"Stay the course","motive":"Same chores"}'


def test_repeat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(meter, "run_client", fake)
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=5, reset=4000000000))
    repeat(tmp_path)
    a = Regional(tmp_path)
    assert report(a, LINE)["published"] == {"Character": 11}
    t = Repeat(tmp_path)
    assert t.usage()["attempts"] == 11 and LIMIT.requests == 150
    assert t.usage()["totals"] == dict(input=154000, cached=126500, output=1100, reasoning=220)
    with pytest.raises(Invalid):
        repeat(tmp_path)
    assert "dispatch" in TestClient(inspector(a)).get("/?tab=Usage").text


@pytest.mark.parametrize("fault", ["weekly", "reset", "unknown"])
def test_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    count = 0

    def client(prompt: str, usage: list[Tokens], model: str) -> str:
        nonlocal count
        count += 1
        if count == 2 and fault == "unknown":
            raise Unavailable("Lost")
        out = fake(prompt, usage, model)
        return out if count != 1 else "bad"

    def window() -> meter.Window:
        return meter.Window(
            used=5 + int(count > 0) + int(count > 1 and fault == "weekly"),
            reset=4000000000 + int(count > 1 and fault == "reset"),
        )

    monkeypatch.setattr(meter, "weekly", window)
    monkeypatch.setattr(meter, "run_client", client)
    for _ in range(2):
        with pytest.raises(Unavailable):
            repeat(tmp_path)
    assert count == 2
    stats = Repeat(tmp_path).usage()
    assert stats["attempts"] == 2 and stats["accepted"] == int(fault != "unknown")
    assert report(Regional(tmp_path), LINE)["unpublished"] == int(fault != "unknown")


def test_ceiling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(meter, "run_client", fake)
    monkeypatch.setattr(meter, "weekly", lambda: meter.Window(used=1, reset=4000000000))
    t = Repeat(tmp_path)
    with t.connect() as db:
        db.executemany(
            "INSERT INTO samples(slot,status,tokens) VALUES(?,'ok','{}')", [(i,) for i in range(149)]
        )
    task = Packet(role="Character", actor="Kit", view="{}", question="Think")
    t(task)
    with pytest.raises(Unavailable):
        t(task)
