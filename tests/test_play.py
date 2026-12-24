from __future__ import annotations

import json
from itertools import product
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from living_world import api
from living_world.campaign import Command, Letter, Premise, Turn, World, resolve
from living_world.campaign_clock import actor_view, advance, death, injure, observe, train
from living_world.domain import DAY, Invalid
from living_world.game import duration, play
from living_world.generation import compile_pack
from living_world.mechanics import attempt, draw, outcome
from living_world.persistence import Conflict, Store
from living_world.projections import record, scene
from living_world.providers import Brain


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


def test_history_pages_keep_the_same_head(tmp_path: Path, s: Store) -> None:
    with pytest.raises(ValueError):
        Store(tmp_path, page_size=0)
    browser = Store(tmp_path, page_size=40)
    for i in range(85):
        browser.command("v", Command(text="look", key=f"see-{i}", revision=i))
    pages = [browser.view("v", before) for before in (None, 46, 6, 0)]
    turns: list[dict[str, object]] = []
    for page in reversed(pages):
        assert page["revision"] == 85
        history = page["history"]
        assert isinstance(history, list) and len(history) <= 40
        turns.extend(history)
    assert [page["earlier"] for page in pages] == [True, True, False, False]
    assert turns == s.view("v")["history"]
    assert browser.view("v", 10**30) == pages[0]
    assert s.replay("v") == 85


def test_condense_only_repeated_work_in_the_reading_view(w: World) -> None:
    from living_world.game import observations

    t = Turn()
    for day in (0, 1, 2, 4):
        w.at = day * DAY
        t.emit(w, "PersonalProjectWork", "A rib takes shape.", "Iria")
        t.emit(w, "PersonalProjectWork", "The chart dries.", "Tovan")
        t.emit(w, "PersonalProjectWork", "Private project.", "Mara", ["Mara"])
    w.at = 8 * DAY
    t.emit(w, "TimePassed", "You spend eight days at the quay.")
    t.line = "A wave breaks.\n\n" + observations(w, t)
    page = record(t, w.player, 1, w.at, "wait 8 days")
    assert str(page["line"]).count("A rib takes shape.") == 4
    assert page["reading"] == (
        "A wave breaks.\n\n6–8 days ago · A rib takes shape.\n\n6–8 days ago · The chart dries."
        "\n\n4 days ago · A rib takes shape.\n\n4 days ago · The chart dries.\n\nYou spend eight days at the quay."
    )
    assert "Private" not in str(page)
    assert not record(t, "Mara", 1, w.at, "wait 8 days")["reading"]


@pytest.mark.parametrize("failure", ["opening", "actor", "clock", "command", "missing", "extra"])
def test_replay_checks_the_entire_record(s: Store, failure: str) -> None:
    from living_world.persistence import pack

    s.command("v", Command(key="see", text="look", revision=0))
    with s.connect() as db:
        if failure == "opening":
            db.execute("UPDATE history SET turn=? WHERE rev=0", (pack(Turn(line="Wrong")),))
        elif failure == "actor":
            db.execute("UPDATE history SET actor='Someone' WHERE rev=1")
        elif failure == "clock":
            db.execute("UPDATE history SET at=0 WHERE rev=0")
        elif failure == "extra":
            db.execute("UPDATE history SET answers=? WHERE rev=0", (json.dumps({"other": "extra"}),))
        elif failure == "missing":
            db.execute("UPDATE history SET cmd='' WHERE rev=1")
        else:
            db.execute("UPDATE history SET op='duplicate' WHERE rev=1")
    with pytest.raises(Invalid):
        s.replay("v")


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
    act(w, "help Harbour Guild")
    for _ in range(10):
        train(w, Turn(), w.craft)
    assert len(w.pc.lessons[w.craft]) == 1
    for _ in range(30):
        act(w, "work")
    assert w.pc.skills[w.craft] == 2
    act(w, "train")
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


def test_timing_and_projects(w: World) -> None:
    act(w, "arrange 2 hours for a hearing")
    start = w.at
    with pytest.raises(Invalid):
        act(w, "arrange day")
    t = act(w, "wait 2 weeks")
    assert w.at == start + 7200 and t.events[0].kind == "Appointment"
    for _ in range(3):
        act(w, "project Build a skiff")
    assert w.pc.milestones == ["Completed Build a skiff"]
    with pytest.raises(Invalid):
        act(w, "project Build a skiff")
    with pytest.raises(Invalid):
        act(w, "project")
    with pytest.raises(Invalid, match="destination"):
        act(w, "attempt cross a broken beam")
    t = act(w, "test Fighting")
    assert t.events[0].check
    with pytest.raises(Invalid):
        act(w, "test Riding")
    with pytest.raises(Invalid):
        act(w, "attempt")


