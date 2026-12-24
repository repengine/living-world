"""Compare real policy, direct and delayed execution at the start and end of work."""

from pathlib import Path

import pytest
from community_audit import panel
from community_branches import execution
from operations import complete_activity, inn_layout, resident_baker

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.participation import Tender
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, conflict, kin, play, politics
from living_world.simulation.sources import withdraw


@pytest.mark.parametrize(("inn", "experimenter"), [("Square", "Alys"), ("Inn", "Tove")])
def test_an_unentered_history_and_resident_commands_use_the_same_execution(
    tmp_path: Path, inn: str, experimenter: str
) -> None:
    db = Ledger(tmp_path)
    db.start("base", resident_baker(inn == "Square", experimenter))
    for day in (2, 11):
        _, end = db.run("base", Command(kind="advance", until=day * DAY))
    events = db.history("base", limit=end.serial)
    assert events[0].number == 1 and events[-1].number == end.serial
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
    teaching = panel(db, "base", 1000, "study decision")
    learner = next(r for r in teaching if r["actor"] == "Kit" and r["participated"])
    instructor = next(r for r in teaching if r["actor"] == "Iona" and r["activities"])
    assert learner["participated"] == instructor["activities"] and learner["learned"]
    assert learner["performance"] == "participated" and instructor["performance"] == "completed"
    assert not learner["activities"] and not instructor["learned"]
    # Check all decisions. More journeys must not displace the receipt being tested
    # from a fixed-size research sample.
    sample = panel(db, "base", end.serial)
    for actor, case in [
        ("Giles", "inspect the survey of pasture"),
        ("Ewan", "repay a creditor"),
        (experimenter, "try improving bake"),
    ]:
        row = next(r for r in sample if r["actor"] == actor and r["choice"] == case)
        assert row["performance"] == "completed" and row["activities"]
    assert row["learned"] and row["fulfilled"] and row["outcomes"]
    assert isinstance(row["outcome"], list) and "method" not in row["outcome"]
    other = [r for r in sample if r["actor"] == "Harri" and r["choice"] == "repay a creditor"]
    assert other[0]["performance"] == "blocked" and not other[0]["activities"]
    outcome = other[-1]["outcome"]
    assert (
        other[-1]["performance"] == "completed" and isinstance(outcome, list) and "repayment" in outcome
    )
    assert not other[0]["results"] and not other[0]["changes"] and other[0]["direct_link"]
    assert all(r["benefit"] is None for r in sample)
    early = next(x for x in events if x.number == other[0]["id"])
    assert any(x.actor == "Odo" and x.kind == "attempt" and x.at <= early.at < x.until for x in events)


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

    w = opening()
    complete_activity(w, "Ruan", "visit", "", "Alys", 1)
    play.enter(w, "Alys", "")
    from living_world.simulation.decisions import disabled

    requested = w.at
    assert requested == 120
    play.start(w, Task(actor="Alys", verb="decline", target="Ruan"), disabled)
    assert w.at == requested and not w.tasks and not w.society.offers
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


@pytest.mark.parametrize("stock,units,hours", [("parts", 1, 2), ("wood", 2, 3)])
def test_a_quoted_repair_holds_specific_supplies_and_cannot_be_dismantled(
    stock: str, units: int, hours: int
) -> None:
    from living_world.simulation import workshop

    w = opening()
    n = "Jon"
    p = w.people[n]
    tool = w.economy.tools[n]
    asset = w.economy.assets[tool]
    asset.condition = 0
    accounts.endow(w, n, 0, {stock: units})
    before = p.labor
    t = Task(actor=n, verb="repair", item=tool)
    clock.begin(w, t)
    assert t.due == hours * H and p.inventory[stock] == 0
    assert w.economy.occupied[tool] == n
    with pytest.raises(Invalid):
        workshop.plan(w, Task(actor=n, verb="salvage", item=tool))
    with pytest.raises(Invalid, match="Only the clock"):
        workshop.complete(w, Task(actor=n, verb="salvage", item=tool))
    assert asset.original and w.economy.occupied[tool] == n
    clock.advance(w, H)
    activities.stop(w, n, suspend=True)
    assert p.labor == before - 1 and p.inventory[stock] == units
    if stock == "wood":
        accounts.endow(w, n, 0, {"parts": 1})
        accounts.transfer(w, n, p.town + " market", stock, units)
        with pytest.raises(Invalid):
            activities.resume(w, n)
        accounts.transfer(w, p.town + " market", n, stock, units)
    activities.resume(w, n)
    w.check()
    clock.advance(w, t.due)
    assert p.labor == before - hours and asset.condition == asset.original > 0
    assert not p.inventory[stock] and bool(p.inventory.get("parts")) == (stock == "wood")
    assert w.events[asset.source - 1].changes[stock] == -units
    w.check()


