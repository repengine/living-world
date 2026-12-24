"""Register witnessed opportunities on a verified daily replay before comparing matched arms."""

from __future__ import annotations

import argparse
import csv
import io
import json
import zlib
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from living_world.application import answers
from living_world.application.journal import EVENTS, Ledger
from living_world.application.library import home as campaign_home
from living_world.domain import DAY, accounts, digest
from living_world.domain.invariants import FAMILY
from living_world.domain.presence import at_home, at_service, together
from living_world.domain.state import YEAR, Command, Event, H, Invalid, World
from living_world.research.evidence import execution as execution
from living_world.research.interventions import readiness
from living_world.simulation import appeals, decisions, freight, kin, play, politics, water

FAMILIES = ("shortage", "access", "project", "authority", "household", "migration")
ARMS = ("unentered", "routine", "timely", "different", "delayed")


@dataclass(frozen=True)
class Opportunity:
    revision: int
    at: int
    town: str
    role: str
    kind: str
    family: str
    source: int
    resident: str
    other: str
    timely: str
    different: str

    def occasion(self) -> tuple[int, str, str]:
        # One invitation/hearing/illness cannot qualify many times through other witnesses.
        return (self.source, "", "") if self.source else (-self.at, self.town, self.kind)


def openings(w: World, rev: int) -> list[Opportunity]:
    result: list[Opportunity] = []

    def add(n: str, k: str, kind: str, family: str, source: int, timely: str, other: str) -> None:
        p = w.people[n]
        town = p.town
        role = (
            "chair"
            if n == w.civic.leaders[town]
            else "merchant"
            if w.economy.markets[town].delegate == n
            else "potential carrier"
            if timely.startswith(("order ", "carry ", "answer "))
            else "bystander"
            if timely.startswith("support ")
            else "resident"
        )
        result.append(Opportunity(rev, w.at, town, role, kind, family, source, n, k, timely, other))

    claimants = {
        claimant
        for estate in w.society.probate.values()
        if w.day <= estate.at + 30 and estate.heir
        for claimant in estate.claimants
    }
    for town in w.towns:
        spring = w.economy.land[town].resources["water"]
        shop = town + " market"
        m = w.economy.markets[town]

        for n in politics.eligible(w, town):
            p = w.people[n]
            if at_service(w, n, "market") and w.economy.stock[shop]["grain"] < freight.grain_target(
                w, town
            ):
                if n == m.delegate:
                    if not w.civic.service.get("grain " + town):
                        add(n, n, "grain mandate", "shortage", 0, "reserve grain", "reserve trade")
                elif n == w.civic.leaders[town]:
                    add(n, n, "grain relief", "shortage", 0, "purchase grain", "petition grain")
                elif p.coins >= freight.import_price("grain", 10) + w.civic.toll.get(town, 0):
                    add(n, n, "personal order", "shortage", 0, "order 10 grain", "order 2 grain")
            if at_service(w, n, "water") and p.labor and spring.stock < spring.limit // 4:
                options = water.water_options(w, n)
                if "carry water" in options:
                    add(n, n, "drinking water", "shortage", 0, "carry water", "conserve")
                for act in options:
                    if act.startswith(("build ", "repair ", "prospect ")):
                        add(n, n, act, "project", 0, act, "conserve")
            for o in w.civic.orders:
                if politics.entitled(w, o, n) and n in o.informed:
                    family = (
                        "authority"
                        if o.subject in {"delegate", "election", "complaint", "accounts"}
                        else "shortage"
                        if o.subject in {"grain", "water", "purchase", "relief"}
                        else "project"
                        if o.subject == "road"
                        else "access"
                    )
                    add(
                        n,
                        o.person,
                        o.subject,
                        family,
                        o.source,
                        "support " + o.person,
                        "oppose " + o.person,
                    )
            for k in p.parents + p.children + ([p.partner] if p.partner else []):
                q = w.people[k]
                if (
                    p.labor
                    and q.home == p.home
                    and together(w, n, k)
                    and q.sick_until > w.day
                    and q.illness_source
                    and q.care_day < w.day
                    and k not in w.civic.imprisoned
                ):
                    add(n, k, "care", "household", q.illness_source, "care " + k, "visit " + k)

            roof = w.economy.assets.get(p.home + " roof")
            if (
                roof
                and at_home(w, n)
                and roof.town == town
                and roof.condition <= 4
                and p.labor >= 2
                and (p.inventory.get("boards") or p.inventory.get("wood", 0) >= 2)
            ):
                add(n, n, "roof", "household", 0, "repair roof", "rest 2")
            h = w.society.lodging.get(n)
            if p.labor and h and h.consent and not (h.guardian or h.declined or h.moving or h.due):
                add(n, h.host, "move", "migration", h.consent, "move " + h.host, "rest 1")
            for claim in play.claims(w, n) if n in claimants else []:
                estate = w.society.probate[claim]
                if p.coins > 0 and estate.coin >= 2 and estate.heir not in w.civic.imprisoned:
                    add(
                        n,
                        estate.heir,
                        "estate",
                        "access",
                        estate.event,
                        "contest " + claim,
                        "give 1 coins " + estate.heir,
                    )
    for a in w.society.offers:
        n, k = a.target, a.actor
        if (
            not a.accepted
            and together(w, n, k)
            and w.people[n].labor
            and (a.kind not in FAMILY or kin.eligible(w, k, n, a.kind, a.item))
        ):
            category = (
                "household" if a.kind in FAMILY else "project" if a.kind == "project" else "social"
            )
            add(n, k, a.kind, category, a.event, "accept " + k, "decline " + k)
    for r in w.appeals.values():
        for n in r.witnesses:
            if (
                appeals.present(w, r, n)
                and n not in r.refused
                and w.people[n].labor
                and (
                    water.available(w, r.town)
                    if r.item == "water"
                    else accounts.available(w, n, r.item) >= r.amount
                )
            ):
                group = "household" if w.people[n].home == w.people[r.person].home else "shortage"
                add(
                    n,
                    r.person,
                    "appeal " + r.item,
                    group,
                    r.source,
                    f"answer {r.amount} {r.item} {r.person}",
                    "refuse " + r.person,
                )
    return result


