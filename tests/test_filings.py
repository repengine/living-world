"""The public record distinguishes assent, time spent, delivery and its consequences."""

import pytest

from living_world.domain import accounts
from living_world.domain.state import DAY, H, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import activities, appeals, clock, mandates, politics, shifts


def docket(w: World, actor: str = "Alys", subject: str = "levy") -> int:
    """Leave this hearing ten minutes from its deadline, before the first shift."""
    politics.petition(w, actor, subject, "")
    hearing = w.civic.hearings[-1]
    hearing.due = w.at + 600
    return politics.closing(hearing)


@pytest.mark.parametrize(
    "subject, sponsor, voter", [("levy", "Alys", "Ruan"), ("relief", "Cato", "Jon")]
)
def test_a_recorded_vote_requires_a_delivered_statement(subject: str, sponsor: str, voter: str) -> None:
    w = opening()
    closing = docket(w, sponsor, subject)
    bond(w.people[voter], sponsor).trust = 12
    busy = w.model_copy(deep=True)
    clock.begin(busy, Task(actor=voter, verb="audit"))
    remote = w.model_copy(deep=True)
    remote.people[voter].site = "Inn"
    for z in (busy, remote):
        clock.advance(z, 600)
        ballot = next(x for x in z.events if x.kind == "ballot")
        assert voter not in ballot.changes and not z.counters.get("testimony")
        assert z.civic.rate["Greyhaven"] == 6 and z.people[sponsor].coins == w.people[sponsor].coins
    coins = w.people[sponsor].coins
    clock.advance(w, closing)
    t = w.tasks[voter]
    assert t.due == 600 and t.verb == "support" and t.agreement == w.civic.hearings[0].source
    assert w.civic.hearings[0].support == [sponsor]
    assert next(e for e in w.events if e.number == t.decision).choice == "support"
    again = World.model_validate_json(w.model_dump_json())
    for z in (w, again):
        clock.advance(z, 600)
        vote = next(e for e in z.events if e.kind == "testimony" and e.actor == voter)
        assert vote.resolution and vote.resolution.elapsed == 120
        assert vote.number in next(e for e in z.events if e.kind == "ballot").causes
        if subject == "levy":
            assert z.civic.rate["Greyhaven"] == 5
        else:
            assert z.people[sponsor].coins == coins + 12
        z.check()
    assert again.model_dump_json() == w.model_dump_json()


def test_absence_refusal_abstention_and_interrupted_testimony_are_distinct() -> None:
    w = opening()
    w.people["Jon"].away = True
    closing = docket(w)
    w.people["Jon"].away = False
    bond(w.people["Jon"], "Alys").trust = 15
    bond(w.people["Mira"], "Alys").resentment = 12
    bond(w.people["Vera"], "Alys").trust = 3
    bond(w.people["Bess"], "Alys").trust = 9
    clock.advance(w, closing + 1)
    choices = {e.actor: e.choice for e in w.events if e.kind == "testimony decision"}
    assert "Jon" not in choices and choices["Vera"] == "abstain" and choices["Mira"] == "oppose"
    activities.stop(w, "Bess", suspend=True)
    clock.advance(w, w.at + 1)
    with pytest.raises(Invalid, match="no time"):
        activities.resume(w, "Bess")
    with pytest.raises(Invalid, match="no time"):
        clock.begin(w, Task(actor="Ruan", verb="support", target="Alys"))
    clock.advance(w, 600)
    ballot = next(e for e in w.events if e.kind == "ballot")
    assert ballot.changes == {"Alys": 1, "Mira": -1}
    docket(w)
    with pytest.raises(Invalid, match="new vote"):
        activities.resume(w, "Bess")
    w.check()


