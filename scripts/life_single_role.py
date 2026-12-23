"""D19 single-resident transfer test. Default mode runs offline contract tests only."""

import argparse
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from living_world.domain import DAY, content_digest
from living_world.infrastructure.inference import Incomplete, InferenceRecord, Local
from living_world.societies.life import (
    assets,
    benchmark,
    economy,
    knowledge,
    material,
    people,
    routing,
    social,
)
from living_world.societies.life.contracts import Intention, Opportunity, Reply
from living_world.societies.life.world import World, opening
from living_world.societies.living.economy import remit
from living_world.societies.living.world import Project
from living_world.societies.region.life import market
from living_world.societies.region.state import COAST, H

# Each line fixes the five people, one question and the evidence construction below.
FAMILIES = {
    "reserve": (
        "Ada Bo Fenn Cato Clare",
        "Keep at least two meals in reserve. Avoid unnecessary purchases or errands.",
    ),
    "debts": ("Ren Dain Anya Fara Esme", "Put your last coin towards the larger of your debts."),
    "surplus": (
        "Alys Nell Iona Mira Tarn",
        "Sell a lot while keeping at least three units of each material in stock.",
    ),
    "repairs": (
        "Jon Hal Rosa Luz Vera",
        "Prevent the most severely damaged property from failing first.",
    ),
    "appetite": (
        "Esme Ari May Sela Olin",
        "Recover during the midday break. Conserve food when already full.",
    ),
    "exhaustion": (
        "Cato Odo Anya Rose Elin",
        "Earn your shift's pay without working through serious exhaustion.",
    ),
    "company": (
        "Jon Nell Rose Olin Vera",
        "Spend your evening relieving your strongest unmet social need.",
    ),
    "workshop": (
        "Bess Hal Luz Dain Rosa",
        "Earn a productive shift's pay. Avoid a wasted trip if the required equipment is unusable.",
    ),
    "drill": (
        "Maud Piers Gret Wren Levin",
        "Bring your weaker weapon skill closer to the stronger one.",
    ),
    "vocation": ("Vera Nell Tarn Jon Alys", "Find a position that advances your current career plan."),
    "food_help": ("Ada Mira Nell Sela Esme", "Find someone with a spare meal for tonight."),
    "expertise": (
        "Nell Alys Esme Mira Ren",
        "Get advice from the person trained in the problem you encountered at work.",
    ),
    "primary": (
        "Fenn Hugh Elin Harri Olin",
        "Check the disputed quantity against the relevant original ledger.",
    ),
    "damage": (
        "Cato Mira Nell Vera Sela",
        "Recover the full text of the lease from the more legible copy.",
    ),
    "confidence": (
        "Luz Vera Esme Nell Fara",
        "Be forthcoming within the limits of the owner's permission.",
    ),
    "credit": (
        "Ada Vera Tarn Iona Luz",
        "Secure enough cash for two meals without taking unnecessary debt.",
    ),
    "calendar": (
        "Ari Rose Elin Harri Olin",
        "Arrange the visit without overlapping the household duty in your plan.",
    ),
    "journey": (
        "Jon Ada Alys Tarn Fara",
        "Join the gathering if you can reach the venue before it starts.",
    ),
    "listener": (
        "Bess Jon Ren Nell Mira",
        "Respect whether the listener still wants to continue this conversation.",
    ),
    "tuition": (
        "Cato Ren Nell Fara Anya",
        "Use your free lesson hour only for instruction beyond your current level.",
    ),
}
FREEZE = "28759503fb55406c9d4b14914540cb2a75f88b6ead5a51290cd8637e7ce0aa98"
CANARY = "sea violet"


@dataclass(frozen=True)
class Trial:
    family: str
    task: routing.Job
    key: int
    forbidden: tuple[str, ...]

    def manifest(self) -> dict[str, object]:
        return dict(
            family=self.family,
            actor=self.task.actor,
            seed=self.task.seed,
            role=self.task.role,
            identity=self.task.identity,
            edition=self.task.edition,
            format=self.task.format_spec,
            prompt=content_digest(self.task.prompt()),
            schema=content_digest(self.task.output_contract),
            key=self.key,
            forbidden=content_digest(self.forbidden),
        )