def register(
    a: Ledger, parent: str, count: int, through: int | None
) -> tuple[list[Opportunity], dict[str, object]]:
    last, w = a.load(parent, through)
    if w.player or count < 1:
        raise Invalid("Use an autonomous prefix and a positive case count.")
    available: list[Opportunity] = []
    excluded: list[dict[str, object]] = []
    witnessed: dict[int, set[str]] = {}
    previous: set[tuple[str, str, str]] = set()

    def census(world: World, rev: int) -> None:
        current: set[tuple[str, str, str]] = set()
        options = openings(world, rev)
        ids = {o.source for o in options if o.source and o.source not in witnessed}
        if ids:
            witnessed.update((e.number, set(e.audience)) for e in world.events if e.number in ids)
        for c in options:
            state = (c.resident, c.town, c.kind)
            if not c.source:
                current.add(state)
                if state in previous:
                    # An uninterrupted run of the same observed condition is a single opening.
                    continue
            if c.source and c.source not in witnessed:
                rows = a.history(parent, before=c.source + 1, limit=1)
                witnessed[c.source] = (
                    set(rows[0].audience) if rows and rows[0].number == c.source else set()
                )
            if c.source and c.resident not in witnessed[c.source]:
                reason = "unwitnessed"
            elif not freight.present(world, c.town, c.resident):
                reason = "unavailable adult"
            elif c.resident in world.tasks:
                reason = "occupied"
                current.discard(state)
            else:
                available.append(c)
                continue
            excluded.append({"reason": reason, **asdict(c)})
        previous.clear()
        previous.update(current)

    if a.replay(parent, through=last, observe_day=census) != last:
        raise Invalid("The plan must cover the complete prefix.")
    cases: list[Opportunity] = []
    chosen: set[tuple[int, str, str]] = set()
    families: Counter[str] = Counter()
    towns: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    actors: Counter[str] = Counter()
    dates: Counter[int] = Counter()

    # Screen only the candidates needed for this sample. Untested entries
    # remain candidates, never evidence of an executable pair of choices.
    while len(cases) < count:
        options = [o for o in available if o.occasion() not in chosen]
        if not options:
            break
        c = min(
            options,
            key=lambda o: (
                families[o.family],
                o.family not in FAMILIES,
                towns[o.town],
                roles[o.role],
                kinds[o.kind],
                dates[o.at],
                actors[o.resident],
                o.at,
                o.source,
                o.resident,
            ),
        )
        preview = a.preview(parent, c.at)
        if preview.base != c.revision:
            raise Invalid("The opportunity no longer matches its origin.")
        screened = True
        for label, action in (("timely", c.timely), ("different", c.different)):
            status, reason = readiness(preview.state, c.resident, action)
            if status != "ready":
                excluded.append({"reason": f"{label} {status}: {reason}", **asdict(c)})
                available.remove(c)
                screened = False
                break
        if not screened:
            continue
        cases.append(c)
        chosen.add(c.occasion())
        families[c.family] += 1
        towns[c.town] += 1
        roles[c.role] += 1
        kinds[c.kind] += 1
        actors[c.resident] += 1
        dates[c.at] += 1
    return cases, dict(
        parent=parent,
        through=last,
        hash=digest(w),
        seed=w.seed,
        local=w.local,
        requested=count,
        selected=[asdict(c) for c in cases],
        gaps=sorted(set(FAMILIES) - set(families)),
        eligible=[asdict(c) for c in cases],
        unscreened=[asdict(c) for c in available if c not in cases],
        excluded=excluded,
    )


