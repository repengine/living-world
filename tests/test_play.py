from __future__ import annotations

import json
from itertools import product
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world import api
from living_world.domain import Command, Invalid, Letter, Premise, Turn, World
from living_world.game import duration, play
from living_world.generation import compile_pack
from living_world.mechanics import draw, outcome
from living_world.persistence import Conflict, Store
from living_world.projections import scene
from living_world.providers import Brain
from living_world.simulation import actor_view, advance, death, injure, observe, train


@pytest.fixture
def w() -> World:
    return compile_pack(Premise(name="Ash"), Brain({}))


@pytest.fixture
def s(tmp_path: Path) -> Store:
    store = Store(tmp_path)
    store.preview(Premise(name="Ash"), "v")
    store.approve("v")
    return store


def act(w: World, text: str, target: str = "Iria", mode: str = "Action") -> Turn:
    c = Command.model_validate(dict(text=text, target=target, mode=mode, key="test", revision=0))
    return play(w, c, Brain({}))


def test_pack_and_rng(w: World) -> None:
    assert len(w.people) == 25 and len(w.places) == 30 and len(w.groups) == 4
    assert len({a.household for a in w.people.values() if a.household}) == 3
    totals = [a + b for a, b in product(range(1, 7), repeat=2)]
    assert [
        sum(outcome(w.rules, n) == kind for n in totals) for kind in ("success", "cost", "setback")
    ] == [6, 15, 15]
    before = w.model_copy(deep=True)
    pairs = [(draw(w, "action", 6), draw(w, "action", 6)) for i in range(12000)]
    assert all(230 < pairs.count((pair[0], pair[1])) < 450 for pair in product(range(1, 7), repeat=2))
    assert [draw(before, "action", 6) for _ in range(2)] == list(pairs[0])
    assert draw(before, "creation", 50) == draw(w, "creation", 50)
    for corrupt in ["route", "name", "owner", "resident", "mystery", "group", "island"]:
        copy = w.model_copy(deep=True)
        if corrupt == "route":
            copy.places[w.start].routes["bad"] = 1
        if corrupt == "name":
            copy.people["ASH"] = copy.pc
        if corrupt == "owner":
            copy.items["Keepsake"].owner = "bad"
        if corrupt == "resident":
            copy.pc.ties["Ash"] = copy.pc.tie("Kit")
        if corrupt == "mystery":
            copy.mystery.site = "bad"
        if corrupt == "group":
            copy.groups["Council of Nine"].leader = "bad"
        if corrupt == "island":
            copy.places["Lost"] = copy.places[w.start]
        with pytest.raises(ValueError):
            World.model_validate_json(copy.model_dump_json())


def test_info(w: World) -> None:
    truth = w.mystery.truth
    assert truth not in json.dumps(scene(w))
    assert truth not in actor_view(w, "Iria")
    assert truth in actor_view(w, "Mara")
    act(w, "search")
    act(w, "Any news?", "Iria", "Dialogue")
    assert truth not in json.dumps(scene(w))
    w.pc.place = "Archive"
    observe(w)
    act(w, "What about the ledger?", "Mara", "Dialogue")
    assert truth not in json.dumps(scene(w))
    act(w, "search")
    act(w, "Anything about this evidence?", "Mara", "Dialogue")
    assert truth in json.dumps(scene(w))
    assert truth not in actor_view(w, "Iria")
    assert w.mystery.truth == truth