def test_bonds_and_mail(w: World) -> None:
    with pytest.raises(Invalid):
        act(w, "marry", "Iria")
    act(w, "marry", "Neris")
    act(w, "promise to come tomorrow", "Neris")
    act(w, "fulfill", "Neris")
    with pytest.raises(Invalid):
        act(w, "fulfill", "Neris")
    act(w, "talk thank you", "Neris")
    act(w, "visit", "Neris")
    act(w, "borrow Keepsake", "Tovan")
    act(w, "return Keepsake", "Tovan")
    act(w, "send An error", "Neris")
    act(w, "intercept", "Neris")
    with pytest.raises(Invalid):
        act(w, "intercept", "Neris")
    for _ in range(2):
        act(w, "wait 1 day")
        w.people["Neris"].place = w.pc.place
        act(w, "visit", "Neris")
    assert "An error" not in actor_view(w, "Neris")
    act(w, "marry", "Neris")
    assert w.pc.partner == "Neris" and w.people["Neris"].partner == "Ash"
    act(w, "separate", "Neris")
    assert not w.pc.partner
    with pytest.raises(Invalid):
        act(w, "separate", "Neris")
    w.pc.coins = 0
    with pytest.raises(Invalid):
        act(w, "visit", "Neris")
    act(w, "wait 6 months")
    children = [name for name, p in w.people.items() if p.age < 1]
    assert len(children) == 1 and w.people[children[0]].kin == {"Leto": "parent", "Pela": "parent"}
    assert w.people["Neris"].milestones


def test_institutions_and_trade(w: World) -> None:
    act(w, "join Harbour Guild")
    with pytest.raises(Invalid):
        act(w, "join Council of Nine")
    with pytest.raises(Invalid):
        act(w, "battle Harbour Guild")
    with pytest.raises(Invalid):
        act(w, "petition Council of Nine")
    w.pc.place = w.mystery.site
    observe(w)
    act(w, "search")
    act(w, "petition Council of Nine")
    act(w, "talk about this register", "Mara")
    act(w, "petition Council of Nine")
    assert w.inquiry and w.pc.beliefs[0].status == "disputed"
    with pytest.raises(Invalid):
        act(w, "petition Council of Nine")
    act(w, "supply Harbour Guild")
    act(w, "battle Council of Nine")
    assert "Fighting broke" in w.news[-1].claim
    act(w, "negotiate Council of Nine")
    w.groups["Harbour Guild"].supply = 0
    with pytest.raises(Invalid):
        act(w, "battle Council of Nine")
    act(w, "establish The Golden Cup")
    with pytest.raises(Invalid):
        act(w, "establish A second cup")
    w.pc.coins = 0
    with pytest.raises(Invalid):
        act(w, "supply Harbour Guild")
    assert any(e.kind == "Business" for e in act(w, "wait 1 month").events)


def test_law(w: World) -> None:
    with pytest.raises(Invalid):
        act(w, "trial")
    verdicts = set()
    for seed in range(100):
        clone = w.model_copy(deep=True)
        clone.seed = seed
        act(clone, "steal Keepsake", "Tovan")
        if clone.pc.allegations:
            assert clone.people["Iria"].reputation[clone.player]
            assert not clone.people["Mara"].reputation
            check = act(clone, "trial").events[0].check
            assert check
            verdicts.add(check.result)
            if clone.pc.plan == "captive":
                act(clone, "wait 1 week")
                assert not clone.pc.plan
    assert len(verdicts) == 3


def test_landfall_and_boundaries(w: World) -> None:
    t = act(w, "I lose the duel and wash ashore.", mode="Direction")
    assert w.pc.place == "Outer Mole"
    assert w.pc.tie("Iria").memories and w.people["Iria"].tie(w.player).memories
    assert [e.kind for e in t.events] == ["Authored", "Defeat", "Landfall", "CharacterTravelled"]
    assert "action" not in w.streams
    for request in (
        "Escape and get captured.",
        "I wash ashore at Cistern.",
        "I reach Cistern and Red Quay.",
    ):
        with pytest.raises(Invalid):
            act(w, request, mode="Direction")
    station = compile_pack(Premise(name="Rowan", setting="Far Lantern"), Brain({}))
    with pytest.raises(Invalid):
        act(station, "I lose a duel and wash ashore.", target="Kit", mode="Direction")


def test_shared_clock_and_promises(w: World) -> None:
    act(w, "promise I will bring lunch")
    copy = w.model_copy(deep=True)
    for _ in range(30):
        act(w, "wait 1 day")
    act(copy, "wait 1 month")
    assert w.at == copy.at and w.streams == copy.streams
    assert w.groups == copy.groups and w.places == copy.places
    assert w.people["Iria"].tie(w.player).promises == copy.people["Iria"].tie(copy.player).promises
    assert w == copy


