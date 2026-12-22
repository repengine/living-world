from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world.societies.__main__ import main
from living_world.societies.archive import Archive
from living_world.societies.inspector import TABS, inspector
from living_world.societies.meter import Meter
from living_world.societies.reports import play_view


def test_lab(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = Archive(tmp_path)
    client = TestClient(inspector(a, Meter(tmp_path)))
    assert "Create a branch" in client.get("/").text

    def run(*args: str) -> str:
        main([*args, "--home", str(tmp_path)])
        return capsys.readouterr().out

    for args in [["benchmark"], ["run", "--live"], ["run"], ["fork"]]:
        with pytest.raises(SystemExit):
            run(*args)
    run("init")
    assert "message" in play_view(a, "greyhaven")
    run("run", "--until", "2")
    run("fork", "--to", "new")
    run("enter", "new", "--actor", "Visitor")
    assert "hands shake" not in run("view", "new")
    assert "hands shake" in run("report", "new", "--markdown")
    assert "verified_revision" in run("replay", "greyhaven")
    assert "attempts" in run("usage")
    run("pause")
    for tab in TABS:
        r = client.get("/", params={"tab": tab, "person": "Ewan", "other": "new", "line": "greyhaven"})
        assert r.status_code == 200 and "Society laboratory" in r.text
    assert "Causes" in client.get("/?tab=Timeline&event=1").text
    assert "hands shake" not in client.get("/?tab=Knowledge&person=Iona").text
