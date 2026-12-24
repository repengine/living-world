"""A returning resident, and the same observed history seen from three different positions."""

from pathlib import Path

from operations import complete_activity, through

from living_world.application.journal import Ledger
from living_world.domain import DAY
from living_world.domain.state import Command, Event, H
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, play


def test_a_persons_work_and_their_memory_of_a_visitor_survive_a_season(tmp_path: Path) -> None:
    """Does an actual season of other activity displace, repeat or correct either encounter?"""
    db = Ledger(tmp_path)
    db.start("home", opening(42, False))
    actor, other = "Alys", "Ruan"
    line = "visits"
    db.enter("home", line, actor)
    db.run(line, Command(kind="order", text="authorize meals and water"))
    _, first = db.run(line, Command(kind="action", text=f"give 1 food {other}"))
    [original] = first.people[other].episodes[actor]
    _, morning = through(db, line, DAY + 30 * 60)
    writer = morning.people[other]
    [entry] = [i for i, note in writer.record.items() if note.copy_of == original]
    db.run(line, Command(kind="action", text=f"give 2 food {other}"))
    _, departed = db.run(line, Command(kind="action", text="leave 91 days"))
    before = departed.people[other]
    [encounter, later] = before.episodes[actor]
    assert encounter == original and later.at // DAY == 1
    assert before.bonds[actor].gratitude > 0 and before.bonds[actor].trust > 0
    date = departed.people[actor].return_at
    assert departed.people[actor].away and date == departed.at + 91 * DAY
    _, back = through(db, line, date)
    assert not back.people[actor].away and back.at == date
    assert back.people[other].episodes[actor] == before.episodes[actor]
    assert back.people[actor].practice == departed.people[actor].practice
    while other not in play.listeners(back) or actor in back.tasks:
        assert back.at < date + DAY
        _, back = through(db, line, back.at + 600)
    rev, met = db.run(line, Command(kind="say", target=other, text="Good to see you."))
    account = met.people[other].recollections[actor]
    assert account.episode == original and account.association == later
    assert "1 food" in met.trail[-1] and "day 2." in met.trail[-1] and account.reply
    assert not account.checked and not account.corrected
    task = met.tasks[other]
    assert task.verb == "consult" and task.citation == entry and actor not in met.tasks
    db.fork(line, "left", rev)
    sibling, missed = db.run("left", Command(kind="action", text="walk to Inn"))
    revised = missed.people[other].recollections[actor]
    assert revised.checked and not revised.corrected
    assert revised.correction() not in str(missed.trail)
    restored = Ledger(tmp_path)
    _, checked = through(restored, line, task.due)
    assert (
        checked.tasks[other].verb == "speak"
        and not checked.people[other].recollections[actor].corrected
    )
    assert checked.trail == met.trail
    _, corrected = through(restored, line, checked.tasks[other].due)
    p = corrected.people[other]
    change = p.recollections[actor]
    assert change.checked and change.corrected and change.entry == entry
    assert change.reply == account.reply and change.date() == account.date()
    assert change.correction() in corrected.trail[-1] and "day 1." in corrected.trail[-1]
    assert not corrected.people[actor].recollections and not corrected.people[actor].record
    visible = {e.number for e in restored.history(line, viewer=actor)}
    assert {account.reply, change.corrected} <= visible
    assert not {change.checked, entry, task.decision}.intersection(visible)
    rev, news = db.run(line, Command(kind="say", target=other, text="How has work gone?"))
    reply = news.trail[-1]
    new_skills = {skill for skill, practice in p.practice.items() if practice.first > departed.serial}
    [learned] = [skill for skill in new_skills if f"{skill} work" in reply]
    shifts = p.practice[learned]
    assert shifts.count and shifts.hours > 0 and shifts.settings[0].start.at > departed.at
    assert learned not in before.practice and "coins" not in reply
    assert p.work in reply
    goal = p.development.active("mastery")
    assert ("get better" in reply) == bool(goal and goal.subject == learned)
    actions: dict[int, Event] = {}

    def collect(events: list[Event]) -> None:
        actions.update((e.number, e) for e in events if e.actor == other and e.at < date)

    assert db.replay(line, observe_events=collect) == rev
    performance = actions[shifts.first]
    receipt = next(
        e.resolution
        for e in actions.values()
        if e.resolution and performance.number in e.resolution.results
    )
    assert receipt.completed and performance.skill == learned and receipt.elapsed > 0
    decision = actions[receipt.decision]
    assert decision.choice.removeprefix("own ") == learned and len(decision.changes) > 1
    assert decision.number > departed.serial and performance.changes["hours"] < 0
    assert (
        db.replay("left") == sibling
        and not db.load("left")[1].people[other].recollections[actor].corrected
    )
    assert not db.load("home")[1].people[other].episodes


def test_only_the_writer_can_take_up_their_private_notebook(tmp_path: Path) -> None:
    w = opening()
    n, k, b = "Nell", "Bess", "Iona"
    complete_activity(w, n, "pledge", "coins", k, 2)
    db = Ledger(tmp_path)
    db.start("place", w)
    rev, original = db.run("place", Command(kind="advance", until=14 * H + 60))
    [entry] = original.people[k].record.values()
    assert entry.copy_of and entry.copy_of.kind == "agreement"
    for x in (n, k, b):
        branch, view = db.enter("place", x, x, rev=rev)
        assert (entry.body() in play.notebook(view)["Memories"]) == (x == k)
        assert bool(view.people[x].episodes.get(n)) == (x == k)
        assert (entry.body() in play.inquiry(view, "remember")) == (x == k)
        assert db.replay(x) == branch
    assert not db.load("place")[1].player and db.replay("place") == rev


def test_an_accepted_obligation_can_also_be_recalled_without_a_prompt_about_it() -> None:
    """Isolate late recall of a different kind of encounter without simulating its intervening season."""
    w = opening()
    n, k = "Nell", "Bess"
    play.enter(w, n, "")
    play.step(w, Command(kind="action", text="pledge 2 coins Bess"), decisions.disabled)
    while w.at < 14 * H + 60:
        play.step(w, Command(kind="wait", until=14 * H + 60), decisions.disabled)
    p = w.people[k]
    [note] = p.record.values()
    assert note.copy_of and note.copy_of.kind == "agreement"
    w.at = 101 * DAY
    play.step(w, Command(kind="say", target=k, text="Good morning."), decisions.disabled)
    account = p.recollections[n]
    assert account.episode == note.copy_of and account.uncertain and not account.association
    assert "can't place the day" in w.trail[-1]
    clock.advance(w, w.at + 120)
    assert (
        account.checked and account.corrected and "agreement" in w.trail[-1] and "day 1." in w.trail[-1]
    )
    w.check()


def test_a_title_alone_is_not_enough_to_report_new_work() -> None:
    w = opening()
    n, k = "Ada", "Bess"
    complete_activity(w, n, "give", "food", k)
    p = w.people[k]
    basic = decisions.work_story(p, n)
    complete_activity(w, k, "work", "gather")
    assert "gather work" in decisions.work_story(p, n)
    assert decisions.work_story(p, "Nell") == basic
    p.protected.append("gather")
    assert decisions.work_story(p, n) == basic
