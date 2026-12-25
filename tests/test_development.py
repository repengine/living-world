"""Actual execution, recall, and reconsideration across ordinary and missed opportunities."""

from pathlib import Path

import pytest
from operations import complete_activity, resident_baker

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts, development
from living_world.domain.intentions import Ambition
from living_world.domain.state import DAY, Command, Event, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import (
    ambitions,
    clock,
    exchange,
    livelihoods,
    payroll,
    play,
    relationships,
)
from living_world.simulation.decisions import MODEL, Question, Reply, disabled, personal


def test_concurrent_intentions_require_the_right_outcomes_on_replay(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("supplied", opening())
    _, shared = db.run("supplied", Command(kind="advance", until=5 * DAY))
    n = "Ruan"
    worker = shared.people[n]
    first = worker.development.aims["independence"]
    assert first.stage == "active" and len(first.receipts) == 1 and first.subject == "fish"
    # Compare the natural history with an otherwise identical opening stock
    # that covers demand, even after earlier workers take ingredients.
    reserve = shared.model_copy(deep=True)
    accounts.endow(reserve, worker.town + " market", 0, {"fish": 70})
    db.start("reserve", reserve)
    _, stocked = db.run("reserve", Command(kind="advance", until=6 * DAY))
    covered = next(e for e in stocked.events if e.actor == n and e.kind == "work decision")
    assert covered.choice == "own fish" and "fish" not in covered.changes
    assert (
        covered.comparison
        and covered.comparison.options["fish"].excluded == "No regular shift in fish is requested now."
    )
    assert "propose paid fish" in covered.changes and db.replay("reserve") == 1
    _, supplied = db.run("supplied", Command(kind="advance", until=6 * DAY))
    ordinary = next(e for e in supplied.events if e.actor == n and e.kind == "work decision")
    assert ordinary.choice == "own fish" and "fish" in ordinary.changes
    assert ordinary.comparison and ordinary.comparison.options["fish"].score is not None
    assert db.replay("supplied") == 2
    # Make the same two shifts available in both branches. Only living
    # money differs between the two choices under this demand.
    shop = worker.town + " market"
    accounts.transfer(shared, shop, "outside", "fish", shared.economy.stock[shop]["fish"])
    db.start("control", shared)
    _, second = db.run("control", Command(kind="advance", until=6 * DAY))
    accounts.transfer(shared, n, "outside", "coins", worker.coins)
    db.start("first", shared)
    _, control = db.run("control", Command(kind="advance", until=8 * DAY))
    finished = next(a for a in control.people[n].development.former if a.interest == "independence")
    assert finished.stage == "fulfilled" and finished.receipts[:1] == first.receipts
    assert len(finished.receipts) == 2 and finished.proof == finished.receipts[-1]
    assert any(
        e.actor == n and e.kind == "work" and e.number == finished.proof and e.beneficiary == n
        for e in db.history("control", limit=control.serial)
    )
    assert Ledger(tmp_path).replay("control") == 2
    # Stop immediately after the paid shift. A later personal choice should
    # be able to finish the ambition as soon as the cash constraint eases.
    _, midway = db.run("first", Command(kind="advance", until=6 * DAY))
    for history, choice in ((second, "own fish"), (midway, "fish")):
        review = next(
            e for e in history.events if e.actor == n and e.kind == "work decision" and e.at >= 5 * DAY
        )
        assert {"fish", "own fish"} <= review.changes.keys()
        assert review.choice == choice
    assert midway.people[n].development.aims["independence"].receipts == first.receipts
    assert any(
        e.actor == n
        and e.kind == "work"
        and e.beneficiary == "Greyhaven market"
        and e.skill == "fish"
        and e.number not in first.receipts
        for e in midway.events
    )
    assert midway.people[n].coins > shared.people[n].coins
    _, employed = db.run("first", Command(kind="advance", until=8 * DAY))
    assert employed.people[n].development.aims["independence"].receipts == first.receipts
    assert (
        sum(
            e.actor == n and e.kind == "work" and e.beneficiary == shop and e.skill == "fish"
            for e in employed.events
        )
        == 2
    )
    _, recovered = db.run("first", Command(kind="advance", until=10 * DAY))
    done = next(a for a in recovered.people[n].development.former if a.interest == "independence")
    assert done.stage == "fulfilled" and done.receipts[:1] == first.receipts
    assert any(
        e.number == done.proof and e.kind == "work" and e.beneficiary == n and e.skill == "fish"
        for e in recovered.events
    )
    _, w = db.run("first", Command(kind="advance", until=14 * DAY))

    def get(n: str, interest: str) -> development.Ambition:
        return next(a for a in w.people[n].development.former if a.interest == interest)

    events = {e.number: e for e in db.history("first", limit=w.serial)}
    # The same goal with a different beneficiary. Work for the market and
    # personal work both practice the skill. Only personal work pays into
    # independence. Require an unfinished as well as a completed example.
    for n, skill, count, snapshot in (
        ("Ruan", "fish", 1, midway),
        ("Sol", "graze", 2, w),
        ("Ruan", "fish", 2, w),
    ):
        d = snapshot.people[n].development
        personal_work = d.aims["independence"] if count == 1 else get(n, "independence")
        ongoing = d.aims["mastery"]
        assert (
            personal_work.origin == ongoing.origin and ongoing.subject == personal_work.subject == skill
        )
        assert not ongoing.proof
        if n == "Ruan" and count == 2:
            assert ongoing.stage == "deferred" and ongoing.reconsidered > personal_work.end
            priority = recovered.people[n].development.aims["savings"]
            change = events[ongoing.reconsidered]
            assert change.kind == "personal review" and change.choice == priority.wish
            assert change.changes[priority.wish] > change.changes[ongoing.wish]
            assert ongoing.origin in change.causes and not change.audience
        else:
            assert ongoing.stage == "active"
        assignments = [
            e
            for e in events.values()
            if personal_work.origin < e.number <= snapshot.serial
            and e.actor == n
            and e.skill == skill
            and e.kind == "work"
            and e.changes["hours"] < 0
        ]
        assert any(e.beneficiary == "Greyhaven market" for e in assignments)
        assert personal_work.receipts == [e.number for e in assignments if e.beneficiary == n]
        assert len(personal_work.receipts) == count and personal_work.target == 2
        if count == 1:
            assert personal_work.stage == "active" and not personal_work.proof and not personal_work.end
        else:
            assert (
                personal_work.stage == "fulfilled" and personal_work.proof == personal_work.receipts[-1]
            )
            assert all(i in events[personal_work.end].causes for i in personal_work.receipts)
    assert (
        get("Ruan", "independence").receipts[:1]
        == midway.people["Ruan"].development.aims["independence"].receipts
    )
    personal_work = get("Sol", "independence")
    payment = get("Ewan", "solvency")
    assert payment.subject == "Mira" and payment.progress == payment.target == 15
    assert all(events[i].kind == "repayment" and "Mira" in events[i].audience for i in payment.receipts)
    assert not w.people["Ewan"].debts.get("Mira")
    assert not any(
        events[a.end].audience or events[a.origin].audience for a in (payment, personal_work)
    )
    assert Ledger(tmp_path).replay("first") == 4
    personal_work.proof = personal_work.origin
    with pytest.raises(Invalid, match="material result"):
        w.check()


@pytest.mark.parametrize(("central", "learner", "days"), [(True, "Alys", 7), (False, "Tove", 9)])
def test_failed_method_can_still_teach_when_it_actually_improves_the_skill(
    central: bool, learner: str, days: int
) -> None:
    w = resident_baker(central, learner)
    clock.advance(w, days * DAY)
    p = w.people[learner]
    aim = next(a for a in p.development.former if a.interest == "mastery")
    bought = next(
        e
        for e in w.events
        if e.kind == "purchase" and e.actor == p.name and e.changes.get("flour") == 1
    )
    trial = next(e for e in w.events if e.kind == "trial" and e.actor == p.name)
    decision = next(
        e for e in w.events if e.kind == "decision" and e.actor == learner and bought.number in e.causes
    )
    assert decision.choice == "try improving " + aim.subject
    assert bought.at <= decision.at < trial.at and bought.at // DAY == decision.at // DAY
    assert trial.resolution and trial.resolution.decision == decision.number
    learned = w.events[aim.proof - 1]
    assert aim.origin < bought.number < trial.number < aim.proof < aim.end
    assert trial.check and trial.check.result == "cost" and trial.changes["flour"] == -1
    assert aim.attempt_sources == [trial.number] and aim.receipts == [learned.number]
    assert trial.number in learned.causes and learned.kind == "learned"
    assert learned.skill == aim.subject == "bake" and learned.changes["proficiency"] == aim.target
    assert aim.subject not in w.economy.methods.get(p.name, [])
    assert not p.inventory["flour"]
    w.check()


def test_same_opportunity_different_private_judgment_and_priorities() -> None:
    w = opening()
    w.at = 7 * DAY
    n = "Ruan"
    w.local, w.model = True, MODEL
    p = w.people[n]
    assert p.development.faculties.memory == 59 and "command" in p.development.values
    calls: list[Question] = []

    def keep(q: Question) -> Reply:
        calls.append(q)
        assert q.actor == n and len(q.options) == 3
        assert any("command" in x for x in q.facts)
        assert any("lack cloth" in x and "price" in x for x in q.facts)
        assert any("fish here" in x for x in q.facts)
        assert not any(x in q.prompt() for x in p.protected)
        return Reply(choice=1 + q.options.index(ambitions.QUIET))

    other = w.model_copy(deep=True)
    ambitions.assess(w, n, keep)
    d = p.development
    assert not d.aims and d.settled_since == 7
    w.at += 60 * DAY
    ambitions.assess(w, n, keep)
    assert len(calls) == 1 and d.settled_since == 7
    ambitions.assess(other, n, lambda q: Reply(choice=1))
    q = other.people[n]
    assert set(q.development.aims) == {"mastery", "independence"}
    assert not d.priority and q.development.priority == "independence"
    assert "own fish" in livelihoods.alternatives(other, n, [], livelihoods.forecast(other, q.town))
    assert "own fish" not in livelihoods.alternatives(w, n, [], livelihoods.forecast(w, p.town))
    assert any("own account" in x for x in personal(other, n))
    assert not any("own account" in x for x in personal(other, n, observed=True))
    other.check()


def test_hardship_interrupts_private_plans_without_completing_them() -> None:
    w = opening()
    n = "Ruan"
    p = w.people[n]
    w.at = 7 * DAY
    ambitions.assess(w, n, disabled)
    d = p.development
    origins = {k: a.origin for k, a in d.aims.items()}
    p.thirst = 2
    w.at += DAY
    ambitions.assess(w, n, disabled)
    assert d.choice == ambitions.URGENT and not d.active("mastery")
    assert len(d.aims) == 2 and all(a.stage == "deferred" for a in d.aims.values())
    p.thirst = 0
    w.at += DAY
    ambitions.assess(w, n, disabled)
    assert {k: a.origin for k, a in d.aims.items()} == origins and d.active("mastery")
    fake = w.emit(n, "written", "I got better at fishing.")
    with pytest.raises(Invalid, match="new skill"):
        development.progress(w, n, "mastery", "fish", fake, 4, "An unsupported claim.")
    with pytest.raises(Invalid, match="performance"):
        development.end(w, p, d.aims["mastery"], "I say so", proof=fake)
    assert not d.former
    play.enter(w, n, "")
    before = d.model_dump()
    w.at += 90 * DAY
    ambitions.assess(w, n, disabled)
    assert d.model_dump() == before
    w.check()


def test_specific_creditor_partial_repayment_and_cancellation() -> None:
    w = opening()
    p = w.people["Ewan"]
    w.at = 7 * DAY
    ambitions.assess(w, p.name, disabled)
    a = p.development.aims["solvency"]
    exchange.repayment(w, p.name, "Mira", 5)
    assert a.progress == 5 and not a.proof and not a.end
    submitted = w.emit(p.name, "written", "I will pay the balance tomorrow.")
    with pytest.raises(Invalid, match="Only repayment"):
        development.progress(w, p.name, "solvency", "Mira", submitted, 10, "Paid.")
    exchange.repayment(w, p.name, "Mira", 10)
    assert len(a.receipts) == 2 and a.proof == max(a.receipts) and a.stage == "fulfilled"
    assert p.development.former == [a]
    w.check()


def test_personal_interpretation_respects_temperament_spaced_experience_and_recovery() -> None:
    w = opening()
    p, q = w.people["Alys"], w.people["Ruan"]
    p.traits.update(pride=95, risk=10)
    q.traits.update(pride=10, risk=95)
    originals = [dict(x.traits) for x in (p, q)]
    k = "Hale"
    issue = "relationship with Hale"
    for _ in range(3):
        e = w.emit(k, "harm", "Hale hurt both of them.", audience=[k, p.name, q.name])
        for person in (p, q):
            relationships.react(w, person.name, k, "harm", e)
    assert (
        p.development.outlook[issue].feeling == "angry"
        and q.development.outlook[issue].feeling == "wary"
    )
    assert not p.development.outlook[issue].confidence
    for day in (1, 2):
        w.at = day * DAY
        e = w.emit(k, "harm", "More harm", audience=[p.name, k])
        relationships.react(w, p.name, k, "harm", e)
    w.at = 45 * DAY
    assert not p.development.feeling(w.day)
    assert p.development.inclination(issue, w.day) < 0 and not q.development.inclination(issue, w.day)
    # Pride and remembered harm can close the door to unsolicited gifts.
    # Performance of an existing obligation is still possible.
    w.people[k].debts[p.name] = 3
    negative = p.development.outlook[issue].model_copy(deep=True)
    clock.begin(w, Task(actor=k, verb="aid", item="food", target=p.name))
    assert w.events[-1].kind == "declined" and not w.tasks
    assert p.development.outlook[issue] == negative
    before = p.coins
    for payment in range(1, 4):
        w.at += 8 * DAY
        clock.begin(w, Task(actor=k, verb="repay", units=1, target=p.name))
        clock.advance(w, w.tasks[k].due)
        assert p.coins == before + payment and w.events[-1].kind == "repayment"
    assert p.name not in w.people[k].debts
    assert p.development.outlook[issue].confidence == 0
    assert p.development.inclination(issue, w.day) > 0
    assert [p.traits, q.traits] == originals
    w.check()


def test_unpaid_work_changes_expectations_and_an_actual_choice() -> None:
    w = opening()
    n = "Bess"
    p = w.people[n]
    market = p.town + " market"
    accounts.transfer(w, market, p.town, "coins", w.economy.cash[market])
    for day in range(3):
        w.at = day * DAY
        p.labor = 8
        clock.begin(w, Task(actor=n, verb="work", item="build"))
        clock.advance(w, w.tasks[n].due)
    d = p.development
    assert d.inclination("pay from " + market, w.day) <= -6 and p.arrears >= 12
    ambitions.assess(w, n, disabled)
    assert d.active("independence")
    scores = livelihoods.alternatives(w, n, [], livelihoods.forecast(w, p.town))
    assert "own gather" in scores
    assert any("trouble getting paid" in reason for _, reason in scores.values())
    prior = d.aims["independence"]
    p.traits["independence"] = 55
    accounts.transfer(w, p.town, market, "coins", p.arrears)
    payroll.pay_old_claims(w)
    assert not p.arrears
    w.at += DAY
    ambitions.assess(w, n, disabled)
    assert prior.stage == "abandoned" and not prior.proof
    w.check()


def test_reply_or_actual_visit_needed_for_social_aim() -> None:
    w = opening()
    p = w.people["Alys"]
    k = "Ruan"
    b = bond(p, k)
    b.affection, b.trust = 80, 65
    w.at = 40 * DAY
    ambitions.assess(w, p.name, disabled)
    a = p.development.aims["companionship"]
    ambitions.contact(w, p.name, submit=clock.begin)
    task = w.tasks[p.name]
    assert task.verb == "visit" and task.due == w.at + 120
    clock.advance(w, task.due)
    assert a.attempts == 1 and not a.end
    complete_activity(w, k, "decline", "", p.name, 1)
    assert not a.proof
    w.at = 180 * DAY
    ambitions.contact(w, p.name, submit=clock.begin)
    clock.advance(w, w.tasks[p.name].due)
    complete_activity(w, k, "accept", "", p.name, 1)
    assert p.development.aims["companionship"].stage == "active" and not a.proof
    assert w.tasks[k].due == w.tasks[p.name].due == w.at + H // 2
    clock.advance(w, w.tasks[k].due)
    assert a.stage == "fulfilled" and w.events[a.proof - 1].kind == "visit"
    w.check()


def test_personal_history_tracks_learning_and_continuation_over_seasons() -> None:
    w = opening()
    clock.advance(w, 28 * DAY)
    # The earlier first-week control took up an idea before day eight.
    # Account for teaching in the opening as well as later in the year.
    early = w.people["Giles"].development
    early_change = next(a for a in early.former if a.interest == "mastery" and a.proof)
    assert early_change.started < 8 and early_change.end_day < 28
    assert any(
        e.kind == "lesson" and e.counterparty == "Giles" and e.skill == early_change.subject
        for e in w.events
    )
    settled = {
        n: p.development.settled_since
        for n, p in w.people.items()
        if p.development.settled_since in range(8)
    }
    # Enroll the entire cohort before observing outcomes. The first skill
    # someone wanted to learn may already have been mastered by day 28.
    cohort = {
        n: (a.origin, a.subject, a.target)
        for n, p in w.people.items()
        if (a := p.development.aims.get("mastery"))
    }
    assert len({goal[1] for goal in cohort.values()}) >= 2
    adverse = World.model_validate_json(w.model_dump_json())
    # Vary the other residents' regard, leaving her goals and ability alone.
    learner = "Nell"
    for name, teacher in adverse.people.items():
        if name != learner and teacher.town == adverse.people[learner].town:
            teacher.reputation[learner] = -90
    clock.advance(adverse, 123 * DAY)
    adverse.check()
    origin, subject, target = cohort[learner]
    abandoned = next(
        a
        for a in adverse.people[learner].development.former
        if a.origin == origin and a.interest == "mastery"
    )
    assert abandoned.stage == "abandoned" and not abandoned.proof and abandoned.progress < target
    assert abandoned.end_day - abandoned.started >= 91
    closed = adverse.current_event(abandoned.end)
    assert closed and origin in closed.causes and abandoned.review_event in closed.causes
    assert abandoned.transitions[-1].reason in closed.text
    requests = {
        e.number
        for e in adverse.events
        if e.actor == learner
        and e.kind == "instruction request"
        and e.skill == subject
        and e.at > 28 * DAY
    }
    assert any(
        e.kind == "declined" and e.counterparty == learner and requests.intersection(e.causes)
        for e in adverse.events
    )
    history = {e.number: e for e in w.events}
    for day in [91, 182, 273]:
        w = World.model_validate_json(w.model_dump_json())
        clock.advance(w, day * DAY)
        history.update({e.number: e for e in w.events})
        w.check()
    learned = next(
        a
        for a in w.people[learner].development.former
        if a.origin == origin and a.interest == "mastery"
    )
    assert learned.stage == "fulfilled" and learned.proof
    assert any(
        history[c].kind == "lesson" and history[c].counterparty == learner
        for c in history[learned.proof].causes
    )
    classify_learning(w, cohort, history)
    trace_continuity(w, settled, history)
    assert not any(e.audience for e in history.values() if e.kind == "personal review")


def persevered(n: str, aim: Ambition, history: dict[int, Event]) -> bool:
    """An intention that remains open could have been forgotten. Require new work."""
    setback: Event | None = None
    for source in aim.attempt_sources:
        trial = history[source]
        assert trial.actor == n and trial.kind == "trial" and trial.skill == aim.subject and trial.check
        if setback and trial.at - setback.at >= 91 * DAY:
            receipt = trial.resolution
            assert receipt and receipt.completed and receipt.elapsed == 3 * H
            later = history[receipt.decision]
            assert (
                later.actor == n and later.comparison and setback.number < later.number < trial.number
            )
            step = later.comparison.options[later.choice]
            assert step.method == aim.subject and step.action == "experiment"
            assert step.stake and all(
                trial.changes[item] == -qty for item, qty in step.stake.materials.items()
            )
            return True
        if trial.check.result == "setback" and not setback:
            setback = trial
    return False


def classify_learning(
    w: World, cohort: dict[str, tuple[int, str, int]], history: dict[int, Event]
) -> None:
    abandoned = set()
    persistent = set()
    gains: set[str] = set()
    ongoing: set[str] = set()
    for n, (origin, subject, target) in cohort.items():
        d = w.people[n].development
        assert history[origin].kind == "personal review" and history[origin].actor == n
        if (active := d.aims.get("mastery")) and active.origin == origin:
            assert (active.subject, active.target) == (subject, target) and not active.proof
            if persevered(n, active, history):
                persistent.add(n)
            ongoing.add(n)
            continue
        retired = next(a for a in d.former if a.interest == "mastery" and a.origin == origin)
        assert origin in history[retired.end].causes and retired.end_day >= 28
        if persevered(n, retired, history):
            persistent.add(n)
        if retired.stage == "abandoned":
            assert retired.transitions[-1].reason in history[retired.end].text
            assert retired.review_event in history[retired.end].causes
            assert retired.end_day - retired.started >= 91
            abandoned.add(n)
            assert not retired.proof and retired.progress < target
            continue
        assert retired.stage == "fulfilled" and retired.proof and retired.end_day > retired.started
        proof = history[retired.proof]
        assert proof.kind == "learned" and proof.actor == n and proof.skill == subject
        assert proof.changes["proficiency"] >= target and origin < proof.number < retired.end
        assert proof.number in history[retired.end].causes
        assert any(history[k].skill == subject and n in history[k].audience for k in proof.causes)
        gains.add(subject)
    assert len(gains) >= 2 and ongoing and len(persistent) >= 2
    assert not abandoned.intersection(ongoing)
    # Instruction in another skill did not replace the occupation.
    lessons = [e for e in history.values() if e.kind == "lesson" and e.counterparty == "Kit"]
    assert lessons and any(e.skill != "fish" for e in lessons)
    assert w.people["Kit"].work == "deckhand"


def trace_continuity(w: World, settled: dict[str, int], history: dict[int, Event]) -> None:
    # Test sustained continuity across the whole initial cohort, and independently
    # reconstruct every break from the choices rather than trusting a cached count.
    uninterrupted = set()
    for n, since in settled.items():
        p = w.people[n]
        reviews = [e for e in history.values() if e.actor == n and e.kind == "personal review"]
        expected = -1
        for e in reviews:
            comparison = e.comparison
            assert comparison and e.choice == comparison.choice and not e.audience
            if comparison.urgent or comparison.choice != comparison.routine:
                expected = -1
            elif expected < 0:
                expected = e.at // DAY
        assert p.development.settled_since == expected
        if expected == since and p.practice:
            uninterrupted.add(n)
    assert len(uninterrupted) >= 2
    assert any(w.people[n].development.choice == ambitions.QUIET for n in uninterrupted)
    # Compare everyone in the opening group, including those who chose
    # something else and later settled with a skill they actively sought.
    resettled = set()
    for n, since in settled.items():
        p = w.people[n]
        d = p.development
        if d.settled_since <= since or not p.practice:
            continue
        for a in d.former:
            if (
                a.interest != "mastery"
                or a.started <= 28
                or not a.proof
                or a.end_day >= d.settled_since
            ):
                continue
            decision = history[a.origin]
            review = decision.comparison
            if not review or review.choice != a.wish:
                continue
            assert review.outcome == "chose an alternative" and review.routine in review.scores
            proof = history[a.proof]
            assert proof.actor == n and proof.skill == a.subject and proof.kind == "learned"
            assert proof.number in history[a.end].causes and a.origin < a.proof < a.end
            assert any(
                e.actor == n
                and e.kind == "personal review"
                and e.at // DAY == d.settled_since
                and e.comparison
                and e.choice == e.comparison.routine
                for e in history.values()
            )
            resettled.add(n)
    assert len(resettled) >= 2 and resettled.isdisjoint(uninterrupted)
