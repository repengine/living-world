"""Compare real policy, direct and delayed execution at the start and end of work."""

from pathlib import Path

import pytest
from community_audit import panel
from community_branches import execution

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, play, politics


def test_an_unentered_history_and_resident_commands_use_the_same_execution(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("base", opening(42))
    for day in (2, 11):
        db.run("base", Command(kind="advance", until=day * DAY))
    events = db.history("base", limit=5000)
    cases = [
        ("Giles", 1, "inspect pasture", "document", 900, 0),
        ("Ewan", 2, "repay 15 Mira", "repayment", 60, 0),
        ("Iona", 10, "teach repair Kit", "lesson", H, 1),
    ]
    for actor, date, text, kind, seconds, labor in cases:
        at = date * DAY
        result = next(e for e in events if e.actor == actor and e.kind == kind and e.at >= at)
        receipt = result.resolution
        assert receipt and receipt.completed and receipt.elapsed == seconds
        assert receipt.attempt in result.causes and result.at == at + seconds
        start = next(e for e in events if e.number == receipt.attempt)
        assert start.at == at and start.until == result.at and receipt.decision in start.causes
        # Inheriting an active shift one second before completion keeps all the holds.
        _, prior = db.enter("base", actor + "-prior", actor=actor, at=at + seconds - 1)
        assert all(prior.tasks[n].due == result.at for n in receipt.participants)
        assert not any(e.kind == kind and e.at >= at for e in db.history(actor + "-prior"))
        if kind == "lesson":
            assert prior.people["Kit"].work == "deckhand" and not prior.people["Kit"].skills.get(
                "repair"
            )
        if kind == "repayment":
            assert prior.people[actor].debts["Mira"] == 15
        if kind == "document":
            assert "pasture" not in prior.people[actor].known_docs
        rev, after = db.run(actor + "-prior", Command(kind="wait", until=result.at))
        assert any(e.kind == kind for e in db.history(actor + "-prior", viewer=actor))
        assert Ledger(tmp_path).replay(actor + "-prior") == rev
        for n in receipt.participants:
            assert after.people[n].labor == prior.people[n].labor - labor
        for mode in ("action", "order"):
            key = actor + "-" + mode
            db.enter("base", key, actor=actor, at=at - 1)
            _, before = db.run(key, Command(kind="wait", until=at))
            delay = 60 if mode == "order" else 0
            if delay:
                db.run(key, Command(kind="order", text="in 1 minute, " + text))
                _, pending = db.run(key, Command(kind="wait", until=at + delay + seconds - 1))
                assert actor in pending.tasks
                command = Command(kind="wait", until=at + delay + seconds)
            else:
                command = Command(kind="action", text=text)
            rev, current = db.run(key, command)
            history = db.history(key, viewer=actor)
            actual = next(e for e in history if e.kind == kind and e.at >= at)
            assert actual.resolution and actual.resolution.elapsed == seconds
            assert actual.at == at + delay + seconds and actual.changes == result.changes
            assert actual.resolution.participants == receipt.participants
            assert all(
                current.people[n].labor == before.people[n].labor - labor for n in receipt.participants
            )
            assert db.replay(key) == rev
    # Selection, mentor consent and later practice are distinct. The test picks none of them.
    decisions = [e for e in events if e.kind == "study decision" and 10 * DAY <= e.at < 11 * DAY]
    assert {e.actor for e in decisions} >= {"Kit", "Iona"}
    assert len(next(e for e in decisions if e.actor == "Kit").changes) > 2
    assert any(e.kind == "learned" and e.actor == "Kit" and e.skill == "repair" for e in events)
    sample = panel(db, "base", 200)
    for case in ["inspect the survey", "repay a creditor", "try improving bake"]:
        row = next(r for r in sample if r["choice"] == case)
        assert row["performance"] == "completed" and row["activities"]
    assert row["learned"] and row["fulfilled"] and row["outcomes"]
    assert isinstance(row["outcome"], list) and "method" not in row["outcome"]


def test_reading_an_exclusive_record_rechecks_custody_and_releases_on_failure() -> None:
    w = opening()
    clock.begin(w, Task(actor="Nico", verb="inspect", item="pasture"))
    with pytest.raises(Invalid, match="workspace"):
        clock.begin(w, Task(actor="Giles", verb="inspect", item="pasture"))
    clock.advance(w, 899)
    assert not w.people["Nico"].known_docs
    w.civic.custody["pasture"] = "Giles"
    clock.advance(w, 900)
    assert not w.people["Nico"].known_docs and not w.economy.occupied
    row = w.events[-1]
    assert row.kind == "blocked" and row.resolution and not row.resolution.completed
    clock.begin(w, Task(actor="Giles", verb="inspect", item="pasture"))
    clock.advance(w, 1800)
    assert w.people["Giles"].readings["pasture"] == w.civic.records["pasture"]
    w.check()


def test_a_debt_can_come_due_while_someone_is_unavailable() -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    p, q = w.people[n], w.people[k]
    p.debts[k] = 3
    p.traits["honesty"] = 100
    due = H + 137
    w.economy.loan_due[n] = {k: due}
    total = accounts.totals(w)
    before = q.coins
    busy = w.model_copy(deep=True)
    clock.begin(busy, Task(actor=k, verb="rest", units=2))
    clock.advance(busy, due - 1)
    assert not busy.economy.defaulted.get(n)
    clock.advance(busy, due)
    assert busy.economy.defaulted[n][k] and busy.people[k].coins == before
    clock.advance(w, 137)
    assert w.tasks[n].verb == "repay" and w.tasks[k].verb == "attend"
    assert accounts.totals(w) == total and p.debts[k] == 3 and q.coins == before
    with pytest.raises(Invalid):
        clock.travel(w, k, "Alderwick")
    clock.advance(w, 196)
    paused = w.model_copy(deep=True)
    activities.stop(paused, n, suspend=True)
    assert not paused.tasks and paused.people[n].coins == p.coins + 3
    paused.people[k].site = "Mill"
    with pytest.raises(Invalid):
        activities.resume(paused, n)
    paused.people[k].site = "Square"
    activities.resume(paused, n)
    for line in (w, paused):
        clock.advance(line, 197)
        assert line.people[k].coins == before + 3 and k not in line.people[n].debts
        clock.advance(line, due)
        assert not line.economy.defaulted.get(n)
        assert line.counters["repayment"] == 1
        line.check()


def test_interrupt_and_withdraw_an_unrelated_lesson() -> None:
    w = opening()
    t = Task(actor="Bess", verb="teach", target="Bran", item="build")
    clock.begin(w, t)
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor="Bran", verb="work", item="gather"))
    clock.advance(w, H - 1)
    activities.stop(w, "Bess", suspend=True)
    assert not w.tasks and not w.counters.get("lesson")
    kinship = w.people["Bran"]
    kinship.health = 11
    with pytest.raises(Invalid):
        activities.resume(w, "Bess")
    kinship.health = 100
    activities.resume(w, "Bess")
    denied = World.model_validate_json(w.model_dump_json())
    politics.hold(denied, "Bran", t.cause)
    assert "Bess" not in denied.tasks
    clock.advance(denied, H)
    assert not denied.counters.get("lesson") and denied.people["Bess"].labor == 7
    clock.advance(w, H)
    assert w.counters["lesson"] == 1 and w.people["Bess"].labor == kinship.labor == 7
    assert w.economy.experience["Bran"]
    w.check()