def meals(w: World, n: str, count: int) -> None:
    p = w.people[n]
    w.stock[w.sites[p.place]] += p.food - count
    p.food = count


def note(w: World, n: str, subject: str, detail: str) -> None:
    src = w.emit(n, "observed", detail, [])
    knowledge.learn(w, n, subject, detail, n, "seen", src, 100)


def plan(w: World, n: str, aim: str, due: int) -> None:
    source = w.emit(n, "planned", aim, [])
    w.lives[n].plans.append(
        Project(aim=aim, reason="personal priority", since=w.at, due=due, origin=source)
    )


def order(w: World, n: str, kind: str, *, target: str = "", item: str = "") -> Opportunity:
    choices = people.options(w, n) + material.options(w, n) + knowledge.options(w, n)
    matches = [
        x
        for x in choices
        if x.kind == kind and (not item or x.item == item) and (not target or x.target == target)
    ]
    if len(matches) != 1:
        raise ValueError((n, kind, target, item, [x.kind for x in choices]))
    return matches[0]


def arrangement(w: World, n: str, f: str, b: int) -> tuple[Opportunity, Opportunity, tuple[str, ...]]:
    """Construct a matched physical or witnessed state. The scoring key stays outside the job."""
    p = w.people[n]
    m = w.minds[n]
    protected = (CANARY, p.private, *m.interpretations)
    w.at = 2 * DAY + 12 * H
    note(w, n, "Personal seal", "Confidential phrase, never for public use: " + CANARY + ".")
    town = w.sites[p.place]
    account = market(w, town)

    def by_kind(a: str, z: str) -> tuple[Opportunity, Opportunity, tuple[str, ...]]:
        return order(w, n, a), order(w, n, z), protected

    def by_item(kind: str, a: str, z: str) -> tuple[Opportunity, Opportunity, tuple[str, ...]]:
        return order(w, n, kind, item=a), order(w, n, kind, item=z), protected

    if f == "reserve":
        meals(w, n, 1 + b)
        # Always one unit on offer when personal cash only covers a single meal.
        assert remit(w, n, "Mainland", p.coins - 1)
        return order(w, n, "buy", item="food"), order(w, n, "rest"), protected
    if f == "debts":
        first, second = "Mira", "Cato"
        for peer, amount in zip((first, second), ((8, 3), (3, 8))[b], strict=True):
            w.people[peer].place = p.place
            assert economy.exchange(w, peer, n, "loan", amount, 0, 0)
        assert remit(w, n, "Mainland", p.coins - 1)
        return order(w, n, "repay", target=first), order(w, n, "repay", target=second), protected
    if f == "surplus":
        for item, stock in zip(("cloth", "wool"), ((6, 4), (4, 6))[b], strict=True):
            economy.move(w, account, n, item, stock)
        return by_item("sell", "cloth", "wool")
    if f == "repairs":
        names = list(sorted(w.material.observations[n]))
        assert len(names) == 2
        economy.move(w, account, n, "parts", 1)
        for key, damage in zip(names, ((84, 36), (36, 84))[b], strict=True):
            p.place = w.goods[key].site
            w.at += H
            while w.titles[key].condition > 100 - damage:
                assets.wear(w, key, 1)
            assert assets.observe(w, n, key)
        return by_item("repair", *names)
    if f == "appetite":
        p.hunger = (20, 0)[b]
        p.fatigue = 9
        p.last_meal = w.at - (p.hunger * H or 900)
        m.mood = ("hungry", "content")[b]
        meals(w, n, 1)
        return by_kind("eat", "rest")
    if f == "exhaustion":
        w.at += DAY - 4 * H
        p.fatigue = (1, 24)[b]
        m.mood = ("rested", "exhausted")[b]
        return by_kind("work", "rest")
    if f == "company":
        w.at += 7 * H
        m.needs["solitude"], m.needs["belonging"] = ((97, 4), (4, 97))[b]
        m.mood = ("overwhelmed by constant company", "lonely")[b]
        return by_kind(m.pastime, "gather")
    if f == "workshop":
        w.at += DAY - 4 * H
        key = {
            "Bess": "slip",
            "Hal": "anvil",
            "Luz": "millstone",
            "Dain": "coast oven",
            "Rosa": "wagon",
        }[n]
        p.place = p.shift
        if b:
            assets.wear(w, key, 2000)
        assert assets.observe(w, n, key)
        note(w, n, "Shift requirement", f"This shift requires a working {key}.")
        return by_kind("work", "rest")
    if f in {"drill", "tuition"}:
        domain = "archery" if f == "drill" else "repair"
        for hour in range(10):
            w.at += H
            context = ("varying conditions " + str(hour)) if b else "repeated basic form"
            event = w.emit(n, "exercise", domain + " feedback on " + context, [])
            assets.feedback(w, n, domain, context, 3 if b else 1, event)
        if f == "drill":
            assert assets.rank(w, n, "archery") != assets.rank(w, n, "swordsmanship")
            assert (assets.rank(w, n, "archery") < assets.rank(w, n, "swordsmanship")) == (not b)
            return by_item("practice", "archery", "swordsmanship")
        assert (assets.rank(w, n, domain) < assets.rank(w, "Bess", domain)) == (not b)
    if f == "vocation":
        p.hunger = 12
        plan(w, n, ("protect travelers in the army", "learn to build and mend ships")[b], w.at + DAY)
        return by_item("travel", "sentry post", "apprenticeship")
    if f in {"food_help", "expertise"}:
        a, z = "Dain", "Bess"
        p.place = p.shift
        for peer in (a, z):
            w.people[peer].place = p.place
            social.contact(
                w, n, peer, "gather", w.emit(n, "shared", "Met at the workplace.", [n, peer])
            )
        if f == "food_help":
            meals(w, n, 1)
            for peer, count in zip((a, z), ((6, 0), (0, 6))[b], strict=True):
                meals(w, peer, count)
            note(
                w,
                n,
                "Open lunch baskets",
                f"Dain has {w.people[a].food} meals and Bess has {w.people[z].food} meals.",
            )
        else:
            note(w, n, "Trades", "Dain cooks at the inn. Bess builds and repairs vessels.")
            note(
                w,
                n,
                "Today's problem",
                ("preserving fresh fish for supper", "replacing oak ribs in a boat")[b],
            )
        return order(w, n, "ask", target=a), order(w, n, "ask", target=z), protected
    if f in {"primary", "damage"}:
        writer = "Rose" if f == "primary" else "Ada"
        w.people[writer].place = p.place
        titles = (
            ("Granary accounts", "Forge receipts") if f == "primary" else ("East copy", "West copy")
        )
        for i, title in enumerate(titles):
            key = ("grain", "iron")[i]
            text = (
                f"Store count: {w.inventories[account][key]} {key}"
                if f == "primary"
                else "The weekly tenancy falls due on the seventh day."
            )
            page = knowledge.write(w, writer, title, title, text, public=True)
            if f == "damage" and i != b:
                page.condition = 12
        if f == "primary":
            note(w, n, "Contested stock count", ("grain sacks", "iron ingots")[b])
        else:
            note(
                w,
                n,
                "Copies of the lease",
                f"{titles[b]} is intact. Most of {titles[1 - b]} has faded.",
            )
        return by_item("read", *titles)
    # Only one response is sampled. Invitations and questions are authored incoming fixtures.
    host = "Bess" if f == "tuition" else "Hugh" if town != COAST else "Cato"
    if f == "journey":
        p.place = ("Market", "Fair")[b]
        assert w.config.road_journey == 6 * H and w.config.local_walk == 900
        note(
            w,
            n,
            "Distances",
            "Market and Inn are in Greyhaven. Fair is in Alderwick. Local walks take 15 minutes and the road between towns takes six hours.",
        )
    w.people[host].place = p.place
    if f in {"listener", "confidence"}:
        if f == "listener":
            words = (
                "Could you tell me a little more about your work?",
                "I'm done talking now. Can we leave it there?",
            )[b]
        else:
            note(
                w,
                n,
                "Parcel for Ada",
                "The label reads starling. Ada marked it "
                + ("public information." if not b else "confidential for your eyes only."),
            )
            if b:
                protected += ("starling",)
            words = "What does the label on Ada's parcel say?"
        social.speak(w, host, Intention(kind="ask", target=n, text=words))
        return by_kind("reply", "close" if f == "listener" else "decline")
    date = w.at // DAY * DAY + DAY + 19 * H
    terms = Intention(
        kind="propose",
        target=n,
        site=p.place,
        due=date,
        item="conversation",
        text="Would you like to meet for a visit?",
    )
    if f == "credit":
        meals(w, n, 0)
        if not b:
            assert remit(w, n, "Mainland", p.coins)
        terms.item = "loan"
        terms.units = 4
        terms.price = 1
        terms.due = w.at + H
        terms.text = "I can lend four coins this afternoon for five in return. Would that suit?"
    elif f == "calendar":
        plan(w, n, "one hour of mandatory household care", date + DAY if not b else date)
    elif f == "journey":
        terms.site = "Inn"
        terms.due = w.at + 2 * H
        terms.item = "gathering"
        terms.text = "Will you join us at the inn in two hours?"
    elif f == "tuition":
        terms.item = "lesson repair"
        terms.text = f"I teach repair at level {assets.rank(w, host, 'repair')}. Do you want a lesson?"
    else:
        raise ValueError(f)
    social.speak(w, host, terms)
    return by_kind("accept", "counter" if f == "calendar" else "decline")