def test_weekly_policies_and_contracts(w: World) -> None:
    from living_world.institutions import policy

    name = "Harbour Guild"
    g = w.groups[name]
    g.finished = True
    t = Turn()
    policy(w, t, {name: 1})
    assert g.supply == 3 and w.stock == 19 and g.funds == 118
    policy(w, t, {name: 2})
    assert g.supply == 2 and w.stock == 20 and w.prices["rent"] == 4
    policy(w, t, {name: 3})
    assert "Boat Yard" in str(scene(w)["openings"])
    with pytest.raises(Invalid):
        act(w, "contract Harbour Guild")
    w.pc.place = g.site
    before = g.funds + w.pc.coins
    act(w, "contract Harbour Guild")
    assert g.funds == 113 and g.funds + w.pc.coins == before
    with pytest.raises(Invalid):
        act(w, "contract Harbour Guild")
    act(w, "wait 1 month")
    assert all(group.finished and group.decision for group in w.groups.values())


def test_correspondence_interruption(w: World) -> None:
    act(w, "send Would you meet me?")
    then = w.at
    act(w, "wait 1 day")
    assert len(w.letters) == 2 and w.letters[-1].body not in str(scene(w))
    received = act(w, "wait 1 year")
    assert received.events[-1].kind == "LetterDelivered" and w.at - then == duration("2 days")
    assert w.letters[-1].body in str(scene(w))
    act(w, "wait 3 days")
    assert len(w.letters) == 2


def test_station_hearing_and_return() -> None:
    w = compile_pack(Premise(name="Sierra", setting="Far Lantern"), Brain({}))
    act(w, "go Relay")
    act(w, "search")
    act(w, "go Dock Nine")
    act(w, "talk What about the tender?", "Rin")
    act(w, "petition Dock Union")
    assert w.inquiry and w.mystery.truth in str(scene(w))
    act(w, "wait 1 month")
    assert "hum in unison" in w.places["Air Plant"].detail


def test_return_on_a_branch(s: Store, tmp_path: Path) -> None:
    for i, text in enumerate(
        ("talk What is your trade?", "promise I will come for supper", "go Anchor House")
    ):
        s.command("v", Command(key=str(i), revision=i, text=text, target="Iria"))
    s.mark("v", 3, "Supper")
    s.command("v", Command(key="gone", revision=3, text="wait 1 month"))
    restored = Store(tmp_path)
    b = str(restored.fork("v", 3)["branch"])
    restored.command(b, Command(key="go", revision=3, text="go Red Quay"))
    response = restored.command(
        b, Command(key="back", revision=4, text="Do you remember?", target="Iria", mode="Dialogue")
    )
    assert "You promised me" in str(response) and "supper" in str(response)
    restored.command(b, Command(key="kept", revision=5, text="fulfill", target="Iria"))
    assert "honoured" in str(restored.view(b)) and "honoured" not in str(restored.view("v"))
    assert restored.replay(b) == 6 and restored.replay("v") == 4


def test_protagonist_isolation(tmp_path: Path) -> None:
    s = Store(tmp_path)
    s.preview(Premise(name="Ode", seed=0), "last")
    s.approve("last")
    s.command(
        "last", Command(key="write", revision=0, text="send Remember the yellow scarf", target="Tovan")
    )
    s.mark("last", 1, "yellow scarf")
    s.command("last", Command(key="fight", revision=1, text="fight lethal confirmed", target="Iria"))
    died = s.command("last", Command(key="loss", revision=2, text="wait 1 day"))
    assert "Your life ends here" in str(died)
    successor = s.command("last", Command(key="new", revision=3, text="succeed", target="Neris"))
    assert "yellow scarf" not in str(successor) and "You continue as Neris" in str(successor)
    earlier = Store(tmp_path, page_size=1).view("last", before=4)
    assert earlier["history"] == [] and not earlier["earlier"] and "yellow scarf" not in str(earlier)
    b = str(s.fork("last", 2)["branch"])
    s.command(b, Command(key="first-aid", revision=2, text="treat"))
    letter = s.command(b, Command(key="rest", revision=3, text="wait 4 months"))
    assert "A letter from Tovan" in str(letter)
    recovered = s.command(b, Command(key="recover", revision=4, text="wait 4 months"))
    assert "yellow scarf" in str(recovered) and "You have recovered" in str(recovered)
    assert s.replay("last") == 4 and s.replay(b) == 5