def test_social(w: World) -> None:
    act(w, "promise I owe you a drink")
    act(w, "go Anchor House")
    act(w, "go Red Quay")
    assert "drink" in act(w, "remember?", "Iria", "Dialogue").events[0].text
    assert "Boat Yard" in act(w, "talk Where do you work?").events[0].text
    act(w, "talk thank you")
    assert "affection" in w.people["Iria"].tie(w.player).feelings
    act(w, "send blue flowers")
    assert "blue flowers" not in actor_view(w, "Iria")
    act(w, "wait 1 day")
    assert "blue flowers" in actor_view(w, "Iria")
    w.letters.append(Letter(sender="Tovan", recipient=w.player, body="new message", due=w.at + 60))
    old = w.at
    act(w, "wait 2 days")
    assert w.at == old + 60 and "new message" in str(scene(w))
    w.letters.append(
        Letter(sender="Tovan", recipient=w.player, body="lost", due=w.at + 60, status="intercepted")
    )
    act(w, "wait 1 hour")
    assert "lost" not in {r.claim for r in w.pc.beliefs}


def test_cost_and_treatment(w: World) -> None:
    for seed in range(80):
        clone = w.model_copy(deep=True)
        clone.seed = seed
        t = act(clone, "fight")
        check = t.events[0].check
        assert check and check.total == sum(check.dice)
        if check.result == "setback":
            with pytest.raises(Invalid):
                act(clone, "work")
            with pytest.raises(Invalid):
                act(clone, "fight")
            act(clone, "treat")
            with pytest.raises(Invalid):
                act(clone, "treat")
            act(clone, "wait 3 months")
            assert not clone.pc.wounds
            break
    else:
        pytest.fail("no setback")


def test_control_and_consequences(w: World) -> None:
    with pytest.raises(Invalid):
        act(w, "fight lethal")
    act(w, "I am wounded and taken prisoner at Anchor House.", mode="Direction")
    assert w.pc.place == "Anchor House" and w.pc.plan == "captive" and "action" not in w.streams
    with pytest.raises(Invalid):
        act(w, "go Red Quay")
    with pytest.raises(Invalid):
        act(w, "undo yesterday", mode="Direction")
    with pytest.raises(Invalid):
        act(w, "I am king", mode="Direction")
    act(w, "We escape to Red Quay.", mode="Direction")
    assert w.pc.place == "Red Quay"
    injure(w, Turn(), "Burn", True)
    act(w, "wait 2 days")
    assert not w.pc.alive
    dead = w.model_copy(deep=True)
    act(dead, "end")
    with pytest.raises(Invalid):
        act(dead, "look")
    with pytest.raises(Invalid):
        act(w, "work")
    act(w, "succeed", "Iria")
    assert w.player == "Iria" and w.pc.alive
    before = w.pc.age
    act(w, "wait 1 year")
    assert w.pc.age == before + 1


def test_conflicts(w: World) -> None:
    for seed in range(12):
        copy = w.model_copy(deep=True)
        copy.seed = seed
        act(copy, "persuade")
        assert copy.people["Iria"].tie(w.player).memories
    injure(w, Turn(), "Blow", True)
    act(w, "treat")
    assert w.pc.wounds[-1].severity == "severe"


def test_property(w: World) -> None:
    balance = w.pc.coins + w.people["Tovan"].coins
    act(w, "buy Keepsake", "Tovan")
    assert balance == w.pc.coins + w.people["Tovan"].coins
    act(w, "give Keepsake", "Tovan")
    act(w, "borrow Keepsake", "Tovan")
    assert w.items["Keepsake"].holder == "Ash" and w.items["Keepsake"].owner == "Tovan"
    act(w, "rent")
    act(w, "use ability")
    assert w.pc.home == w.pc.place
    w.pc.coins = 0
    for text in ("power", "rent", "treat", "send", "talk", "dance", "go Missing", " "):
        with pytest.raises(Invalid):
            act(w, text)
    act(w, "explore Tidal Pool")
    with pytest.raises(Invalid):
        act(w, "explore Tidal Pool")
    act(w, "go Tidal Pool")
    assert w.pc.place == "Tidal Pool"
    act(w, "Keepsake", mode="Inquiry")
    assert "action" not in w.streams