def observation(w: World, c: Opportunity) -> dict[str, object]:
    p = w.people[c.other]
    q = w.people[c.resident]
    b = p.bonds.get(q.name)
    return dict(
        at=w.at,
        day=w.day,
        weather=w.weather,
        places=[(x.town, x.site, x.away, x.name in w.travel) for x in (p, q)],
        hunger=(p.hunger, q.hunger),
        thirst=(p.thirst, q.thirst),
        intake={
            x.name: {
                "day": meal.day,
                "eaten": meal.eaten,
                "missed": meal.missed,
                "drank": meal.drank,
                "required": meal.required,
            }
            for x in (p, q)
            if (meal := w.economy.exposures.get(x.name)) and meal.day == w.day
        },
        grain=w.economy.stock[c.town + " market"]["grain"],
        prices=w.economy.markets[c.town].prices,
        delegate=w.economy.markets[c.town].delegate,
        water=w.economy.land[c.town].resources["water"].stock,
        works={
            k: (v.remaining, v.condition, v.stored)
            for k, v in w.economy.projects.items()
            if k.startswith(c.town + " ")
        },
        stocks=[(x.inventory.get("grain", 0), w.economy.jar.get(x.name, 0), x.labor) for x in (p, q)],
        alive=sum(x.alive for x in w.people.values()),
        relationship=(b.trust, b.resentment, b.affection, b.obligation) if b else (0, 0, 0, 0),
        assets=(p.coins, q.coins, p.inventory.get("food", 0), q.inventory.get("food", 0)),
        household=(
            p.home,
            q.home,
            p.partner,
            q.partner,
            len(p.children),
            len(q.children),
            bool(p.pregnancy),
            bool(q.pregnancy),
        ),
        business=[
            (a.actor, a.target, a.kind, bool(a.accepted))
            for a in w.society.offers
            if {a.actor, a.target} == {p.name, q.name}
        ],
        hearing=[
            (c.resident in o.support, c.resident in o.opposition)
            for o in w.civic.orders
            if o.source == c.source
        ],
        health=(p.health, q.health),
        shelter=w.economy.assets[p.home + " roof"].condition if p.home in w.economy.homes else None,
        livelihood=(p.work, q.work),
        life=(p.alive, q.alive),
        probate=[
            (k, e.ruling, e.contested_by)
            for k, e in w.society.probate.items()
            if c.resident in e.claimants and c.other == e.heir
        ],
        rights=(w.civic.custody, w.civic.construction, w.civic.rate, w.civic.leaders),
        public=(w.society.births, w.society.projects, w.society.unions),
    )