def test_quiet_moments_and_local_limits(w: World) -> None:
    act(w, "attempt sketch the quay")
    assert "action" not in w.streams
    with pytest.raises(Invalid):
        act(w, "attempt overwrite history")
    act(w, "promise to get tea")
    act(w, "go Anchor House")
    with pytest.raises(Invalid):
        act(w, "power")
    act(w, "We escape to Red Quay.", mode="Direction")
    reply = act(w, "Hello", "Iria", "Dialogue")
    assert "get tea" in reply.events[0].text
    assert "action" not in w.streams
    station = compile_pack(Premise(name="Eve", setting="Far Lantern"), Brain({}))
    assert "visor" in act(station, "power").events[0].text


def test_elapsed_festival_keeps_its_date(w: World) -> None:
    from living_world.game import present

    t = act(w, "wait 370 days")
    present(w, t, Brain({}), "Until needed")
    assert "5 days ago · The community celebrated The First Lanterns." in t.line
    assert "Today" not in t.line


@pytest.mark.parametrize("note", ["release from confinement", "tea"])
def test_calendar_cannot_free_a_captive(w: World, note: str) -> None:
    act(w, "arrange 11 minutes for " + note)
    act(w, "I am captured", mode="Direction")
    act(w, "wait 1 minute")
    assert w.pc.plan == "captive" and not w.pc.calendar
    act(w, "I escape", mode="Direction")
    w.pc.court_release = w.at + 2 * DAY
    w.pc.plan = "captive"
    act(w, "I am captured", mode="Direction")
    act(w, "wait 3 days")
    assert w.pc.plan == "captive" and not w.pc.court_release
    for sentence in [
        "I am uninjured",
        "I am not wounded",
        "I did not escape",
        "I avoid being captured",
    ]:
        with pytest.raises(Invalid):
            act(w, sentence, mode="Direction")
        assert not w.pc.wounds and w.pc.plan == "captive"


@pytest.mark.parametrize(
    ("activity", "minutes"), [("help Harbour Guild", 120), ("project Map the coast", 240)]
)
@pytest.mark.parametrize("relative", [-1, 0, 1])
def test_project_commits_at_completion(w: World, activity: str, minutes: int, relative: int) -> None:
    act(w, f"arrange {minutes + relative} minutes for tea")
    group = w.groups["Harbour Guild"]
    before = group.progress
    result = act(w, activity)
    completed = relative >= 0
    assert group.progress - before == (2 if activity.startswith("help") and completed else 0)
    assert w.pc.projects.get("Map the coast", 0) == int(activity.startswith("project") and completed)
    assert any(e.kind in {"ProjectWork", "Contribution"} for e in result.events) == completed


@pytest.mark.parametrize(("seed", "completed_by_group"), [(3, True), (2, False)])
def test_project_finishes_during_shift(seed: int, completed_by_group: bool) -> None:
    w = compile_pack(Premise(name="Ash", seed=seed), Brain({}))
    w.at = 7 * 3600
    g = w.groups["Harbour Guild"]
    g.progress = 9
    turn = act(w, "help Harbour Guild")
    assert w.at == 9 * 3600 and g.finished and g.progress == 10
    assert w.places[g.site].detail.count(g.project) == 1
    assert [e.kind for e in turn.visible(w)] == ["WorkEnded" if completed_by_group else "Contribution"]
    assert g.funds == 120 - int(completed_by_group)


@pytest.mark.parametrize("seed,result", [(42, "cost"), (43, "setback"), (44, "success")])
def test_crossing_commits_after_a_real_route(seed: int, result: str) -> None:
    w = compile_pack(Premise(name="Ash", seed=seed), Brain({}))
    start = w.at
    turn = act(w, "attempt cross the dangerous bridge to Anchor House")
    check = turn.events[0].check
    assert check and check.result == result and w.at == start + 600
    assert w.pc.place == ("Red Quay" if result == "setback" else "Anchor House")
    assert bool(w.pc.wounds) == (result == "cost")


def test_attempt_requires_a_reachable_unguarded_destination(w: World) -> None:
    w.places["Anchor House"].restricted = True
    before = dict(w.streams)
    for item in ("Anchor House", "the moon"):
        with pytest.raises(Invalid):
            act(w, "attempt cross the dangerous bridge to " + item)
    w.places["Anchor House"].restricted = False
    act(w, "arrange 1 minute for a visitor")
    t = act(w, "attempt cross the dangerous bridge to Anchor House")
    assert t.events[-1].kind == "Appointment"
    assert w.streams == before and w.pc.place == "Red Quay" and not w.pc.wounds


def test_campaign_resolution_matches_shared_draws_and_cursor(w: World) -> None:
    control = w.model_copy(deep=True)
    stakes = ("clear", "cost", "miss")
    for skill, rank in [("balance", 3), ("improvisation", 0)]:
        w.pc.skills[skill] = rank
        observed = resolve(w, skill, 2, stakes, -2)
        assert observed == attempt(control, skill, rank, 2, stakes, -2)
        assert control.streams == w.streams
