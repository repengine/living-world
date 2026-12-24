"""Recompute study observations from disposable journal frames and material balances."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from community_audit import panel, performance
from community_branches import ARMS, Opportunity, branch, export_register, register
from community_grain import scenario
from community_observations import Assistance, study
from community_trials import control, metrics
from operations import complete_activity

from living_world.application import answers
from living_world.application.journal import LOCAL_LIMIT, Ledger
from living_world.domain import accounts
from living_world.domain.inference import Unavailable
from living_world.domain.state import DAY, YEAR, Command, Event, H, Invalid, Task, World
from living_world.infrastructure.inference import STANDARD, InferenceRecord
from living_world.settings.coast import opening
from living_world.simulation import appeals, biography, clock, decisions, kin

NOW = "living_world.application.journal.time.monotonic"
ISSUE = Command(kind="action", text="buy 1 food")
ENABLE = Command(kind="order", text="authorize routines")
CASE = Opportunity(
    0, 0, "Greyhaven", "resident", "purchase", "access", 0, "Ada", "Mira", "buy 1 food", "buy 2 food"
)


def history(tmp_path: Path, w: World | None = None) -> Ledger:
    ledger = Ledger(tmp_path)
    ledger.start("base", w or opening())
    return ledger


@pytest.mark.parametrize("arm", ARMS)
def test_matches_registered_orders(tmp_path: Path, arm: str) -> None:
    a = history(tmp_path)
    row = branch(a, "base", "run", CASE, arm, 7, False)
    same = branch(a, "base", "run", CASE, arm, 7, True)
    assert same == row
    assert set(dictionary(row["observations"])) == {"immediate", "7"}
    assert bool(row["attempt"]) == (arm not in {"routine", "unentered"})
    assert row["outcome"] == ("executed" if row["attempt"] else "no intervention")
    if arm == "delayed":
        assert next(e.at for e in a.history("run", limit=10000) if e.number == row["attempt"]) == DAY
    with pytest.raises(Invalid):
        branch(a, "base", "run", CASE, arm, 7, False)


def dictionary(value: object) -> dict[str, object]:
    assert isinstance(value, dict)
    return value


@pytest.mark.parametrize(
    "extra",
    [
        [Command(kind="wait", until=H)],
        [Command(kind="action", text="buy 1 food", target="Mira")],
        [ISSUE, ISSUE],
        [ISSUE, Command(kind="inquiry", text="grain")],
        [Command(kind="action", text="buy 2 food")],
    ],
)
def test_reject_contaminated_study(tmp_path: Path, extra: list[Command]) -> None:
    a = history(tmp_path)
    a.enter("base", "run", "Ada")
    a.run("run", ENABLE)
    for cmd in extra:
        a.run("run", cmd)
    head = a.load("run")
    with pytest.raises(Invalid):
        branch(a, "base", "run", CASE, "timely", 7, True)
    assert a.load("run") == head


def test_pending_check_before_retry(tmp_path: Path) -> None:
    a = history(tmp_path)
    a.enter("base", "run", "Ada")
    rev, _ = a.run("run", ENABLE)
    with a.connect() as db:
        db.execute(
            "INSERT INTO pending VALUES('run',?,?,0)",
            (rev, Command(kind="action", text="buy 2 food").model_dump_json()),
        )
    with pytest.raises(Invalid, match="Pending"):
        branch(a, "base", "run", CASE, "timely", 0, True)
    assert a.load("run")[0] == rev and a.pending("run")
    row = branch(a, "base", "run", CASE, "different", 0, True)
    assert row["outcome"] == "executed"
    assert sum(e.kind == "purchase" for e in a.history("run")) == 1


def test_partial_fill_and_blocked(tmp_path: Path) -> None:
    w = opening()
    a = history(tmp_path, w)
    row = branch(a, "base", "partial", replace(CASE, timely="buy 999 food"), "timely", 0, False)
    assert row["outcome"] == "partial"
    row = branch(a, "base", "blocked", replace(CASE, timely="reserve grain"), "timely", 0, False)
    assert row["outcome"] == "blocked" and row["attempt"]
    with pytest.raises(Invalid, match="viewpoint"):
        branch(a, "base", "blocked", replace(CASE, resident="Mira"), "timely", 0, True)


def test_split_days_and_transfer_time(tmp_path: Path) -> None:
    w = opening()
    clock.travel(w, "Mira", "Alderwick")
    w.events.clear()
    a = history(tmp_path, w)
    a.fork("base", "split")
    a.run("base", Command(kind="advance", until=2 * DAY))
    events: list[Event] = []
    for t in [7 * H, DAY, 25 * H]:
        a.run("split", Command(kind="advance", until=t))
    split = dictionary(study(tmp_path, "split")["counts"])
    assert split["quiet days"] == 1
    a.run("split", Command(kind="advance", until=2 * DAY))
    a.replay("split", observe_day=lambda w, r: None, observe_events=events.extend)
    assert any(e.kind == "arrived" for e in events)
    assert [e.number for e in events] == sorted({e.number for e in events})
    assert study(tmp_path, "base")["counts"] == study(tmp_path, "split")["counts"]
    a.fork("base", "later", at=DAY)
    assert dictionary(study(tmp_path, "later")["counts"])["quiet days"] == 1
    a.fork("base", "empty", 1)
    assert not dictionary(study(tmp_path, "empty")["counts"])["quiet days"]


def test_request_and_delivery_have_one_transfer() -> None:
    w = opening()
    n, k = "Ada", "Mira"
    assert w.people[n].home != w.people[k].home
    for item in ("water", "food"):
        appeals.open_request(w, n, item, 1, k, submit=clock.begin)
        complete_activity(w, k, "answer", item, n, 1)
    w.people[k].home = w.people[n].home
    study_log = Assistance()
    study_log.events(w.events)
    assert study_log.counts["cross household"] == study_log.counts["request responses"] == 2
    assert study_log.counts["drinks"] == study_log.counts["portions"] == 1
    assert study_log.partners[k, n] == 2


def test_populations_and_thresholds() -> None:
    w = opening()
    w.people["Ada"].away = True
    clock.travel(w, "Mira", "Alderwick")
    assert metrics(w)["population"] == {"Greyhaven": 28, "Alderwick": 30}
    assert metrics(w)["away"] == metrics(w)["traveling"] == 1
    report = control((42, 2, True, "quick"))
    assert report["first_empty"] == {} and report["alive"] == 60


def test_mandates_and_delivery() -> None:
    for name in ("late", "early", "cancel", "wait"):
        row = scenario(name)
        freight_counts = dictionary(row["freight"])
        assert row["orders"] == int(name != "wait")
        sent, delivered, transit = freight_counts["sent"], freight_counts["received"], row["in_transit"]
        assert isinstance(sent, int) and isinstance(delivered, int) and isinstance(transit, int)
        assert sent == delivered + transit
        if name == "early":
            assert freight_counts["lapsed"] == 1
        if name == "cancel":
            assert freight_counts["cancelled"] == 1
            assert freight_counts["sent"] == freight_counts["received"] != 0


def ids(value: object) -> list[int]:
    assert isinstance(value, list) and all(isinstance(n, int) for n in value)
    return value


def test_effects_classified(tmp_path: Path) -> None:
    w = opening()
    f = w.economy.stock["Greyhaven market"]

    accounts.consume(w, "Greyhaven market", "grain", f["grain"] - 10)
    a = history(tmp_path, w)
    a.run("base", Command(kind="advance", until=5 * DAY))
    sample = panel(a, "base", 200)
    assert sample and all(r["choice"] and r["performance"] for r in sample)
    supply = next(r for r in sample if r["deliveries"] and r["performance"] == "declared")
    assert not supply["activities"] and not supply["participated"]
    declarations = supply["declarations"]
    assert isinstance(declarations, list)
    [signed] = declarations
    assert (
        signed["operation"] == "reserve"
        and signed["declaration"]
        and signed["completed"]
        and signed["participants"] == [supply["actor"]]
        and signed["elapsed"] == 0
        and signed["results"]
    )
    assert not set(signed["results"]).intersection(ids(supply["deliveries"]))
    dispatches = supply["other_activities"]
    # Here the same official also does the later work. The permission
    # did not perform any of those trips or pay for them in advance.
    assert isinstance(dispatches, list) and dispatches
    assert all(
        r["operation"] == "dispatch"
        and r["participants"] == [supply["actor"]]
        and r["attempt"] > signed["attempt"]
        and r["elapsed"] >= H
        and r["completed"]
        for r in dispatches
    )
    assert not set(ids(supply["results"])) & set(ids(supply["deliveries"]))
    choice = Event(
        number=1,
        at=0,
        actor="Mira",
        town="Greyhaven",
        kind="decision",
        text="",
        audience=[],
        choice="authorize",
    )
    stopped = choice.model_copy(update={"kind": "obstacle", "number": 2, "causes": [1]})
    assert performance(choice, [stopped]) == "blocked"
    assert performance(choice, []) == "unverified"
    registered, manifest = register(a, "base", 1, None)
    assert len(registered) == 1 and "selected,screen" in export_register(manifest)
    branch(a, "base", "study", registered[0], "timely", 0, False)


@pytest.mark.parametrize("seconds", [LOCAL_LIMIT - 1, LOCAL_LIMIT, LOCAL_LIMIT + 1])
def test_elapsed_limit_through_publication(tmp_path: Path, seconds: int) -> None:
    w = opening()
    w.local, w.model = True, decisions.MODEL
    a = history(tmp_path, w)
    with patch(NOW, side_effect=[0.0, float(seconds)]):
        if seconds <= LOCAL_LIMIT:
            a.run("base", Command(kind="advance", until=1))
        else:
            with pytest.raises(Unavailable, match="retained"):
                a.run("base", Command(kind="advance", until=1))
    assert a.usage("base")["wall_ms"] == seconds * 1000
    assert a.replay("base") == 1 and not a.pending("base")
    if seconds >= LOCAL_LIMIT:
        with pytest.raises(Unavailable):
            a.run("base", Command(kind="advance", until=2))
        assert not a.pending("base")


def test_failure_spends_time_and_checks_before_next_request(tmp_path: Path) -> None:
    calls: list[str] = []

    def provider(q: decisions.Question) -> answers.Receipt:
        calls.append(q.key())
        if len(calls) == 1:
            raise Unavailable("offline")
        return answers.Receipt(
            role=q.role,
            actor=q.actor,
            sample=InferenceRecord(
                model=STANDARD, text='{"choice":1}', input_tokens=1, output_tokens=1, seconds=1.0
            ),
        )

    a = Ledger(tmp_path, provider)
    w = opening()
    w.local, w.model = True, decisions.MODEL
    a.start("base", w)
    with patch(NOW, side_effect=[0.0, 1.0, 10.0]), pytest.raises(Unavailable, match="offline"):
        a.run("base", Command(kind="advance", until=3 * DAY))
    assert a.usage("base")["wall_ms"] == 10000
    with (
        patch(NOW, side_effect=[100.0, 101.0, LOCAL_LIMIT + 91.0, LOCAL_LIMIT + 92.0]),
        pytest.raises(Unavailable, match="submissions"),
    ):
        a.run("base", None)
    assert len(calls) == 2 and a.pending("base")
    assert a.usage("base")["wall_ms"] == (LOCAL_LIMIT + 2) * 1000
    with pytest.raises(Unavailable):
        a.run("base", None)
    assert a.replay("base") == 0


def test_no_long_local_run_without_benchmarks(tmp_path: Path) -> None:
    w = opening()
    w.local, w.model = True, decisions.MODEL
    a = history(tmp_path, w)
    with pytest.raises(Unavailable, match="Benchmark"):
        a.run("base", Command(kind="advance", until=18250 * DAY))
    assert not a.pending("base") and not a.usage("base")["submissions"]
    with a.connect() as db:
        db.execute("INSERT INTO effort VALUES ('base',0,0,NULL,'active')")
    with pytest.raises(Unavailable, match="Twelve hours"):
        a.run("base", Command(kind="advance", until=1))
    assert a.usage("base")["abandoned_frames"] == 1


def test_record_every_control_failure_and_prevent_remedy_confusion() -> None:
    from community_trials import impose, matrix

    assert len(matrix(False)) == 65
    assert {seed for seed, _, _, _ in matrix(True)}.isdisjoint(
        {seed for seed, _, _, _ in matrix(False)}
    )
    w = opening()
    town = "Greyhaven"
    w.economy.land[town].resources["water"].stock = 1
    shop = town + " market"
    accounts.consume(w, shop, "grain", w.economy.stock[shop]["grain"] - 2)
    impose(w, "imposed")
    assert w.civic.service["grain " + town] and w.economy.water_until[town] > 0
    for label in ("cut-parts-flour", "neither", "parts", "both", "priority"):
        assert "error" not in control((42, 1, True, label))
    with patch.object(clock, "advance", side_effect=Invalid("example")):
        failed = control((41, 2, True, "quick"))
    assert failed["seed"] == 41 and failed["day"] == 0 and "example" in str(failed["error"])


def test_local_benchmark_offline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from community_trials import history as benchmark

    def stub(q: decisions.Question) -> answers.Receipt:
        return answers.Receipt(
            role=q.role,
            actor=q.actor,
            sample=InferenceRecord(
                model=STANDARD, text='{"choice":1}', input_tokens=1, output_tokens=1, seconds=1.0
            ),
        )

    a = Ledger(tmp_path, stub)
    benchmark(a, "local", 1)
    assert "verified 1" in capsys.readouterr().out
    benchmark(a, "local", 1)
    assert not capsys.readouterr().out and a.replay("local") == 1
    a.start("offline", opening())
    with pytest.raises(ValueError, match="local benchmark"):
        benchmark(a, "offline", 1)


def test_severe_windows_cover_absence_and_return() -> None:
    from community_losses import Losses

    w = opening()
    report = Losses(w)
    w.at = DAY
    for p in w.people.values():
        p.away = p.town == "Greyhaven"
    w.economy.land["Greyhaven"].resources["water"].stock = 0
    w.economy.markets["Greyhaven"].casualties = 20
    report.observe(w)
    assert report.first == {"Greyhaven": 1} and report.dry_deaths == 20
    assert [row["kind"] for row in report.alerts] == ["empty", "severe"]
    w.at = 2 * DAY
    w.people["Ada"].away = False
    report.observe(w)
    assert report.alerts[-1]["kind"] == "resettled"
    for d in range(3, 92):
        w.at = d * DAY
        report.observe(w)
    assert len(report.seasonal) == 1 and not report.severe
    assert report.peaks["Greyhaven"] == 20 and sum(report.months.values()) == 20


def test_screening_and_manifest_replay(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json
    import sys

    from community_audit import main as audit
    from community_branches import main as compare
    from community_branches import publish

    a = history(tmp_path)
    a.run("base", Command(kind="advance", until=3 * DAY))
    dest = tmp_path / "list.csv"
    args = ["command", "--home", str(tmp_path), "--line", "base", "--count", "1"]
    with patch.object(sys, "argv", args):
        audit()
        assert "performance" in capsys.readouterr().out
    args.extend(["--days", "0", "--register", str(dest)])
    with patch.object(sys, "argv", args):
        compare()
        first = capsys.readouterr().out
    assert dest.read_text().startswith("selected,screen")
    assert json.loads(first.splitlines()[-1])["last_common"] == "immediate"
    with patch.object(sys, "argv", [*args, "--resume"]):
        compare()
        assert capsys.readouterr().out == first
    with pytest.raises(Invalid):
        publish(dest, "new plan")


def test_deliberation_cannot_be_inferred_from_private_title() -> None:
    w = opening()
    w.emit(
        "Ada",
        "deliberation",
        "unrelated",
        choice="arrange an inheritance",
        changes={"arrange an inheritance": 1},
    )
    w.emit("Mira", "aid", "a gift", movement=w.assistance("Mira", "Ada", "coins", 2))
    w.at += 91 * DAY
    w.emit("Ada", "aid", "a return", movement=w.assistance("Ada", "Mira", "coins", 1))
    review = Assistance()
    review.events(w.events)
    assert review.counts["reverse after season"] == 1 and review.counts["coins"] == 3
    assert review.counts["will chosen"] == review.counts["will offered"] == 1


def test_register_relevant_sources_and_exclude_unwitnessed(tmp_path: Path) -> None:
    from community_branches import horizons, openings

    from living_world.domain.ties import Estate, Lodging, Offer

    w = opening()
    n = "Iona"
    p = w.people[n]
    source = w.emit(n, "offer", "Only Iona witnessed this.", audience=[n])
    w.people["Effie"].sick_until = 2
    w.people["Effie"].illness_source = source
    w.economy.assets[p.home + " roof"].condition = 2
    accounts.endow(w, n, 0, {"boards": 4})
    w.economy.land["Greyhaven"].resources["water"].stock = 1
    w.society.lodging[n] = Lodging(
        host="Fara", home=p.home, town=p.town, source=source, expires=2, consent=source
    )
    w.society.probate["Kit"] = Estate(event=source, heir="Ada", at=0, claimants=[n], coin=4)
    w.society.offers.append(
        Offer(
            actor="Ewan",
            target=n,
            town="Greyhaven",
            site=w.people[n].site,
            kind="visit",
            event=source,
            expires=2,
        )
    )
    appeals.open_request(w, "Ada", "food", 1, submit=clock.begin)
    assert not any(c.kind == "estate" for c in openings(w, 0))
    terms = w.emit("Kit", "inheritance", "Ada succeeded to Kit's estate.", audience=[n, "Ada"])
    w.society.probate["Kit"].event = terms
    biography.announce(w, "Kit", [n], terms, w.events[-1].text)
    kinds = {c.kind for c in openings(w, 0)}
    assert {"care", "roof", "move", "estate", "visit", "appeal food"} <= kinds
    assert horizons(90 * DAY, 365)["next season"] == 91 * DAY
    w = opening()
    src = w.emit("Ewan", "proposal", "A private plan.", audience=[])
    w.society.offers.append(
        Offer(
            actor="Ewan",
            target=n,
            town="Greyhaven",
            site=w.people[n].site,
            kind="visit",
            event=src,
            expires=2,
        )
    )
    a = history(tmp_path, w)
    cases, report = register(a, "base", 1, None)
    assert not cases and report["excluded"]
    with pytest.raises(Invalid):
        register(a, "base", 0, None)
    with pytest.raises(Invalid):
        export_register({"local": True})


def test_trial_output_retains_error_rows(capsys: pytest.CaptureFixture[str]) -> None:
    import json
    import sys

    import community_trials

    # Exercise the actual CLI submission loop, using one-day controls.
    with (
        patch.object(
            community_trials,
            "matrix",
            return_value=[(42, 1, True, "quiet"), (43, 1, False, "cut-invented")],
        ),
        patch.object(sys, "argv", ["community_trials", "matrix", "--reverse", "--workers", "1"]),
        pytest.raises(SystemExit, match="Failed rows"),
    ):
        community_trials.main()
    rows = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert [r["seed"] for r in rows] == [43, 42]
    assert rows[0]["error"] and rows[0]["towns"] == 1 and rows[1]["alive"] == 60


def test_halted_order_and_known_refusals(tmp_path: Path) -> None:
    from community_branches import intervention

    c = Event(
        number=1,
        at=0,
        actor="Ada",
        town="Greyhaven",
        kind="decision",
        text="",
        audience=[],
        choice="keep my present routine",
    )
    assert performance(c, []) == "deferred"
    c.choice = "answer"
    refusal = c.model_copy(update={"kind": "refusal"})
    assert performance(c, [refusal]) == "declined"
    assert performance(c, [c.model_copy(update={"changes": {"unfilled": 1}})]) == "partial"
    with pytest.raises(Invalid):
        intervention([c], "Ada", 0)
    a = history(tmp_path)
    with pytest.raises(Invalid, match="horizon"):
        branch(a, "base", "arm", CASE, "missing", 0, False)
    with pytest.raises(Invalid, match="origin"):
        branch(a, "base", "arm", replace(CASE, revision=7), "timely", 0, False)
    with pytest.raises(ValueError):
        panel(a, "base", 0)


@pytest.mark.parametrize("label", ["closed", "no specialist", "insolvent"])
def test_blocked_supply_controls(label: str) -> None:
    row = scenario(label)
    assert row["day"] == 33 and row["town"] == "Greyhaven"
    entries = row["actions"]
    assert isinstance(entries, list)
    for _, at, kind, who in entries:
        if kind != "dispatch":
            continue
        if label == "closed":
            assert at >= 20 * DAY
        if label == "no specialist" and at < 15 * DAY:
            # The office can pass to someone else before the first delegate's release.
            assert who != row["original_delegate"]
    if label == "insolvent":
        assert not any(kind == "dispatch" and at == 0 for _, at, kind, _ in entries)


def test_intake_study_sees_every_diner_even_when_no_portions_are_missed(tmp_path: Path) -> None:
    import json
    import zlib

    import community_exposure as study

    reference = control((42, 2, True, "development"))
    with patch.object(study, "DAYS", 2):
        study.measure(tmp_path, "development", 42, str(reference["digest"]))
    result = json.loads(zlib.decompress((tmp_path / "development-42.intake").read_bytes()))
    assert result["days"] == 2 * len(opening().people)
    assert result["missed"] == reference["missed"]
    assert result["required"] == reference["required"]
    for history in result["founders"].values():
        assert all(v // 4 in {2, 3} for v in bytes.fromhex(history)[1:])


@pytest.mark.parametrize("stock", [0, 3])
def test_a_completed_transfer_can_leave_intake_unchanged(tmp_path: Path, stock: int) -> None:
    from community_branches import contrasts

    w = opening()
    w.at = 23 * H + H // 2
    w.people["Ruan"].site = w.people["Alys"].site = "Yard"
    accounts.consume(w, "Alys", "food", w.people["Alys"].inventory["food"] - stock)
    a = history(tmp_path, w)
    occasion = Opportunity(
        0,
        w.at,
        "Greyhaven",
        "resident",
        "transfer",
        "access",
        0,
        "Ruan",
        "Alys",
        "give 1 food Alys",
        "give 1 coins Alys",
    )
    rows = [branch(a, "base", arm, occasion, arm, 1, False) for arm in ARMS]
    compared = contrasts(rows)
    intake = {}
    for r in rows:
        now = dictionary(dictionary(r["observations"])["immediate"])
        intake[r["arm"]] = dictionary(dictionary(now["intake"])["Alys"])["eaten"]
    assert intake["routine"] == intake["unentered"] == intake["delayed"] == intake["different"] == stock
    assert intake["timely"] == min(3, stock + 1)
    result = dictionary(compared["timely"])
    assert result["outcome"] == "executed"
    changed = dictionary(dictionary(result["differences"])["immediate"])
    assert ("intake" in changed) == (stock == 0)
    with pytest.raises(Invalid, match="single occasion"):
        contrasts([rows[1], rows[2] | {"origin": "unrelated"}])


def test_a_causal_neighbor_is_not_a_receipt() -> None:
    from community_branches import execution

    from living_world.research.evidence import Trace, facts

    w = opening()
    decision = w.emit(
        "Alys", "decision", "Choice.", audience=[], choice="buy", changes={"buy": 5, "wait": 3}
    )
    clock.begin(w, Task(actor="Alys", verb="buy", item="food", decision=decision))
    task = w.tasks["Alys"]
    clock.advance(w, task.due)
    w.emit("Alys", "blocked", "The next visit failed.", causes=[task.cause])
    w.emit("Jon", "purchase", "A different transfer.", causes=[task.cause], changes={"food": 500})
    trace = Trace()
    for row in w.events:
        trace.record(row)
    evidence = facts(trace.choices[decision], trace.effects[decision])
    assert evidence["performance"] == "completed" and execution(w.events, task.cause) == "executed"
    assert w.serial not in ids(evidence["results"])
    assert evidence["benefit"] is None
    assert (
        performance(trace.choices[decision], [w.events[-1].model_copy(update={"actor": "Alys"})])
        == "unverified"
    )


def test_an_imposed_remedy_is_an_attempt_not_a_completed_repair() -> None:
    from community_crisis import intervene

    from living_world.domain.resources import Waterworks
    from living_world.research.evidence import execution
    from living_world.simulation import activities

    w = opening()
    town = w.towns[0]
    station = town + " well"
    w.economy.projects[station] = Waterworks(
        site="Square", owner="Jon", town=town, flow=8, remaining=0, source=0
    )
    (row,) = intervene(w, town, "well")
    n = str(row["actor"])
    buy = w.tasks[n]
    assert row["status"] == "pending" and buy.verb == "buy" and buy.due == H
    assert not w.economy.projects[station].condition
    clock.advance(w, H)
    repair = w.tasks[n]
    assert repair.verb == "repair" and repair.due == 3 * H
    assert execution(w.events, buy.cause) == "executed" and repair.decision == 0
    assert not w.economy.projects[station].condition
    cancel = w.model_copy(deep=True)
    clock.advance(w, 3 * H)
    activities.stop(cancel, n)
    clock.advance(cancel, 3 * H)
    assert execution(w.events, repair.cause) == "executed"
    assert execution(cancel.events, repair.cause) == "interrupted"
    assert w.economy.projects[station].condition and not cancel.economy.projects[station].condition
    assert cancel.people[n].inventory["parts"] == w.people[n].inventory["parts"] + 1
    assert w.people[n].labor == 5 and cancel.people[n].labor == 7
    for z in (w, cancel):
        z.check()


def test_a_script_cannot_command_an_absent_or_occupied_official() -> None:
    from community_crisis import intervene

    from living_world.research.interventions import submit

    w = opening()
    town = w.towns[0]
    chair = w.civic.leaders[town]
    clock.begin(w, Task(actor=chair, verb="rest"))
    assert intervene(w, town, "priority")[0]["status"] == "blocked"
    assert not w.economy.water_until
    w.services[town]["council"] = "Yard"
    clock.advance(w, H)
    assert intervene(w, town, "priority")[0]["status"] == "blocked"
    w.people[chair].site = "Yard"
    assert intervene(w, town, "priority")[0]["status"] == "executed"
    assert w.economy.water_until[town]
    assert submit(w, Task(actor="", verb="reserve", item="water")) == "vacant"
    w.player = chair
    with pytest.raises(Invalid, match="unentered"):
        intervene(w, town, "open")
    assert w.economy.water_until[town]


def test_questions_about_scripted_evidence_require_an_actual_filing() -> None:
    from community_testimony import fixture

    from living_world.research.interventions import establish

    for case in ("promise", "refusal"):
        w = fixture(case, "Bess")
        assert w.at == 300
        a = w.appeals["Alys"]
        assert ("Bess" in a.pledged) == (case == "promise")
        assert ("Bess" in a.refused) == (case == "refusal")
        assert not w.local and not w.counters.get("assistance")
    assert fixture("paid", "Ruan").at == H
    assert fixture("priority", "Vera").economy.water_until
    assert fixture("order", "Ewan").civic.service.get("grain Greyhaven")
    with pytest.raises(Invalid, match="prior evidence"):
        establish(w, Task(actor="Bess", verb="request", item="cloth", target="absent"))


def test_an_available_choice_can_be_lost_before_a_delayed_branch(tmp_path: Path) -> None:
    from living_world.domain import digest
    from living_world.research.interventions import readiness

    w = opening()
    n = "Ada"
    accounts.endow(w, n, 0, {"food": 1})
    clock.begin(w, Task(actor="Alys", verb="request", item="food"))
    clock.advance(w, 300)
    case = replace(
        CASE,
        at=w.at,
        other="Alys",
        source=w.appeals["Alys"].source,
        timely="answer 1 food Alys",
        different="refuse Alys",
    )
    before = digest(w)
    assert readiness(w, n, case.timely) == readiness(w, n, case.different) == ("ready", "")
    assert readiness(w, n, "reserve grain")[0] == "blocked"
    assert digest(w) == before
    a = history(tmp_path, w)
    timely = branch(a, "base", "early", case, "timely", 1, False)
    delayed = branch(a, "base", "late", case, "delayed", 1, False)
    assert timely["outcome"] == "executed" and timely["attempt"]
    assert delayed["outcome"] == "unavailable" and delayed["unavailable"] and not delayed["attempt"]
    assert branch(a, "base", "late", case, "delayed", 1, True) == delayed
    assert a.load("late")[1].at == DAY + case.at


def test_a_witness_is_not_automatically_free_or_able_to_begin() -> None:
    from living_world.research.interventions import readiness

    w = opening()
    n = "Bess"
    clock.begin(w, Task(actor=n, verb="work", item="build"))
    assert readiness(w, n, "buy 1 food")[0] == "unavailable"
    assert readiness(w, "Ada", "buy 1 food")[0] == "ready"
    w.people["Ada"].site = "Yard"
    assert readiness(w, "Ada", "buy 1 food")[0] == "unavailable"
    assert set(w.tasks) == {n} and not w.counters.get("purchase")


def distant_claimant() -> World:
    w = opening()
    p = w.people["Kit"]
    p.age += 1
    p.born -= YEAR
    w.people["Iona"].site = "Inn"
    kin.death(w, "Iona", "illness")
    return w


def test_census_verifies_the_receipt_without_counting_it_as_a_second_distribution(
    tmp_path: Path,
) -> None:
    from community_branches import openings

    w = distant_claimant()
    n = "Kit"
    distribution = w.society.probate["Iona"].event
    assert n not in w.events[distribution - 1].audience
    assert not any(c.kind == "estate" for c in openings(w, 0))
    db = history(tmp_path, w)
    _, later = db.run("base", Command(kind="advance", until=DAY))
    receipt = later.people[n].inheritances["Iona"]
    selected, _ = register(db, "base", 2, None)
    [case] = [c for c in selected if c.kind == "estate"]
    assert case.at == DAY and case.resident == n
    assert case.source == distribution < case.knows_via() == receipt
    assert case.occasion() == replace(case, resident="Effie", receipt=distribution).occasion()


def test_a_witnessed_but_unrelated_notice_is_not_an_eligible_case(tmp_path: Path) -> None:
    w = distant_claimant()
    n = "Kit"
    source = w.society.probate["Iona"].event
    w.people[n].inheritances["Iona"] = w.emit(n, "notice", "Our market opens early.")
    choices, report = register(history(tmp_path, w), "base", 1, None)
    assert not choices
    excluded = report["excluded"]
    assert isinstance(excluded, list)
    [row] = [dictionary(x) for x in excluded if dictionary(x)["kind"] == "estate"]
    assert row["reason"] == "unwitnessed" and row["source"] == source
