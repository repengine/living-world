"""Cross-system checks from the preliminary Communities audit."""

import pytest
from operations import complete_activity

from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import authorities, founding, opening
from living_world.simulation import arrivals, clock, economy, freight, kin, play, politics, tenders
from living_world.simulation.decisions import disabled


def dispatch(w: World, n: str, town: str, item: str, qty: int) -> None:
    task = Task(actor=n, verb="ship" if town else "order", item=item, units=qty, target=town)
    clock.begin(w, task)
    assert task.due >= w.at + H
    clock.advance(w, task.due)


T = "Greyhaven"
S = T + " market"
OTHER = "Alderwick"


@pytest.mark.parametrize("independence", [89, 90, 91])
def test_trade_independent_of_gifts(independence: int) -> None:
    w = founding(42, True)
    w.people["Mira"].traits["independence"] = independence
    kin.initialize(w)
    economy.initialize(w)
    authorities(w)
    accounts.consume(w, S, "grain", w.economy.stock[S]["grain"] - 10)
    w.civic.imprisoned["Mira"] = DAY
    freight.orders(w, T, submit=clock.begin)
    assert not w.economy.freight
    w.civic.imprisoned.clear()
    freight.orders(w, T, submit=clock.begin)
    assert w.economy.pledge["Mira"] == (independence < 90)
    assert not w.economy.freight
    assert w.tasks["Mira"].due == 2 * H
    clock.advance(w, 2 * H)
    assert [(lot.item, lot.units) for lot in w.economy.freight] == [("flour", 72)]
    w.check()


def test_merchants_consent_and_transfer() -> None:
    w = opening()
    w.player = "Odo"
    accounts.endow(w, "Bess", 0, {"boards": 36})
    e = w.economy
    remote = OTHER + " market"
    before = e.cash[remote]
    with pytest.raises(Invalid):
        dispatch(w, "Bess", OTHER, "boards", 36)
    assert e.cash[remote] == before
    tenders.mandate(w, "Odo", True)
    dispatch(w, "Bess", OTHER, "boards", 36)
    tenders.mandate(w, "Odo", False)
    assert e.cash[remote] == before - 72
    with pytest.raises(Invalid):
        tenders.mandate(w, "Bess", True)
    clock.advance(w, DAY + H)
    assert w.stopping and w.at == 19 * H and "Before midnight" in w.stop_reason
    play.step(w, Command(kind="wait", until=DAY + H, text="continue"), disabled)
    assert w.stopping and w.at == DAY and "boards" not in e.deliveries
    play.step(w, Command(kind="wait", until=DAY + H, text="continue"), disabled)
    assert w.at == DAY + H and e.deliveries["boards"] == 36
    freight.handover(w, OTHER, "", w.serial)
    assert not freight.active(w, OTHER)
    assert e.markets[OTHER].posting is None
    w.check()


def test_prepaid_shipments_are_not_reordered() -> None:
    w = opening()
    e = w.economy
    accounts.consume(w, S, "grain", e.stock[S]["grain"] - 460)
    accounts.endow(w, OTHER + " market", 0, {"grain": 1600})
    for town in w.towns:
        tenders.publish(w, town)
    w.at = DAY
    tenders.receive(w)
    freight.orders(w, OTHER, submit=clock.begin)
    assert freight.incoming(w, T, "grain") == 0 and freight.expected(w, T, "grain") == 20
    freight.commission(w, "Mira", True)
    freight.draw_grain(w, T, submit=clock.begin)
    assert "Mira" not in w.tasks
    clock.advance(w, w.tasks["Odo"].due)
    assert freight.incoming(w, T, "grain") == 20
    previous = e.cash[S]
    freight.handover(w, T, "Bess", w.serial)
    assert not w.civic.service.get("grain " + T)
    w.at = next(lot.due for lot in e.freight if lot.item == "grain" and lot.buyer == S)
    arrivals.receive(w)
    assert e.cash[S] == previous and e.stock[S]["grain"] == 480
    w.check()