def test_death_returns_held_payment_before_the_estate() -> None:
    w = opening()
    before = w.people["Mira"].coins
    clock.begin(w, Task(actor="Ewan", verb="repay", target="Mira", units=15))
    clock.advance(w, 30)
    kin.death(w, "Ewan", "illness")
    assert w.people["Mira"].coins == before + 15 and not w.counters.get("repayment")
    assert not w.tasks
    w.check()


def test_communication_and_handoffs_require_reunion() -> None:
    from living_world.simulation.decisions import disabled

    w = opening(41)
    play.enter(w, "Kit", "")
    for text in ("request passage to Keep", "cross the guarded bridge to the Keep", "whistle a tune"):
        play.step(w, Command(kind="action", text=text), disabled)
    assert "Bess" not in w.events[-1].audience and "Bess" not in play.nearby(w)
    before = w.people["Bess"].inventory["food"]
    for cmd in (
        Command(kind="action", text="give 1 food Bess"),
        Command(kind="say", target="Bess", text="Hello"),
    ):
        with pytest.raises(Invalid):
            play.step(w, cmd, disabled)
    assert w.people["Bess"].inventory["food"] == before
    play.step(w, Command(kind="action", text="walk to Square"), disabled)
    play.step(w, Command(kind="action", text="give 1 food Bess"), disabled)
    assert w.people["Bess"].inventory["food"] == before + 1
    receipt = w.events[-1].resolution
    assert receipt and execution(w.events, receipt.attempt) == "executed"
    assert execution(w.events[:1], receipt.attempt) == "pending"
    w.check()


def test_refusing_an_offer_is_immediate_but_an_unbound_action_never_gets_a_token_minute() -> None:
    from living_world.simulation import social

    w = opening()
    social.perform(w, "Ruan", "visit", "", "Alys", 1)
    play.enter(w, "Alys", "")
    from living_world.simulation.decisions import disabled

    play.start(w, Task(actor="Alys", verb="decline", target="Ruan"), disabled)
    assert w.at == 0 and not w.tasks and not w.society.offers
    assert w.events[-1].kind == "declined"
    receipt = w.events[-1].resolution
    assert receipt and receipt.elapsed == 0
    with pytest.raises(Invalid, match="physical method"):
        clock.begin(w, Task(actor="Alys", verb="unspecified"))
    assert not w.tasks
    w.check()


def test_paused_voluntary_work_pays_only_elapsed_labor_and_improves_the_road_once() -> None:
    w = opening()
    p = w.people["Ada"]
    initial = p.labor
    accounts.transfer(w, p.town + " market", p.name, "wood", 1)
    count = p.inventory["wood"]
    clock.block(w, "road", 5)
    task = Task(actor=p.name, verb="repair road")
    clock.begin(w, task)
    assert task.due == 2 * H and p.inventory["wood"] == count - 1
    clock.advance(w, H)
    activities.stop(w, p.name, suspend=True)
    assert p.labor == initial - 1 and p.inventory["wood"] == count and w.blocked["road"] == 5
    clock.advance(w, w.at + 1)
    activities.resume(w, p.name)
    clock.advance(w, task.due)
    assert p.labor == initial - 2 and p.inventory["wood"] == count - 1 and w.blocked["road"] == 3
    assert w.civic.construction[p.town] == 1 and not w.economy.occupied
    w.check()