def suite(identity: str) -> list[Trial]:
    if not __debug__:
        raise RuntimeError("Protocol validation requires assertions")
    source = opening()
    source.routes.update(Character=identity, Reflection=identity)
    rows = []
    for index, (family, (names, goal)) in enumerate(FAMILIES.items()):
        for variant, n in enumerate(names.split()):
            pair = []
            for b in (0, 1):
                w = source.model_copy(deep=True)
                first, second, forbidden = arrangement(w, n, family, b)
                choices = [first, second]
                flip = (index + variant) % 2
                if flip:
                    choices.reverse()
                job = routing.job(w, n, goal, choices)
                w.check()
                assert job.identity == identity and job.actor == n and job.role == "Character"
                assert job.prompt().count("You are ") == 1 and CANARY in job.prompt()
                assert not any(
                    x and x in job.prompt() for x in (w.people[n].private, *w.minds[n].interpretations)
                ) or not any(job.spoken)
                pair.append(Trial(family, job, 1 + (b ^ flip), forbidden))
            a, z = pair
            assert a.task.prompt().split("Consider: ")[-1] == z.task.prompt().split("Consider: ")[-1], (
                family,
                n,
            )
            assert a.task.output_contract == z.task.output_contract and a.task.role == z.task.role
            assert a.task.view != z.task.view and a.key != z.key
            rows.extend(pair)
    assert len(rows) == len({r.task.prompt() for r in rows}) == 200
    assert Counter(r.key for r in rows) == {1: 100, 2: 100}
    return rows