def test_three_separate_purses() -> None:
    w = opening()
    e = w.economy
    chair = w.civic.leaders[T]
    w.player = chair
    accounts.consume(w, S, "grain", e.stock[S]["grain"] - 460)
    initial = w.treasury[T]
    shop = e.cash[S]
    personal = w.people[chair].coins
    w.civic.toll[T] = 1
    w.at = 8 * H
    freight.purchase(w, chair, 0, submit=clock.begin)
    clock.advance(w, w.tasks[chair].due)
    assert w.treasury[T] == initial - 7 and w.people[chair].coins == personal
    with pytest.raises(Invalid):
        freight.purchase(w, chair, 0, submit=clock.begin)
    play.step(w, Command(kind="action", text="order 6 grain"), disabled)
    assert w.people[chair].coins == personal - 3 and e.cash[S] == shop
    w.at = DAY * 5
    arrivals.receive(w)
    assert e.stock[S]["grain"] == 480
    assert w.people[chair].inventory["grain"] >= 6
    w.check()


def test_reconsider_before_exhaustion_and_distinguish_wait_from_no_call() -> None:
    from living_world.simulation import decisions, plans

    w = opening()
    w.local, w.model = True, decisions.MODEL
    calls = []

    def ask(q: decisions.Question) -> decisions.Reply:
        assert "residents" in q.prompt() and "wages" in q.prompt()
        calls.append(q.actor)
        return decisions.Reply(choice=2)

    e = w.economy
    for amount in (450, 449, 150, 90, 1, 0):
        accounts.consume(w, S, "grain", e.stock[S]["grain"] - amount)
        plans.market_review(w, ask, submit=clock.begin)
        plans.market_review(w, ask, submit=clock.begin)
    assert len(calls) >= 3 and len(calls) <= 4
    assert [ev.changes["stock"] for ev in w.events if ev.kind == "supply decision"][:2] == [450, 90]
    assert not w.civic.service.get("grain " + T)
    assert (
        'choice":2'
        not in decisions.Question(
            role="judgment", actor="Mira", options=["go", "stay"], goal="Safe", facts=[]
        ).prompt()
    )


def test_ordinary_policy_reaches_relief_and_orders_settle() -> None:
    from living_world.simulation import clock, decisions, plans

    w = opening()
    e = w.economy
    accounts.consume(w, S, "grain", e.stock[S]["grain"] - 140)
    spring = e.land[T].resources["water"]
    spring.drawn += spring.stock - 1
    spring.stock = 1
    plans.market_review(w, decisions.disabled, submit=clock.begin)
    for topic in ("water", "grain"):
        assert w.civic.service[topic + " " + T]
    assert e.cash[S] == 1850
    before = e.deliveries.get("grain", 0)
    clock.advance(w, DAY * 8)
    assert e.deliveries.get("grain", 0) > before
    assert not w.counters.get("deliberation")
    w.check()


def test_will_deferral_depends_on_own_evidence() -> None:
    from living_world.simulation import decisions, plans

    w = opening()
    w.local, w.model = True, decisions.MODEL
    p = w.people["Mira"]
    p.age = 60
    p.children = ["Kit"]

    def wait(q: decisions.Question) -> decisions.Reply:
        return decisions.Reply(choice=q.options.index("keep my present routine") + 1)

    plans.review(w, "Mira", wait, submit=clock.begin)
    assert "arrange an inheritance" in p.considered
    p.coins += 80
    p.needs["belonging"] = 60
    assert "arrange an inheritance" not in plans.alternatives(w, "Mira")
    p.children.append("Jon")
    assert "arrange an inheritance" in plans.alternatives(w, "Mira")


def test_private_cargo_stays_in_town_through_inheritance_or_travel() -> None:
    for died in (True, False):
        w = opening()
        p = w.people["Ruan"]
        kin.bequeath(w, "Ruan", "Alys")
        w.at = 8 * H
        dispatch(w, "Ruan", "", "grain", 6)
        start = w.people["Alys"].inventory.get("grain", 0)
        if died:
            kin.death(w, "Ruan", "accident")
        else:
            p.town = OTHER
        w.at = 5 * DAY
        arrivals.receive(w)
        assert not p.inventory.get("grain")
        if died:
            assert w.people["Alys"].inventory["grain"] >= start + 6
        else:
            assert any(w.economy.stock[k].get("grain", 0) == 6 for k in w.society.deposits)
        assert "Ruan" not in w.events[-1].audience
        w.check()