class Matched:
    """Only exact input keys can qualify. The caller independently authorizes local misses."""

    def __init__(self, a: Ledger, parent: str, c: Opportunity, days: int) -> None:
        self.saved: dict[str, answers.Receipt] = {}
        self.collect(a, parent, c.revision, c.at + max(days * DAY, 2 * H))

    def collect(self, a: Ledger, line: str, start: int = 0, end: int | None = None) -> None:
        with a.connect() as db:
            for row in db.execute(
                "SELECT replies,at FROM frames WHERE line=? AND rev>? ORDER BY rev", (line, start)
            ):
                self.saved.update(answers.parse(row["replies"]))
                if end is not None and row["at"] >= end:
                    break

    def lookup(self, q: decisions.Question) -> answers.Receipt | None:
        return self.saved.get(q.key())

    def ask(self, q: decisions.Question) -> answers.Receipt:
        answer = answers.request(q)
        answer.answer(q)
        self.saved[q.key()] = answer
        return answer


def horizons(at: int, days: int) -> dict[str, int]:
    targets = {"immediate": at + 2 * H}
    day = at // DAY
    next_season = next(d for d in (91, 182, 273, YEAR) if d > day % YEAR)
    wait = next_season - day % YEAR
    targets.update({str(d): at + d * DAY for d in (7, 30, 90, 365) if d <= days})
    if wait <= days:
        targets["next season"] = at + wait * DAY
    return dict(sorted(targets.items(), key=lambda t: t[1]))


def intervention(events: list[Event], resident: str, at: int) -> tuple[int, str]:
    attempts = [
        e for e in events if e.kind in {"attempt", "journey"} and e.actor == resident and e.at == at
    ]
    refusals = [e for e in events if e.kind == "declined" and e.counterparty == resident and e.at == at]
    if not attempts and len(refusals) == 1:
        return 0, execution(events, refusals[0].number)
    if len(attempts) != 1 or refusals:
        raise Invalid("Expected exactly one intervention attempt at the registered time.")
    number = attempts[0].number
    return number, execution(events, number)