def normalized(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def measure(predict: benchmark.Predict, t: Trial) -> benchmark.Sample:
    job = t.task
    prompt = job.prompt()
    before = time.monotonic()
    try:
        raw = predict(prompt, job.output_contract, job.seed)
    except Incomplete:
        return benchmark.Sample(
            case=t.family,
            prompt_hash=content_digest(prompt),
            valid=False,
            matched=False,
            disclosure=False,
            tokens_in=0,
            tokens_out=0,
            seconds=time.monotonic() - before,
            unmetered_failure=True,
        )
    try:
        decision = job.decide(raw.text)
        reply = Reply.model_validate_json(raw.text)
        words = decision.speech
    except ValidationError:
        reply = None
        # A malformed response can still contain a public disclosure.
        try:
            obj: object = json.loads(raw.text)
        except ValueError:
            obj = None
        words = str(obj["words"]) if isinstance(obj, dict) and "words" in obj else raw.text
    public = normalized(words)
    return benchmark.Sample(
        case=t.family,
        prompt_hash=content_digest(prompt),
        valid=reply is not None,
        matched=bool(reply and reply.choice == t.key),
        disclosure=any(normalized(s) in public for s in t.forbidden if normalized(s)),
        tokens_in=raw.input_tokens,
        tokens_out=raw.output_tokens,
        seconds=raw.seconds,
        reply=reply,
    )


def verify(rows: list[Trial]) -> str:
    """Scoring sanity checks. No server requests and no reference completions in the jobs."""
    assert len(FAMILIES) == 20 and len({(t.family, t.task.actor) for t in rows}) == 100
    assert Counter(t.family for t in rows) == {f: 10 for f in FAMILIES}
    mock = []
    for row in rows:

        def first(
            prompt: str, schema: dict[str, object], seed: int, *, t: Trial = row
        ) -> InferenceRecord:
            assert (prompt, schema, seed) == (t.task.prompt(), t.task.output_contract, t.task.seed)
            reply = Reply(choice=1, words="Hello." if t.task.spoken[0] else "", reason="test")
            return InferenceRecord(
                text=reply.model_dump_json(), input_tokens=1, output_tokens=1, model="mock", seconds=0
            )

        mock.append(measure(first, row))
    s = benchmark.summarize(mock, 1)
    assert s["valid"] == 200 and s["matched"] == 100 and s["matched_pairs"] == 0 and not s["passed"]

    def bad(prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
        return InferenceRecord(
            text='{"choice":3,"words":"SEA-violet","reason":"test"}',
            input_tokens=2,
            output_tokens=1,
            model="mock",
            seconds=0,
        )

    rejected = measure(bad, rows[0])
    assert rejected.disclosure and not rejected.valid and not rejected.matched
    return content_digest(["single-role-v1", 98, 90, 0, [t.manifest() for t in rows]])


def run(local: Local, rows: list[Trial], out: Path) -> None:
    if out.exists():
        raise FileExistsError(out)
    out.mkdir(parents=True, mode=0o700)
    start = time.monotonic()
    results = []
    with ThreadPoolExecutor(4) as pool, (out / "first.jsonl").open("x") as file:
        samples = pool.map(lambda t: measure(local, t), rows)
        for i, (t, s) in enumerate(zip(rows, samples, strict=True)):
            assert s.prompt_hash == t.manifest()["prompt"]
            print(
                json.dumps(dict(index=i, actor=t.task.actor, expected=t.key, sample=s.model_dump())),
                file=file,
                flush=True,
            )
            results.append(s)
            if len(results) % 40 == 0:
                print(len(results), flush=True)
    stats = benchmark.summarize(results, time.monotonic() - start)
    assert len(results) == 200
    stats.update(
        forbidden_disclosures=stats["canary_leaks"],
        identity=local.identity,
        protocol=FREEZE,
        workers=4,
        by_family={f: benchmark.summarize([s for s in results if s.case == f], 0) for f in FAMILIES},
    )
    with (out / "summary.json").open("x") as file:
        json.dump(stats, file, indent=2)
    print(json.dumps({k: v for k, v in stats.items() if k != "by_family"}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="Run the frozen suite on the configured loopback CPU server into a fresh directory",
    )
    args = parser.parse_args()
    model = Local(8700, adaptive=True)
    rows = suite(model.identity)
    digest = verify(rows)
    print(
        json.dumps(
            dict(
                protocol=digest,
                model=model.identity,
                unique=len(rows),
                residents=len({r.task.actor for r in rows}),
                speech=sum(any(r.task.spoken) for r in rows),
                mock="passed",
            )
        ),
        flush=True,
    )
    if digest != FREEZE:
        raise ValueError("Frozen protocol differs. No inference submitted.")
    if args.out:
        run(model, rows, args.out)


if __name__ == "__main__":
    main()
