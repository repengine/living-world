from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world.domain import Invalid
from living_world.societies.life.__main__ import main
from living_world.societies.life.browser import inspect, player
from living_world.societies.life.journal import Ledger
from living_world.societies.life.world import opening
from living_world.societies.model import Command


def test_spoilers_and_stale_forms(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("village", opening())
    db.enter("village", "playing", visitor="Jay")
    client = TestClient(player(db, "playing"))
    assert client.get("/", headers={"host": "outside"}).status_code == 400
    page = client.get("/")
    assert "Harbour journal" in page.text and "hands shake" not in page.text
    assert client.post("/", data={}).status_code == 403

    def post(mode: str, text: str, rev: int) -> int:
        return client.post(
            "/",
            data={"kind": mode, "text": text, "revision": str(rev)},
            headers={"Origin": "http://testserver"},
        ).status_code

    assert post("enter", "", 1) == 409
    assert post("Wait", "0", 1) == 409
    assert post("Wait", "1", 1) == 200
    assert post("Wait", "1", 1) == 409
    assert post("Action", "perform", 2) == 200
    assert post("Wait", "1", 3) == 200
    assert post("Direction", "I intend to <script>read</script>", 4) == 200
    latest = client.get("/").text
    assert "resolved-by-engine" in latest and "&lt;script&gt;" in latest and "<script>" not in latest
    assert "hands shake" not in client.get("/?tab=People&person=Ewan").text
    operator = TestClient(inspect(db))
    for tab in [
        "Settlements",
        "People",
        "Decisions",
        "Usage",
        "Viewpoint",
        "Choices",
        "Skills",
        "Objects",
        "Needs",
        "Records",
        "Beliefs",
        "Relationships",
        "Economy",
    ]:
        view = operator.get("/", params={"line": "playing", "tab": tab, "person": "Ewan"})
        assert view.status_code == 200
        if tab == "People":
            assert "hands shake" in view.text
        if tab == "Usage":
            assert "attempts" in view.text


def test_command_line(tmp_path: Path) -> None:
    def cli(*args: str) -> None:
        main(["--home", str(tmp_path), *args])

    cli("init", "--coast")
    cli("fork", "control")
    cli("compare", "control")
    cli("run", "--hours", "7")
    cli("enter", "visitor", "--newcomer", "Jay")
    cli("enter", "worker", "--resident", "Bess")
    cli("--line", "visitor", "run", "--hours", "8")
    cli("--line", "visitor", "pause")
    cli("report")
    cli("replay")
    cli("--line", "local", "init", "--local")
    with pytest.raises(Invalid, match="requires --local"):
        cli("--line", "missing", "init", "--adaptive")
    cli("--line", "local-branch", "init", "--local", "--adaptive")
    assert Ledger(tmp_path).load("local-branch")[1].routes != Ledger(tmp_path).load("local")[1].routes
    with pytest.raises(Invalid, match="fixed allocation"):
        cli("--line", "local", "trial")
    with pytest.raises(Invalid):
        cli("play")
    with pytest.raises(Invalid):
        cli("trial")


def test_choose_only_for_current_actor(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    a.start("start", opening())
    a.enter("start", "visitor", visitor="Syl")
    a.run("visitor", Command(kind="action", text="choose 1"))
    with pytest.raises(Invalid):
        a.run("visitor", Command(kind="action", actor="Fara", text="choose 1"))


def test_cli_training_export(tmp_path: Path) -> None:
    main(["train", "--out", str(tmp_path / "export")])
    assert (tmp_path / "export" / "manifest.json").exists()


def test_visible_branch_and_succession(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    a.start("start", opening())
    a.enter("start", "resident", actor="Ruan")
    a.run("resident", Command(kind="action", text="schedule study at 15"))
    a.run("resident", Command(kind="wait", until=6 * 86400))
    rev, w = a.run("resident", Command(kind="wait", until=6 * 86400))
    assert not w.people["Ruan"].alive
    client = TestClient(player(a, "resident"))

    def branch(name: str, base: int, who: str = "") -> int:
        return client.post(
            "/",
            data={
                "kind": "fork",
                "text": name,
                "base": str(base),
                "successor": who,
                "revision": str(rev),
            },
            headers={"origin": "http://testserver"},
        ).status_code

    assert branch("resident", 1) == 409
    assert branch("too early", 0) == 409
    assert branch("continued", rev, "Ewan") == 200
    assert a.load("continued")[1].player == "Ewan"
    client = TestClient(player(a, "resident"))
    assert branch("before loss", 2) == 200
    assert a.load("before loss")[1].people["Ruan"].alive
    assert a.load("resident")[0] == rev