def test_a_merchant_withdrawing_before_maintenance_returns_held_parts_and_payment() -> None:
    from living_world.simulation import livelihoods

    w = opening()
    n = "Ruan"
    p = w.people[n]
    tool = w.economy.assets[w.economy.tools[n]]
    tool.condition = 0
    shop = p.town + " market"
    price = w.economy.markets[p.town].prices["parts"]
    before = p.coins, w.economy.stock[shop]["parts"]
    p.site = "Mill"
    assert not livelihoods.arrange_repair(w, n, submit=clock.begin) and not w.tasks
    p.site = "Square"
    assert livelihoods.arrange_repair(w, n, submit=clock.begin)
    t = w.tasks[n]
    assert t.batch and t.batch.inputs == {"parts": 1} and p.coins == before[0] - price
    completed = w.model_copy(deep=True)
    w.economy.markets[p.town].suspended = True
    for z in (w, completed):
        clock.advance(z, t.due)
        z.check()
    assert (p.coins, w.economy.stock[shop]["parts"]) == before and not tool.condition
    assert (
        completed.people[n].coins == before[0] - price
        and completed.economy.stock[shop]["parts"] == before[1] - 1
    )
    assert completed.economy.assets[w.economy.tools[n]].condition > 0


def test_survey_claim_excludes_fieldwork_and_follows_the_original_site() -> None:
    w = opening()
    t = Task(actor="Jon", verb="prospect", item="well")
    clock.begin(w, t)
    assert t.batch and t.batch.plot == "Jon plot"
    assert w.economy.occupied["Jon plot"] == "Jon"
    clock.advance(w, t.due - 1)
    w.economy.fields["Jon plot"].owner = "Ruan"
    clock.advance(w, t.due)
    assert not w.economy.projects and not w.economy.occupied
    (result,) = (
        e for e in w.events if e.actor == "Jon" and e.resolution and e.resolution.attempt == t.cause
    )
    assert result.kind == "blocked" and result.at == t.due and w.people["Jon"].labor == 6
    w.check()


def test_an_invitation_never_commits_the_listener_or_follows_them_out_of_reach() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    t = Task(actor="Vera", verb="visit", target="Mira")
    clock.begin(w, t)
    assert "Mira" not in w.tasks
    clock.travel(w, "Mira", "Alderwick")
    clock.advance(w, t.due)
    assert not w.society.offers and w.events[-1].kind == "blocked"
    w.check()


def test_barter_needs_both_tenders_and_renegotiation_after_a_rate_change() -> None:
    w = opening()
    a, b = "Jon", "Vera"
    accounts.endow(w, a, 0, {"grain": 4})
    accounts.endow(w, b, 0, {"wool": 2})
    before = accounts.totals(w)
    t = Task(actor=a, verb="barter", target=b, item="grain", units=4, in_return=Tender(item="wool"))
    clock.begin(w, t)
    assert t.holds == {a: {"grain": 4}, b: {"wool": 2}} and b in w.tasks
    assert accounts.totals(w) == before
    alternate = w.model_copy(deep=True)
    alternate.economy.markets[w.people[a].town].prices["wool"] *= 2
    for z in (w, alternate):
        clock.advance(z, t.due)
        assert not z.tasks and accounts.totals(z) == before
        z.check()
    assert w.people[a].inventory["wool"] == 2 and w.people[b].inventory["grain"] == 4
    assert alternate.people[a].inventory["grain"] == 4 and alternate.people[b].inventory["wool"] == 2
    assert alternate.events[-1].kind == "blocked"