def test_meeting_people_seeing_books_and_holding_office() -> None:
    w = opening()
    w.people["Ada"].site = "Hall"
    with pytest.raises(Invalid, match="out of reach"):
        clock.begin(w, Task(actor="Ruan", verb="steal", target="Ada", item="food"))
    with pytest.raises(Invalid, match="council"):
        clock.begin(w, Task(actor="Ada", verb="divert"))
    clock.begin(w, Task(actor="Ruan", verb="audit"))
    with pytest.raises(Invalid, match="workspace"):
        clock.begin(w, Task(actor="Vera", verb="audit"))
    w.people["Ada"].site = "Square"
    clock.begin(w, Task(actor="Vera", verb="steal", item="food", target="Ada"))
    moved = w.model_copy(deep=True)
    moved.people["Ada"].site = "Hall"
    clock.advance(moved, 120)
    assert not moved.counters.get("theft") and not moved.streams.get("theft:Vera")
    clock.advance(w, 120)
    event = next(e for e in w.events if e.kind == "theft")
    assert event.check and event.check.dice and event.check.input["cursor"] == 0
    assert event.check.seed == w.seed and event.changes == {"food": 1}
    assert ("Ada" in event.audience) == (event.check.result == "setback")
    assert bool(event.for_viewer("Ada")) == (event.check.result != "success")
    w.check()


def test_delivery_requires_an_explanation_that_could_be_heard() -> None:
    w = opening()
    bond(w.people["Mira"], "Ruan").trust = 50
    appeals.open_request(w, "Ruan", "food", 1, "Mira", submit=clock.begin)
    accounts.consume(w, "Mira", "food", w.people["Mira"].inventory["food"])
    clock.advance(w, 17 * H)
    assert w.tasks["Mira"].verb == "explain"
    assert not w.appeals["Ruan"].blocked
    interrupted = w.model_copy(deep=True)
    activities.stop(interrupted, "Mira")
    clock.advance(interrupted, 18 * H)
    assert not interrupted.appeals and interrupted.counters["unkept word"]
    clock.advance(w, 18 * H)
    seen = next(e for e in w.events if e.kind == "explanation")
    assert seen.resolution and seen.resolution.elapsed == 900
    assert w.appeals["Ruan"].revised and seen.number in w.appeals["Ruan"].causes
    w.check()


def test_restitution_uses_current_title_exact_survey_and_personal_evidence() -> None:
    from living_world.domain.state import Survey

    w = opening()
    c = w.civic
    plot = next(k for k, field in w.economy.fields.items() if field.town == "Greyhaven")
    owner = w.economy.fields[plot].owner
    prior = "Ruan" if owner != "Ruan" else "Bess"
    c.surveys["orchard"] = Survey(parcel=plot, prior=prior, recorded=owner)
    c.records["orchard"] = f"Recorded title from {prior} to {owner} was in error."
    c.custody["orchard"] = "Mira"
    for actor in (prior, "Alys"):
        clock.begin(w, Task(actor=actor, verb="inspect", item="orchard"))
        clock.advance(w, w.at + 900)
    for mode in ("owner", "third party", "stale", "transferred"):
        z = w.model_copy(deep=True)
        actor = "Alys" if mode == "third party" else prior
        clock.begin(z, Task(actor=actor, verb="petition", item="orchard"))
        clock.advance(z, z.at + 300)
        if mode == "stale":
            z.civic.records["orchard"] += " Review is outstanding."
        if mode == "transferred":
            z.economy.fields[plot].owner = "Mira"
        case = z.civic.hearings[0]
        case.due = z.at + 600
        clock.advance(z, case.due)
        assert bool(z.civic.surveys["orchard"].settled) == (mode == "owner")
        assert z.economy.fields[plot].owner == (
            {"owner": prior, "transferred": "Mira"}.get(mode, owner)
        )
        z.check()