def test_expired_or_unavailable_buyer_cannot_be_charged() -> None:
    w = opening()
    accounts.endow(w, "Bess", 0, {"boards": 36})
    w.at = 6 * DAY
    with pytest.raises(Invalid):
        dispatch(w, "Bess", OTHER, "boards", 5)
    assert not w.economy.freight
    tenders.publish(w, OTHER)
    dispatch(w, "Bess", OTHER, "boards", 5)
    assert len(w.economy.freight) == 1
    w.check()


def test_field_worker_can_spare_water_at_the_cost_of_growth() -> None:
    from living_world.simulation import production

    w = opening()
    n = "Jon"
    e = w.economy
    plot = e.fields[n + " plot"]
    plot.sown = plot.strips
    src = e.land[T].resources["water"]
    production.withdraw(src, src.stock - 135)
    w.people[n].traits.update(diligence=99, empathy=90)
    alternative = w.model_copy(deep=True)
    player = w.model_copy(deep=True)
    assert not production.produce(w, n, "till", S, routine=True, requested=n + " plot")
    assert not plot.growth and src.stock == 135 and w.events[-1].kind == "conservation"
    alternative.people[n].traits.update(diligence=10, empathy=10)
    for copy in [alternative, player]:
        if copy is player:
            copy.player = n
        assert production.produce(copy, n, "till", S, routine=True, requested=n + " plot")
        assert copy.economy.fields[n + " plot"].growth
        assert copy.economy.land[T].resources["water"].stock == 133
        copy.check()
    w.check()


def test_repair_is_possible_without_already_owning_parts() -> None:
    from living_world.domain.resources import Waterworks
    from living_world.simulation import plans, production

    w = opening()
    n = "Mira"
    e = w.economy
    p = w.people[n]
    src = e.land[T].resources["water"]
    production.withdraw(src, src.stock - 1)
    job = e.projects[T + " well"] = Waterworks(
        site="quay", owner=n, town=T, flow=10, remaining=0, source=0, condition=0
    )
    choice = "buy parts and repair well"
    assert choice in plans.relief_options(w, n)
    coins, parts = p.coins, e.stock[S]["parts"]
    from living_world.domain.state import H
    from living_world.simulation import clock

    plans.implement(w, n, choice, submit=clock.begin)
    assert p.coins + w.tasks[n].holds[n]["coins"] == coins and not job.condition
    assert w.tasks[n].holds[S] == {"parts": 1}
    clock.advance(w, H)
    assert not p.inventory["parts"] and not job.condition and w.tasks[n].verb == "repair"
    repair = w.tasks[n].batch
    assert repair and repair.inputs == {"parts": 1} and repair.account == n
    assert any(ev.kind == "purchase" and ev.actor == n and ev.changes["parts"] == 1 for ev in w.events)

    clock.advance(w, 3 * H)
    assert p.coins == coins - e.markets[T].prices["parts"]
    assert p.labor == 5 and job.condition > 0 and e.stock[S]["parts"] == parts - 1
    assert choice not in plans.relief_options(w, n)
    w.check()


def test_surplus_promise_requires_an_available_and_willing_delegate() -> None:
    from living_world.simulation import provision

    w = opening()
    e = w.economy
    n = e.markets[T].delegate
    assert n == "Mira"
    accounts.consume(w, S, "food", e.stock[S]["food"] - 80)
    assert provision.relief_limit(w, T) == 10
    e.donate[n] = False
    assert not provision.relief_limit(w, T)
    e.donate[n] = True
    w.player = n
    assert not provision.relief_limit(w, T)
    with pytest.raises(Invalid):
        complete_activity(w, "Jon", "reserve", "share", "", 1)
    complete_activity(w, n, "reserve", "share", "", 1)
    assert provision.relief_limit(w, T) == 10
    w.civic.imprisoned[n] = DAY
    assert not provision.relief_limit(w, T)
    w.civic.imprisoned.clear()
    complete_activity(w, n, "reserve", "hold", "", 1)
    assert not provision.relief_limit(w, T)
    freight.handover(w, T, "Jon", w.serial)
    assert "meal offer " + T not in w.signatures
    w.check()