def test_cancel_after_pause_returns_promised_payroll_capacity_and_records_exact_work() -> None:
    w = opening()
    play.enter(w, "Bess", "")
    shop = "Greyhaven market"
    h = w.economy.hiring[shop]
    money = w.people["Bess"].coins
    t = Task(actor="Bess", verb="work", item="build")
    clock.begin(w, t)
    assert t.batch and h.committed == t.batch.wage > 0
    clock.advance(w, H + 60)
    activities.stop(w, t.actor, suspend=True)
    clock.advance(w, w.at + 300)
    assert h.committed and "cancel" in play.suggestions(w)
    from living_world.simulation.decisions import disabled

    play.step(w, Command(kind="action", text="cancel"), disabled)
    ev = w.events[-1]
    assert ev.resolution and ev.resolution.interrupted and ev.resolution.elapsed == H + 60
    assert not h.committed and not w.suspended and w.people["Bess"].coins == money
    assert w.people["Bess"].labor == 6 and not w.economy.wages
    w.check()


def test_unfinished_purchase_claim_prevents_double_spend_without_auto_expanding() -> None:
    w = opening()
    shop = "Greyhaven market"
    n = "Bess"
    available = w.economy.stock[shop]["parts"]
    initial = w.people[n].inventory.get("parts", 0)
    accounts.endow(w, n, 100, {})
    t = Task(actor=n, verb="buy", item="parts", units=available + 3)
    clock.begin(w, t)
    assert t.quote and t.quote.amount == available and not w.economy.stock[shop]["parts"]
    accounts.endow(w, shop, 0, {"parts": 3})
    clock.advance(w, t.due)
    assert w.people[n].inventory["parts"] == initial + available and w.economy.stock[shop]["parts"] == 3
    assert any(e.kind == "purchase" and e.changes["unfilled"] == 3 for e in w.events)
    w.check()


def test_threat_stops_the_actual_shift_and_releases_the_workspace() -> None:
    from living_world.simulation.decisions import disabled

    w = opening()
    n = "Bess"
    play.enter(w, n, "")
    shop = w.economy.stock["Greyhaven market"]
    wood = shop["wood"]
    clock.begin(w, Task(actor=n, verb="work", item="build"))
    clock.advance(w, H)
    assert w.at == H and shop["wood"] == wood - 2
    far = w.model_copy(deep=True)
    far.people["Jon"].site = "Keep"
    with pytest.raises(Invalid, match="opponent"):
        politics.begin(far, "Jon", n, False)
    assert far.tasks[n].verb == "work"
    politics.begin(w, "Jon", n, False)
    assert w.suspended[n].due == 3 * H and w.people[n].labor == 7
    assert n not in w.economy.occupied.values() and shop["wood"] == wood
    for who in (n, "Jon"):
        assert w.tasks[who].verb == "confrontation"
        with pytest.raises(Invalid):
            clock.travel(w, who, "Alderwick")
    with pytest.raises(Invalid):
        activities.resume(w, n)
    w.check()
    for z in (w, World.model_validate_json(w.model_dump_json())):
        play.step(z, Command(kind="action", text="yield"), disabled)
        assert not z.civic.army and "Jon" not in z.tasks
        play.step(z, Command(kind="action", text="resume"), disabled)
        assert z.at == 4 * H
        assert z.economy.work["build"] == 4 and z.people[n].labor == 4
        assert z.economy.stock["Greyhaven market"]["wood"] == wood - 2
        z.check()
    assert w.model_dump() == z.model_dump()


def test_road_closed_during_a_march_costs_the_whole_return_journey() -> None:
    w = opening(42)
    politics.begin(w, "Hugh", "Greyhaven", True)
    a = w.civic.army
    assert a and all(w.tasks[n].due == 6 * H for n in a.party)
    clock.advance(w, 6 * H)
    assert a.phase == "march" and not a.defenders
    arrival = a.due
    assert all(w.travel[n].due == arrival and n not in w.tasks for n in a.party)
    with pytest.raises(Invalid):
        conflict.incident(w, "Hugh", "parley", "", submit=clock.begin)
    clock.block(w, "road", 2)
    clock.advance(w, arrival)
    assert not w.civic.army and not w.counters.get("alarm")
    home = 2 * arrival - 6 * H
    assert all(w.travel[n].due == home and w.travel[n].destination == a.town for n in a.party)
    for z in (w, World.model_validate_json(w.model_dump_json())):
        clock.advance(z, home)
        assert all(z.people[n].town == a.town and n not in z.travel for n in a.party)
        assert not z.counters.get("blow")
        z.check()
    assert w.model_dump() == z.model_dump()