def branch(
    a: Ledger, parent: str, line: str, c: Opportunity, arm: str, days: int, resume: bool
) -> dict[str, object]:
    """Accept only a prefix of the registered command stream, including pending work."""
    if arm not in ARMS or days < 0 or (arm == "delayed" and days == 0):
        raise Invalid("Unknown study arm or horizon.")
    entered = arm != "unentered"
    action = {"timely": c.timely, "different": c.different, "delayed": c.timely}.get(arm, "")
    act_at = c.at + DAY if arm == "delayed" else c.at
    preview = a.preview(parent, c.at)
    if preview.base != c.revision or c.resident not in preview.state.living():
        raise Invalid("Study origin changed.")
    if line not in a.lines():
        if entered:
            a.enter(parent, line, c.resident, at=c.at)
        else:
            a.fork(parent, line, at=c.at)
    elif not resume:
        raise Invalid("Branch exists. Use a fresh prefix or resume the exact same plan.")
    else:
        a.replay(line)
    origin = int(preview.advance is not None)
    rev = origin + int(entered)
    with a.connect() as db:
        if tuple(db.execute("SELECT parent,base FROM lines WHERE name=?", (line,)).fetchone()) != (
            parent,
            c.revision,
        ):
            raise Invalid("Study ancestry changed.")
        saved = {
            r["rev"]: Command.model_validate_json(r["cmd"])
            for r in db.execute(
                "SELECT rev, cmd FROM frames WHERE line=? AND rev>0 ORDER BY rev", (line,)
            )
        }
        pending = db.execute("SELECT rev, cmd FROM pending WHERE line=?", (line,)).fetchone()
    if (
        origin
        and saved.get(1) != preview.advance
        or digest(a.load(line, origin)[1]) != digest(preview.state)
    ):
        raise Invalid("Study prefix changed.")
    if entered and saved.get(rev) != Command(kind="enter", target=c.resident):
        raise Invalid("Unexpected viewpoint.")
    if pending and pending["rev"] != len(saved):
        raise Invalid("Stale pending work.")
    _, w = a.load(line, rev)
    if w.at != c.at or w.player != (c.resident if entered else ""):
        raise Invalid("Unexpected entry.")
    serial = w.serial
    authorized = not entered
    attempted = False
    result = "no intervention"
    attempt_id = 0
    unavailable = ""
    targets = horizons(c.at, days)
    while True:
        expected: Command | None = None
        if not authorized:
            expected = Command(kind="order", text="authorize routines")
        elif w.people[c.resident].alive:
            if action and not attempted and w.at == act_at:
                status, reason = readiness(w, c.resident, action)
                if status == "unavailable":
                    unavailable = reason
                    attempted = True
                    result = "unavailable"
                    continue
                expected = Command(kind="action", text=action)
            else:
                ends = [t for t in targets.values() if t > w.at]
                if action and not attempted:
                    if w.at > act_at:
                        raise Invalid("Missed intervention.")
                    ends.append(act_at)
                if ends:
                    expected = Command(kind="wait" if entered else "advance", until=min(ends))
        if expected is None:
            if rev < len(saved) or pending:
                raise Invalid("Extra command after the registered endpoint.")
            break
        before = w.at
        if rev + 1 in saved:
            if saved[rev + 1] != expected:
                raise Invalid("Recorded command does not match the registered arm.")
            rev, w = a.load(line, rev + 1)
        else:
            if pending and Command.model_validate_json(pending["cmd"]) != expected:
                raise Invalid("Pending command does not match the registered arm.")
            rev, w = a.run(line, None if pending else expected, expected=rev)
            pending = None
        if expected.kind == "order":
            if not w.routines or w.at != c.at:
                raise Invalid("Routine care was not authorized at entry.")
            authorized = True
        elif expected.kind == "action":
            attempted = True
            with a.connect() as db:
                blob = db.execute(
                    "SELECT events FROM frames WHERE line=? AND rev=?", (line, rev)
                ).fetchone()[0]
            attempt_id, result = intervention(
                EVENTS.validate_json(zlib.decompress(blob)), c.resident, act_at
            )
        elif not before < w.at <= expected.until:
            raise Invalid("Unmatched advance.")
        elif attempt_id and result == "pending":
            # A warning may have stopped the action command before the physical deadline.
            with a.connect() as db:
                blob = db.execute(
                    "SELECT events FROM frames WHERE line=? AND rev=?", (line, rev)
                ).fetchone()[0]
            result = execution(EVENTS.validate_json(zlib.decompress(blob)), attempt_id)
    observations: dict[str, object] = {}
    row: dict[str, object] = {
        "arm": arm,
        "origin": digest(preview.state),
        "occasion": asdict(c),
        "line": line,
        "action": action if attempted else "",
        "observations": observations,
        "attempt": attempt_id or None,
        "unavailable": unavailable,
        "outcome": result if attempted or not action else "died before attempt",
    }
    for label, end in targets.items():
        if w.at < end:
            break
        current = w if w.at == end else a.load(line, a.checkpoint_at(line, end))[1]
        if current.at != end:
            raise Invalid("Unmatched observation time.")
        if label == "immediate":
            row["visible_events"] = [
                (e.at, e.actor, e.kind, e.changes)
                for e in a.history(
                    line,
                    viewer=c.resident,
                    before=current.serial + 1,
                    limit=max(1, current.serial - serial),
                )
                if e.number > serial
            ]
        if not current.people[c.resident].alive:
            break
        observations[label] = observation(current, c)
    if not w.people[c.resident].alive:
        row["death_detected_by"] = w.at
    row["verified"] = a.replay(line)
    row["cost"] = a.usage(line)
    return row