def test_training(w: World) -> None:
    for _ in range(10):
        train(w, Turn(), w.craft)
    assert len(w.pc.lessons[w.craft]) == 1
    for _ in range(30):
        act(w, "work")
    assert w.pc.skills[w.craft] == 2
    act(w, "train")
    act(w, "help Harbour Guild")
    act(w, "1 month", mode="Time")
    assert all(g.finished for g in w.groups.values())
    with pytest.raises(Invalid):
        act(w, "help Harbour Guild")
    assert all(g.project in w.places[g.site].detail for g in w.groups.values())
    for text in ("0 days", "20 years", "a month"):
        with pytest.raises(Invalid):
            duration(text)
    with pytest.raises(Invalid):
        advance(w, Turn(), Brain({}), -1)


def test_inheritance(w: World) -> None:
    w.people["Tovan"].household = w.people["Iria"].household
    w.items["Keepsake"].owner = "Iria"
    w.items["Keepsake"].holder = "Iria"
    death(w, Turn(), "Iria")
    assert w.items["Keepsake"].owner == "Tovan"
    w.letters.append(Letter(sender="Ash", recipient="Iria", body="too late", due=w.at + 5))
    act(w, "wait 1 minute")
    assert w.letters[-1].status == "intercepted"


def test_branch(s: Store) -> None:
    c = Command(key="a", revision=0, text="work")
    r = s.command("v", c)
    assert s.command("v", c) == r
    with pytest.raises(Conflict):
        s.command("v", Command(key="a", revision=0, text="look"))
    with pytest.raises(Conflict):
        s.command("v", Command(key="b", revision=0, text="look"))
    with pytest.raises(Invalid):
        s.command("v", Command(key="b", revision=1, text="invalid"))
    s.mark("v", 1, "home")
    copy = s.fork("v", 1)
    branch = str(copy["branch"])
    s.command(branch, Command(key="b", revision=1, text="fight", target="Iria"))
    assert s.replay(branch) == 2 and s.replay("v") == 1
    assert "resolved-by-engine" in json.dumps(s.view(branch))
    assert "resolved-by-engine" not in json.dumps(s.view("v"))
    with pytest.raises(Invalid):
        s.view("bad")
    with s.connect() as db:
        db.execute("UPDATE history SET checksum='bad' WHERE branch='v'")
    with pytest.raises(Invalid):
        s.replay("v")


def test_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api.store.cache_clear()
    monkeypatch.setenv("LIVING_WORLD_HOME", str(tmp_path))
    monkeypatch.setattr(api, "catalog", lambda: {})
    with TestClient(api.app, base_url="http://testserver/api/v1/") as client:
        assert client.get("models").json() == {}
        assert client.get("", follow_redirects=True).json()["games"] == []
        assert client.post("draft", json={"key": "bad", "name": "Iria"}).status_code == 422
        req = {"key": "test", "name": "Ash"}
        assert client.post("draft", json=req).json() == client.post("draft", json=req).json()
        assert client.post("approve/test").json()["revision"] == 0
        assert client.post("approve/test").json()["revision"] == 0
        assert client.post("approve/unknown").status_code == 422
        resp = client.get("game/test")
        assert "Sel insured" not in resp.text
        assert client.post("game/test/guide", json={"text": "help"}).is_success
        assert client.post("game/test", json={"revision": 0, "key": "k", "text": "work"}).is_success
        assert (
            client.post("game/test", json={"revision": 0, "key": "k2", "text": "work"}).status_code
            == 409
        )
        assert client.post("game/test/mark", json={"revision": 1, "label": "Test"}).is_success
        assert client.post("game/test/fork/0").json()["branch"] != "test"
        assert client.post("pause/missing").is_success
        assert client.post("resume/missing").status_code == 422
        with client.websocket_connect(
            "/api/v1/progress", headers={"origin": "http://testserver"}
        ) as ws:
            assert ws.receive_json() == []
    api.store.cache_clear()
    api.models.cache_clear()