@pytest.mark.parametrize("words", ["You are a fool.", "I see you.", "It is good to see you."])
def test_uninterpreted_words_require_both_people_but_prove_contact_only(words: str) -> None:
    from living_world.domain.ties import bond
    from living_world.simulation.decisions import disabled

    w = opening()
    play.enter(w, "", "Tess")
    n, k = w.player, "Mira"
    b = bond(w.people[k], n)
    t = Task(actor=n, verb="speak", target=k, words=words)
    clock.begin(w, t)
    assert w.tasks[k].due == t.due == 8 + len(words.split()) // 2
    clock.advance(w, t.due - 1)
    assert not w.counters.get("speech") and not w.replies
    assert b.first_day == -1
    separated = w.model_copy(deep=True)
    activities.stop(separated, k)
    clock.advance(separated, t.due)
    assert not separated.replies and not separated.counters.get("reply")
    assert not (separated.tasks.keys() & {k, n})
    clock.advance(w, t.due)
    spoken, heard = w.events[-2:]
    assert spoken.resolution and spoken.resolution.participants == [n, k]
    assert words in spoken.text and heard.kind == "reply" and spoken.number in heard.causes
    assert set(heard.audience) == {n, k}
    play.step(w, Command(kind="say", target=k, text=words), disabled)
    assert b.first_day == 0 and b.familiarity == 1
    assert not (b.affection or b.trust or b.shared or b.respect or w.people[k].reputation.get(n))
    assert w.people[k].labor == 8 and w.people[n].labor == 8
    assert not w.counters.get("visit")
    clock.begin(w, Task(actor=k, verb="rest", units=1))
    assert k in play.nearby(w) and k not in play.listeners(w)
    with pytest.raises(Invalid, match="unavailable"):
        play.step(w, Command(kind="say", target=k, text=words), disabled)
    assert w.tasks[k].verb == "rest" and w.counters["reply"] == 2
    w.check()


def test_a_paused_action_does_not_claim_an_unusable_tool_or_absent_recipient() -> None:
    for t in (
        Task(actor="Kit", verb="work", item="fish", work_for="private"),
        Task(actor="Alys", verb="aid", target="Hale", item="coins"),
        Task(actor="Ruan", verb="visit", target="Hale"),
        Task(actor="Bess", verb="pledge", target="Hale", item="coins"),
    ):
        w = opening()
        clock.begin(w, t)
        clock.advance(w, 1)
        activities.stop(w, t.actor, suspend=True)
        w.economy.assets["Kit nets"].condition = 0
        w.people["Hale"].site = "Mill"
        held = w.people[t.actor].coins
        with pytest.raises(Invalid):
            activities.resume(w, t.actor)
        assert not w.tasks and not w.economy.occupied and w.people[t.actor].coins == held
        assert t.elapsed == 1
        w.people["Hale"].site = "Square"
        w.economy.assets["Kit nets"].condition = 14
        activities.resume(w, t.actor)
        clock.advance(w, t.due)
        receipt = next(
            e.resolution for e in w.events if e.resolution and e.resolution.attempt == t.cause
        )
        assert receipt.completed and receipt.elapsed == w.at
        w.check()


def test_one_owner_for_each_settlement_operation_and_one_validation_of_quantity() -> None:
    from living_world.simulation import appeals, economy, social

    owners = (appeals.VERBS, economy.VERBS, politics.VERBS, social.VERBS)
    assert len(set.union(*owners)) == sum(map(len, owners))
    w = opening()
    for verb in ("ration", "gift", "request", "tax"):
        with pytest.raises(Invalid, match="positive amount"):
            clock.begin(w, Task(actor="Luz", verb=verb, units=0))
    assert not w.events and not w.tasks