@pytest.mark.parametrize("n,skill,label", [("Ewan", "fish", "lease"), ("Ari", "till", "orchards")])
def test_a_share_is_earned_only_by_qualifying_work_once_per_period(
    n: str, skill: str, label: str
) -> None:
    from living_world.domain.state import Concession
    from living_world.simulation import production

    w = opening()
    p = w.people[n]
    if label != "lease":
        w.civic.concessions[label] = Concession(
            town=p.town, name="Orchards", skill=skill, share=3, period=4
        )
        w.civic.custody[label] = n
        w.civic.records[label] = "Worker's allotment."
    grant = w.civic.concessions[label]
    sample = production.plan(w, n, skill, p.town + " market")
    assert sample and shifts.offer(w, sample)
    sample.wage += 1
    with pytest.raises(Invalid, match="compensation"):
        clock.begin(w, Task(actor=n, verb="work", item=skill, batch=sample, routine=True))
    assert not w.economy.occupied
    usual = mandates.wage(w, n, skill)[1]
    clock.begin(w, Task(actor=n, verb="work", item=skill))
    shift = w.tasks[n]
    assert shift.batch and shift.batch.wage == usual + grant.share and grant.last_period == -1
    clock.advance(w, shift.due - 1)
    paused = w.model_copy(deep=True)
    activities.stop(paused, n)
    assert not paused.civic.concessions[label].performance and not paused.counters.get("share")
    assert not grant.performance
    clock.advance(w, w.at + 1)
    assert grant.last_period == 0 and w.economy.wages[n] == usual + grant.share
    earning = next(e for e in w.events if e.number == grant.performance)
    assert p.routine.outcome in earning.causes and earning.at == w.at
    # Inspect a prospective shift in the same and the next period, without additional output.
    for day in (1, grant.period):
        z = w.model_copy(deep=True)
        z.at = day * DAY
        z.people[n].labor = 8
        candidate = sample.model_copy()
        assert shifts.offer(z, candidate)
        assert candidate.premium == (grant.share if day == grant.period else 0)
        assert z.counters["share"] == 1
    w.check()


@pytest.mark.parametrize(
    ("actor", "verb", "item", "service"),
    [
        ("Ada", "tax", "", "council"),
        ("Ada", "reserve", "water", "council"),
        ("Mira", "reserve", "payroll", "market"),
        ("Mira", "reserve", "share", "market"),
        ("Alys", "donate", "", "market"),
    ],
)
def test_personal_authority_does_not_give_remote_access(
    actor: str, verb: str, item: str, service: str
) -> None:
    w = opening()
    town = w.people[actor].town
    w.services[town][service] = "Harbor"
    before = w.serial
    with pytest.raises(Invalid, match=service):
        clock.begin(w, Task(actor=actor, verb=verb, item=item))
    assert not w.tasks and w.serial == before
    w.people[actor].site = "Harbor"
    clock.begin(w, Task(actor=actor, verb=verb, item=item))
    if verb == "donate":
        assert w.tasks[actor].due == 60
        w.services[town][service] = "Square"
        clock.advance(w, 60)
        assert w.events[-1].kind == "blocked"
    else:
        assert w.at == 0 and w.events[-1].resolution and w.events[-1].resolution.completed
    w.check()


def test_a_payroll_can_expire_while_its_signer_is_across_town() -> None:
    from living_world.simulation import livelihoods

    w = opening()
    n = "Mira"
    town = w.people[n].town
    hiring = w.economy.hiring[town + " market"]
    hiring.expires = 0
    w.people[n].site = "Mill"
    livelihoods.workday(w, town, [], submit=clock.begin)
    assert not mandates.authority(w, town)
    w.services[town]["market"] = "Mill"
    livelihoods.workday(w, town, [], submit=clock.begin)
    renewed = mandates.authority(w, town)
    assert renewed and renewed.author == n and renewed.signed
    action = next(e for e in w.events if e.number == renewed.signed)
    assert (
        action.resolution and action.resolution.completed and action.resolution.operation == "reserve"
    )
    assert action.resolution.elapsed == 0 and action.resolution.participants == [n]
    assert any(e.number == action.resolution.attempt and e.kind == "attempt" for e in w.events)
    assert not w.tasks and w.at == 0


def test_delivery_must_still_fit_in_the_open_request_window() -> None:
    w = opening()
    appeals.open_request(w, "Alys", "coins", 1, "Ruan", submit=clock.begin)
    a = w.appeals["Alys"]
    a.due = 60
    task = Task(actor="Ruan", verb="answer", item="coins", target="Alys")
    initial = w.people["Ruan"].coins
    clock.begin(w, task)
    on_time = w.model_copy(deep=True)
    clock.advance(w, 30)
    activities.stop(w, "Ruan", suspend=True)
    clock.advance(w, 31)
    with pytest.raises(Invalid, match="no time"):
        activities.resume(w, "Ruan")
    assert w.people["Ruan"].coins == initial and not w.tasks
    clock.advance(on_time, 60)
    assert on_time.people["Ruan"].coins == initial - 1 and not on_time.appeals
    on_time.check()
