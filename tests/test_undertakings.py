"""Work belongs to a particular agreement even when a similar activity is available."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, play, preparations, projects, shifts, social
from living_world.simulation.decisions import disabled


def fieldwork() -> World:
    w = opening()
    w.at = 94 * DAY
    f = w.economy.fields["Willa plot"]
    f.sown = 2
    f.rotation = 0
    complete_activity(w, "Jori", "project", "till", "Willa", 1)
    complete_activity(w, "Willa", "accept", "", "Jori", 1)
    return w


def test_a_landless_guard_and_owner_work_an_identified_crop_on_distinct_days() -> None:
    w = fieldwork()
    bid = w.society.offers[0]
    f = w.economy.fields[bid.plot]
    assert bid.beneficiary == "Willa" and not projects.ready(w, bid, "Willa")
    clock.begin(w, Task(actor="Jori", verb="contribute", target="Willa"))
    b = w.tasks["Jori"].batch
    assert b and b.account == "Willa" and b.plot == "Willa plot" and not b.payer
    clock.advance(w, w.at + 2 * H)
    assert f.tended == 1 and f.growth and not projects.ready(w, bid, "Willa")
    before = f.growth
    clock.advance(w, 95 * DAY + 3 * H)
    assert f.tended == 2 and f.growth > before
    complete = next(e for e in w.events if e.kind == "joint work")
    shifts = [
        e
        for e in w.events
        if e.kind == "work" and e.actor in ("Jori", "Willa") and e.beneficiary == "Willa"
    ]
    assert {e.actor for e in shifts} == {"Willa", "Jori"}
    assert "Willa plot" in complete.text and all(e.skill == "till" for e in shifts)
    w.check()


def test_ownership_cannot_change_during_the_job() -> None:
    w = fieldwork()
    t = Task(actor="Jori", verb="contribute", target="Willa")
    clock.begin(w, t)
    f = w.economy.fields["Willa plot"]
    f.owner = "Giles"
    clock.advance(w, t.due)
    a = w.society.offers[0]
    assert not f.tended and not a.contributions and a.impediments["Jori"]
    assert not w.counters.get("joint work")
    w.check()


def test_a_pledge_can_be_paid_in_parts_but_only_on_its_own_terms(tmp_path: Path) -> None:
    w = opening()
    complete_activity(w, "Alys", "pledge", "coins", "Hale", 3)
    complete_activity(w, "Hale", "accept", "", "Alys", 1)
    db = Ledger(tmp_path)
    initial = w.people["Hale"].coins
    db.start("a", w)
    db.enter("a", "pay", actor="Alys")
    for text in ("fulfill 1 food Hale", "fulfill 4 coins Hale"):
        _, other = db.run("pay", Command(kind="action", text=text))
        assert other.people["Hale"].coins == initial and not other.society.kept
    _, p = db.run("pay", Command(kind="action", text="fulfill 1 coins Hale"))
    assert p.people["Hale"].coins == initial + 1 and not p.society.kept
    a = p.society.offers[0]
    entry = play.notebook(p)["Commitments"][0]
    assert a.delivered == 1 and "1 of 3" in entry and "Alys will bring 3 coins to Hale." in entry
    for who, partner in (("Alys", "Hale"), ("Hale", "Alys")):
        [m] = [m for m in p.people[who].episodes[partner] if m.event == a.accepted]
        assert m.text.startswith("Hale accepted Alys's pledge proposal.")
        assert "Alys will bring 3 coins to Hale." in m.text
        assert "end of day 4" in m.text
    assert not p.people["Hale"].bonds.get("Alys")
    rev, p = db.run("pay", Command(kind="action", text="fulfill Hale"))
    assert p.people["Hale"].coins == initial + 3 and p.society.kept == 1
    final = next(e for e in db.history("pay") if e.kind == "pledge kept")
    assert final.movement and final.movement.amount == 2 and a.receipts[0] in final.causes
    assert not p.society.offers and Ledger(tmp_path).replay("pay") == rev


def test_unfinished_output_is_returned_before_the_estate_is_distributed() -> None:
    w = opening()
    complete_activity(w, "Alys", "project", "gather", "Ruan", 1)
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    play.enter(w, "Alys", "")
    play.step(w, Command(kind="action", text="contribute Ruan"), disabled)
    store = w.society.offers[0].store
    stock = w.economy.stock[store]["food"]
    assert stock and not w.society.kept
    invalid = w.model_copy(deep=True)
    invalid.society.offers[0].goods.clear()
    with pytest.raises(Invalid):
        invalid.check()
    before = w.people["Alys"].inventory["food"]
    w.people["Ruan"].will = "Hale"
    kin.death(w, "Ruan", "illness")
    assert store not in w.economy.stock and w.people["Alys"].inventory["food"] == before + stock
    assert not w.society.kept
    w.check()


def test_a_real_intervening_harvest_cancels_work_without_a_betrayal() -> None:
    w = fieldwork()
    w.at = 182 * DAY
    bid = w.society.offers[0]
    bid.due = w.day + 3
    w.economy.cultivate["Willa"] = True
    from living_world.simulation import production

    b = production.plan(w, "Giles", "till", "Alderwick market", bid.plot)
    assert b

    # The third party works with an actual public authorization.
    w.economy.hiring["Alderwick market"].expires = w.day + 1
    assert shifts.offer(w, b)
    authority = w.economy.hiring["Alderwick market"]
    assert not authority.committed and b.wage > 0
    clock.begin(w, Task(actor="Giles", verb="work", item="till", batch=b, routine=True))
    assert authority.committed == b.wage
    clock.advance(w, w.at + b.hours * H)
    crop = w.economy.fields[bid.plot]
    assert crop.harvest_event and not crop.sown
    social.daily(w, submit=clock.begin)
    cancellation = next(e for e in w.events if e.kind == "project displaced")
    assert crop.harvest_event in cancellation.causes and not w.society.broken
    assert not w.people["Jori"].concerns and not w.people["Willa"].concerns
    w.check()


def test_sequential_collectors_can_leave_but_cannot_receive_their_share_at_a_distance() -> None:
    w = opening()
    p, q = w.people["Ruan"], w.people["Alys"]
    initial = p.inventory["food"]
    complete_activity(w, p.name, "project", "gather", q.name, 1)
    complete_activity(w, q.name, "accept", "", p.name, 1)
    for n, k in ((p, q), (q, p)):
        clock.begin(w, Task(actor=n.name, verb="contribute", target=k.name))
        clock.advance(w, w.at + 2 * H)
        if n == p:
            p.site = "Keep"
    assert w.society.kept and p.inventory["food"] == initial
    (account,) = w.society.deposits
    count = w.economy.stock[account]["food"]
    assert count > 0

    preparations.collections(w, submit=clock.begin)
    assert p.inventory["food"] == initial
    w.check()
    p.site = q.site
    preparations.collections(w, submit=clock.begin)
    assert p.inventory["food"] == initial and w.tasks[p.name].verb == "collect"
    clock.advance(w, w.tasks[p.name].due)
    assert p.inventory["food"] == initial + count and not w.society.deposits
    w.check()


def test_suspended_fieldwork_cannot_reoccupy_a_transferred_plot() -> None:
    w = fieldwork()
    t = Task(actor="Jori", verb="contribute", target="Willa")
    clock.begin(w, t)
    clock.advance(w, w.at + H)
    activities.stop(w, "Jori", suspend=True)
    f = w.economy.fields["Willa plot"]
    f.owner = "Giles"
    with pytest.raises(Invalid, match="land"):
        activities.resume(w, "Jori")
    assert "Willa plot" not in w.economy.occupied and t.elapsed == H and not f.tended
    f.owner = "Willa"
    activities.resume(w, "Jori")
    clock.advance(w, t.due)
    assert w.economy.fields["Willa plot"].tended == 1 and w.people["Jori"].labor == 6
    w.check()


def test_a_shared_recipe_binds_two_accounts_and_survives_one_remaining_hour(tmp_path: Path) -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    shop = w.people[n].town + " market"
    accounts.transfer(w, shop, n, "grain", 1)
    accounts.transfer(w, shop, k, "fuel", 1)
    complete_activity(w, n, "project", "supper", k, 1)
    complete_activity(w, k, "accept", "", n, 1)
    a = w.society.offers[0]
    w.people[k].labor = 2
    agreed = w.at
    clock.begin(w, Task(actor=n, verb="contribute", target=k))
    clock.advance(w, agreed + H)
    b = w.tasks[k].batch
    assert b and b.supplies(consumed_only=True) == {k: {"fuel": 1}, a.store: {"grain": 1}}
    assert b.supplies() == {k: {"fuel": 1, "pan": 1}, a.store: {"grain": 1}}
    assert not accounts.available(w, k, "pan")
    assert not accounts.available(w, a.store, "grain") and not accounts.available(w, k, "fuel")
    assert accounts.possessed(w, a.store) == {"grain": 1}
    w.check()
    death = w.model_copy(deep=True)
    kin.death(death, n, "illness")
    assert k not in death.tasks and accounts.available(death, k, "fuel") == 1
    assert death.society.estates[n] == k
    assert (
        accounts.available(death, k, "pan")
        == accounts.possessed(w, k)["pan"] + accounts.available(w, n, "pan")
        == 2
    )
    assert a.store not in death.economy.stock and not death.society.kept
    death.check()
    clock.advance(w, agreed + 2 * H)
    activities.stop(w, k, suspend=True)
    assert w.people[k].labor == 1 and accounts.available(w, k, "fuel") == 1
    assert accounts.available(w, k, "pan") == 1
    w.people[n].site = "Inn"
    with pytest.raises(Invalid, match="diner"):
        activities.resume(w, k)
    w.people[n].site = "Square"
    db = Ledger(tmp_path)
    db.start("paused", w)
    db.enter("paused", "cook", actor=k)
    rev, done = db.run("cook", Command(kind="action", text="resume"))
    assert done.at == agreed + 3 * H and done.people[k].labor == 0
    assert accounts.available(done, k, "pan") == 1 and not done.economy.consumed.get("pan")
    assert done.society.kept == 1 and a.store not in done.economy.stock
    assert [accounts.available(done, p, "food") - accounts.available(w, p, "food") for p in (n, k)] == [
        1,
        1,
    ]
    assert not accounts.available(done, k, "fuel") and db.replay("cook") == rev


@pytest.mark.parametrize("finish", [True, False])
def test_a_player_can_leave_a_shared_plot_one_second_before_credit(
    tmp_path: Path, finish: bool
) -> None:
    db = Ledger(tmp_path)
    w = fieldwork()
    db.start("farm", w)
    n = "Jori"
    _, entered = db.enter("farm", "shift", actor=n)
    assert any(
        "Willa plot, for Willa" in line and "different days without pay" in line
        for line in play.notebook(entered)["Commitments"]
    )
    db.run("shift", Command(kind="order", text="in 1 minute, contribute Willa"))
    end = w.at + 60 + 2 * H
    _, early = db.run("shift", Command(kind="wait", until=end - 1))
    assert early.tasks[n].due == end and "Willa plot" in early.economy.occupied
    _, paused = db.run("shift", Command(kind="action", text="interrupt"))
    assert "unfinished" in play.scene(paused)
    assert paused.suspended[n].elapsed == 2 * H - 1 and "Willa plot" not in paused.economy.occupied
    assert not paused.society.offers[0].contributions
    db.run("shift", Command(kind="action", text="walk to Inn"))
    with pytest.raises(Invalid, match="Return"):
        db.run("shift", Command(kind="action", text="resume"))
    _, back = db.run("shift", Command(kind="action", text="walk to Square"))
    assert "resume" in play.suggestions(back)
    rev, done = db.run("shift", Command(kind="action", text="resume" if finish else "cancel"))
    assert done.at == back.at + int(finish) and done.people[n].labor == 6
    assert done.economy.fields["Willa plot"].tended == int(finish)
    assert (n in done.society.offers[0].contributions) is finish
    assert not done.society.kept and "Willa plot" not in done.economy.occupied
    effects = [e for e in db.history("shift", viewer=n) if e.kind == "contribution" and e.actor == n]
    assert len(effects) == int(finish)
    if finish:
        assert "Willa plot" in effects[0].text
    with pytest.raises(Invalid, match="Nothing"):
        db.run("shift", Command(kind="action", text="interrupt"))
    assert Ledger(tmp_path).replay("shift") == rev