def test_research_distinguishes_practice_from_the_experiment_that_preceded_it(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("supplied", inn_layout(False))
    _, start = db.run("supplied", Command(kind="advance", until=5 * DAY))
    _, stocked = db.run("supplied", Command(kind="advance", until=6 * DAY))
    ordinary = next(e for e in stocked.events if e.actor == "Tove" and e.kind == "work decision")
    assert ordinary.choice == "bake" and "grind" in ordinary.changes
    assert db.replay("supplied") == 2
    # Isolate a shortage of flour. The worker remains free to mill, to
    # take other work or to decline. No starting proficiency or aim.
    shop = start.people["Tove"].town + " market"
    assert not start.people["Tove"].skills.get("grind")
    accounts.transfer(start, shop, "outside", "flour", start.economy.stock[shop]["flour"])
    db.start("trading", start)
    _, interim = db.run("trading", Command(kind="advance", until=7 * DAY))
    assert interim.people["Tove"].skills["grind"] == 1
    [trial_row] = [
        r
        for r in panel(db, "trading", interim.serial)
        if r["actor"] == "Tove" and r["choice"] == "try improving grind"
    ]
    assert trial_row["performance"] == "completed" and not trial_row["learned"]
    # Hold learning through the experiment fixed. Compare a visible limit on
    # grazing with the same choice when the herd can support another worker.
    restricted = interim.model_copy(deep=True)
    herd = restricted.economy.land[restricted.people["Tove"].town].resources["herd"]
    withdraw(herd, herd.stock - 1)
    db.start("limited", restricted)
    limited_revision, after = db.run("limited", Command(kind="advance", until=8 * DAY))
    assert after.people["Tove"].skills["grind"] == 2
    [mill] = [e for e in after.events if e.actor == "Tove" and e.kind == "work decision"]
    assert mill.choice == "grind" and mill.comparison
    assert "animals" in mill.comparison.options["own graze"].excluded
    [milling] = [e for e in after.events if e.actor == "Tove" and e.kind == "work"]
    assert (
        milling.skill == "grind" and milling.resolution and milling.resolution.decision == mill.number
    )
    [gain] = [
        e for e in after.events if e.actor == "Tove" and e.kind == "learned" and e.skill == "grind"
    ]
    assert milling.number in gain.causes
    assert any(a.proof == gain.number for a in after.people["Tove"].development.former)
    assert db.replay("limited") == limited_revision

    _, diverted = db.run("trading", Command(kind="advance", until=8 * DAY))
    [other] = [e for e in diverted.events if e.actor == "Tove" and e.kind == "work decision"]
    assert (
        other.choice == "own graze"
        and other.changes["own graze"] > other.changes["grind"] == mill.changes["grind"]
    )
    [work] = [e for e in diverted.events if e.actor == "Tove" and e.kind == "work"]
    assert work.skill == "graze" and work.beneficiary == "Tove" and work.changes["food"] > 0
    p = diverted.people["Tove"]
    assert p.skills["grind"] == 1 and not p.development.aims["mastery"].proof
    rev, end = db.run("trading", Command(kind="advance", until=10 * DAY))
    assert end.people["Tove"].skills["grind"] == 2
    assert db.replay("trading") == rev
    events = db.history("trading", limit=end.serial)
    # The learner did not start out a miller. Trace practice, purchase and the test itself.
    early_skill = next(
        e for e in events if e.actor == "Tove" and e.kind == "learned" and e.skill == "grind"
    )
    sample_bought = next(
        e for e in events if e.actor == "Tove" and e.kind == "purchase" and e.changes.get("grain") == 1
    )
    trial = next(e for e in events if e.actor == "Tove" and e.kind == "trial" and e.skill == "grind")
    assert early_skill.number < sample_bought.number < trial.number
    assert any(
        e.number in early_skill.causes and e.kind == "work" and e.skill == "grind" for e in events
    )
    later = next(
        e
        for e in events
        if e.actor == "Tove" and e.kind == "learned" and e.skill == "grind" and e.number > trial.number
    )
    assert trial.at < interim.at < work.at < diverted.at < later.at
    assert trial.check and trial.check.result == "cost"
    assert any(
        e.kind == "work" and e.number in later.causes and e.number > trial.number for e in events
    )
    row = next(
        r
        for r in panel(db, "trading", end.serial)
        if r["actor"] == "Tove" and r["choice"] == "try improving grind"
    )
    assert row["performance"] == "completed" and row["activities"]
    assert not row["learned"] and not row["fulfilled"]
    assert any(a.proof == later.number for a in end.people["Tove"].development.former)