def test_an_instructor_can_pass_on_a_method_and_a_level_in_one_lesson() -> None:
    w = opening()
    learner = w.people["Effie"]
    learner.age = 14
    learner.work = "farmer"
    learner.skills["till"] = 2
    w.people["Jon"].skills["till"] = 4
    w.economy.methods["Jon"] = ["till"]
    w.economy.experience["Effie"] = {"till": 17}
    from living_world.domain.state import H, Task
    from living_world.simulation import clock

    clock.begin(w, Task(actor="Jon", verb="teach", item="till", target="Effie"))
    assert not learner.learned_from
    clock.advance(w, H)
    event = next(e for e in w.events if e.kind == "learned trade")
    assert event.kind == "learned trade"
    assert {"method", "learned"} <= {e.kind for e in w.events if e.number in event.causes}


def test_spoken_answers_do_not_create_orders_or_reveal_another_conversation() -> None:
    from living_world.simulation import appeals, decisions

    w = opening()
    w.local, w.model = True, decisions.MODEL
    w.replies["Ruan"] = "Mira said 'sensitive words'."

    def first(q: decisions.Question) -> decisions.Reply:
        assert "sensitive words" not in q.prompt()
        return decisions.Reply(choice=1)

    def ask(text: str) -> str:
        return decisions.speech(w, "Ruan", "Alys", text, first, observed=True)

    assert "no standing" in ask("Is there a grain order?")
    freight.commission(w, "Mira", True)
    assert "standing grain" in ask("Is there a grain order?")
    assert "cannot confirm" in ask("Has the grain shipment arrived?")
    assert "Mira" in ask("Who is the delegate?")
    assert "private" in ask("May I see your debt balance?")
    assert "general" in ask("Is water given priority?")
    politics.reserve(w, "Ada", True)
    assert "first" in ask("Is water given priority?")
    assert "cannot confirm" in ask("Did you promise to help?")
    appeals.open_request(w, "Alys", "water", 1, "Ruan", submit=clock.begin)
    complete_activity(w, "Ruan", "volunteer", "", "Alys", 1)
    assert "promised" in ask("Did you promise to help?")
    complete_activity(w, "Ruan", "refuse", "", "Alys", 1)
    assert "declined" in ask("Did you decline?")
    assert w.appeals["Alys"].amount == 1 and not w.economy.freight
    w.check()


@pytest.mark.parametrize("access", ["unchanged", "road closed", "already mended"])
def test_a_decided_purchase_is_only_one_step_toward_the_distant_repair(access: str) -> None:
    from living_world.domain.resources import Waterworks
    from living_world.simulation import plans

    w = opening()
    n = "Mira"
    p = w.people[n]
    w.services[T]["water"] = "Yard"
    work = w.economy.projects[T + " well"] = Waterworks(
        site="quay", owner=n, town=T, flow=10, remaining=0, source=0
    )
    before = p.coins
    stocked = w.economy.stock[S]["parts"]
    plans.implement(w, n, "buy parts and repair well", submit=clock.begin)
    buy = w.tasks[n]
    assert buy.verb == "buy" and buy.journey == w.journeys[n].source
    if access == "road closed":
        w.ways[T]["Yard"].closed_until = DAY
    clock.advance(w, H)
    assert before - p.coins == w.economy.markets[T].prices["parts"]
    assert w.economy.stock[S]["parts"] == stocked - 1 and p.inventory["parts"] == 1
    if access == "road closed":
        assert n not in w.journeys and n not in w.tasks
        assert not work.condition and p.site == "Square" and p.labor == 7
    else:
        walk = w.tasks[n]
        assert walk.verb == "move" and not work.condition
        if access == "already mended":
            work.condition = 25
        clock.advance(w, walk.due)
        assert p.site == "Yard"
        if access == "unchanged":
            repair = w.tasks[n]
            assert repair.verb == "repair" and repair.due == walk.due + 2 * H and not work.condition
            assert repair.batch and repair.batch.inputs == {"parts": 1}
            clock.advance(w, repair.due)
            assert work.condition > 0 and p.labor == 5 and not p.inventory["parts"]
        else:
            assert work.condition == 25 and p.inventory["parts"] == 1 and n not in w.tasks
    [result] = [
        e.journey_result
        for e in w.events
        if e.journey_result and e.journey_result.journey == buy.journey
    ]
    assert result and result.status == ("completed" if access == "unchanged" else "blocked")
    w.check()