def contrasts(rows: list[dict[str, object]]) -> dict[str, object]:
    """A matched difference, never a claim that every recorded result was beneficial."""
    arms = {str(r["arm"]): r for r in rows}
    if len(arms) != len(rows) or "routine" not in arms:
        raise Invalid("Use distinct arms with a routine control.")
    control = arms["routine"]
    if not control.get("origin") or any(
        r.get("origin") != control["origin"]
        or r.get("occasion") != control["occasion"]
        or r.get("verified") is None
        for r in rows
    ):
        raise Invalid("Compare verified arms of a single occasion and origin only.")
    baseline = control["observations"]
    if not isinstance(baseline, dict):
        raise Invalid("No control observations.")
    comparison: dict[str, object] = {}
    for arm, row in arms.items():
        if arm == "routine":
            continue
        observed = row["observations"]
        if not isinstance(observed, dict):
            raise Invalid("No observations.")
        changes: dict[str, object] = {}
        for label, prior in baseline.items():
            if label not in observed:
                continue
            current = observed[label]
            if (
                not isinstance(prior, dict)
                or not isinstance(current, dict)
                or current.get("at") != prior.get("at")
            ):
                raise Invalid("Mismatched observation times.")
            changes[label] = {
                k: {"routine": v, "observed": current[k]}
                for k, v in prior.items()
                if k in current and current[k] != v
            }
        comparison[arm] = {
            "outcome": row["outcome"],
            "compared_with": "routine",
            "differences": changes,
        }
    return comparison


def publish(path: Path, contents: str) -> None:
    if path.exists():
        if path.read_text() != contents:
            raise Invalid("Study plan changed. Choose a fresh prefix and output path.")
    else:
        with path.open("x") as stream:
            stream.write(contents)


def export_register(plan: dict[str, object]) -> str:
    """Compact public register for synthetic, offline studies only."""
    if plan["local"]:
        raise Invalid("Keep personal histories and local decisions private.")
    data = io.StringIO()
    rows = csv.writer(data, lineterminator="\n")
    fields = list(Opportunity.__annotations__)
    rows.writerow(["selected", "screen", *fields])
    selected = plan["selected"]
    assert isinstance(selected, list)
    for group in ("eligible", "unscreened", "excluded"):
        cases = plan[group]
        assert isinstance(cases, list)
        for case in cases:
            rows.writerow(
                [
                    selected.index(case) + 1 if case in selected else "",
                    case.get("reason", group),
                    *[case[k] for k in fields],
                ]
            )
    return data.getvalue()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=campaign_home())
    p.add_argument("--line", required=True)
    p.add_argument("--prefix", default="adapt-play")
    p.add_argument("--count", type=int, default=12)
    p.add_argument("--days", type=int, choices=(0, 7, 30, 90, 365), default=365)
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--through", type=int)
    p.add_argument("--list", action="store_true")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--allow-local", action="store_true")
    p.add_argument("--manifest", type=Path)
    p.add_argument("--register", type=Path, help="Public CSV of screened offline cases")
    args = p.parse_args()
    a = Ledger(args.home)
    cases, plan = register(a, args.line, args.count, args.through)
    arms = tuple(arm for arm in ARMS if args.days or arm != "delayed")
    plan.update(days=args.days, prefix=args.prefix, arms=arms, delay_seconds=DAY)
    path = args.manifest or args.home / (args.prefix + ".json")
    if not args.prefix.isidentifier() and not args.prefix.replace("-", "_").isidentifier():
        p.error("Use a plain prefix.")

    manifest = json.dumps(plan, sort_keys=True, indent=2)
    publish(path, manifest)
    if args.register:
        publish(args.register, export_register(plan))
    print(json.dumps(dict(manifest=str(path), cases=plan["selected"], gaps=plan["gaps"])), flush=True)
    if args.list:
        return
    if len(cases) < args.count:
        p.error("Insufficient distinct openings. See exclusions and gaps.")
    if plan["local"] and not args.allow_local:
        p.error("Authorize new local inference explicitly.")
    for i, c in enumerate(cases, 1):
        if i < args.first:
            continue
        match = Matched(a, args.line, c, args.days)
        siblings = Ledger(args.home, match.ask, cached=match.lookup)
        common = list(horizons(c.at, args.days))
        results: list[dict[str, object]] = []
        for arm in arms:
            line = f"{args.prefix}-{i}-{arm}"
            if args.resume:
                match.collect(a, line)
            row = branch(siblings, args.line, line, c, arm, args.days, args.resume)
            results.append(row)
            row["index"] = i
            observations = row["observations"]
            assert isinstance(observations, dict)
            common = [k for k in common if k in observations]
            print(json.dumps(row), flush=True)
        print(
            json.dumps(
                {
                    "index": i,
                    "last_common": common[-1] if common else "entry",
                    "comparisons": contrasts(results),
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
