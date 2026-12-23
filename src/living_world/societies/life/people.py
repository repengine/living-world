"""What a particular person wants, notices and is prepared to do."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from pydantic import Field

from ...domain import DAY, Invalid, Record
from ..living.world import Project
from ..region.life import habit
from ..region.state import SPECIES, H
from . import social
from .contracts import Intention, Opportunity

if TYPE_CHECKING:
    from .world import World

Scale = Annotated[int, Field(ge=0, le=100)]


class Traits(Record):
    diligence: Scale = 50
    sociability: Scale = 50
    ambition: Scale = 50
    honesty: Scale = 50
    risk: Scale = 50
    curiosity: Scale = 50
    pride: Scale = 50
    loyalty: Scale = 50
    independence: Scale = 50
    empathy: Scale = 50


class Aptitude(Record):
    coordination: Scale = 50
    strength: Scale = 50
    perception: Scale = 50
    reasoning: Scale = 50
    memory: Scale = 50
    creativity: Scale = 50


class Individual(Record):
    traits: Traits = Traits()
    aptitude: Aptitude = Aptitude()
    pastime: str = "walk"
    value: str = "a quiet home"
    health: Scale = 100
    pain: Scale = 0
    injury: Scale = 0
    illness: Scale = 0
    exposure: Scale = 0
    stress: Scale = 0
    needs: dict[str, int] = {}
    mood: str = "settled"
    habits: dict[str, int] = {}
    last_action: str = ""
    review: int = 0
    reconsider: int = 0
    last_topic: str = ""
    last_contact: int = 0
    last_leisure: int = 0
    last_damage: int = 0
    preference: str = ""
    seeking: str = ""
    seek_until: int = 0
    danger: int = 0
    last_shared: dict[str, int] = {}
    interpretations: list[str] = []


def enroll(w: World, n: str) -> None:
    w.minds[n] = Individual(review=w.at + 5 * DAY)
    _start(w, n)


def _start(w: World, n: str) -> None:
    m = w.minds[n]
    a = m.traits
    m.needs = dict(
        belonging=a.sociability // 3,
        solitude=(100 - a.sociability) // 3,
        attachment=a.loyalty // 3,
        curiosity=a.curiosity // 4,
        novelty=a.curiosity // 5,
        recognition=a.pride // 4,
        autonomy=a.independence // 4,
        security=15,
        purpose=a.ambition // 4,
        competence=a.diligence // 5,
        recreation=12,
    )


def initialize(w: World) -> None:
    for row in Path(__file__).with_name("traits.txt").read_text().splitlines()[1:]:
        n, traits, apt, pastime, value = row.split("|")
        if n not in w.people:
            continue
        w.minds[n] = Individual(
            traits=Traits.model_validate(
                dict(zip(Traits.model_fields, map(int, traits.split()), strict=True))
            ),
            aptitude=Aptitude.model_validate(
                dict(zip(Aptitude.model_fields, map(int, apt.split()), strict=True))
            ),
            pastime=pastime,
            value=value,
            review=w.people[n].next_review,
        )
        _start(w, n)


def _bound(x: int) -> int:
    return max(0, min(100, x))


def _body(w: World, n: str, doing: str) -> None:
    p, m = w.people[n], w.minds[n]
    species = SPECIES[p.species]
    rest = doing in {"sleep", "rest"}
    p.fatigue = max(0, p.fatigue + (-3 if doing == "sleep" else -1 if rest else 1))
    p.hunger += 1
    p.thirst += 1
    if doing == "eat":
        if p.food:
            p.food -= 1
            w.consumption += 1
            p.hunger = 0
            p.last_meal = w.at
        else:
            p.shortfalls += 1
            w.emit(n, "missed meal", f"{n} has no food left.")
    if not p.destination and doing in {"wash", "eat", "chores"}:
        p.water = 3
    if p.thirst >= species.water // 2 and p.water and doing != "sleep":
        p.water -= 1
        p.thirst = 0
    weather = w.weather[w.sites[p.place]]
    exposed = (
        doing in {"walk", "travel", "fishing", "garden"}
        or doing == "work"
        and p.place in {"Boats", "Quay", "Fields", "Crofts"}
    )
    m.exposure = _bound(
        m.exposure + ({"storm": 14, "rain": 6, "wind": 3}.get(weather, -2) if exposed else -8)
    )
    m.injury = max(0, m.injury - int(rest))
    m.illness = _bound(
        max(30 if p.sick_until > w.at else 0, m.illness + (4 if m.exposure > 65 else -2 if rest else 0))
    )
    m.pain = _bound(max(m.injury, m.illness // 2, m.exposure // 2, m.pain - 2))
    risks = {
        "hunger": p.hunger - 48,
        "dehydration": 2 * (p.thirst - 24),
        "exhaustion": p.fatigue - 2 * species.fatigue,
        "exposure": m.exposure - 75,
        "illness": m.illness - 75,
        "injury": m.injury - 75,
    }
    threat = max(risks, key=lambda k: risks[k])
    if risks[threat] > 0:
        if not m.danger:
            m.danger = w.emit(n, "danger", f"{n} risks death from {threat} without relief.")
            return
        damage = min(m.health, 1 + risks[threat] // 12 + int(p.age >= species.elder))
        m.health -= damage
        m.last_damage = w.emit(
            n,
            "harm",
            f"{threat} costs {n} {damage} health.",
            causes=[m.danger],
            changes={"health": -damage},
        )
        if not m.health:
            p.alive = False
            w.emit(n, "death", f"{n} died from {threat}.", causes=[m.last_damage])
    else:
        m.danger = 0
        if rest and p.hunger < 12 and p.thirst < species.water:
            m.health = _bound(m.health + 1)


def hourly(w: World, n: str, doing: str) -> None:
    """Track deficits. Activity has independent effects on each pressure."""
    p, m = w.people[n], w.minds[n]
    if not p.alive:
        return
    _body(w, n, doing)
    a = m.traits
    solo = doing in {
        "walk",
        "fishing",
        "garden",
        "draw",
        "puzzle",
        "carving",
        "song",
        "stories",
        "games",
        "pastime",
        "perform",
    }
    leisure = solo or doing in {"gather", "meet"}
    work = doing in {"work", "repair", "study", "chores"}
    awake = doing != "sleep"
    new = doing != m.last_action and m.habits.get(doing, 0) < 4
    pressure = dict(
        belonging=int(awake and w.at - m.last_contact >= 2 * H) * (1 + int(a.sociability > 65)),
        attachment=int(
            awake and w.at - m.last_contact >= 4 * H and (a.loyalty > 65 or w.at // H % 2 == 0)
        ),
        solitude=-10
        if solo
        else -2
        if not awake
        else int(doing in {"gather", "work", "meet"}) * (1 + int(a.sociability < 45)),
        curiosity=-14
        if doing in {"study", "read", "experiment"}
        else -5
        if leisure
        else int(awake and (a.curiosity > 75 or w.at // H % 2 == 0)),
        novelty=-9
        if new or doing in {"meet", "experiment"}
        else -6
        if (leisure or doing == "study") and doing != m.last_action
        else int(awake and a.curiosity > 45 and w.at // H % 2 == 0),
        recreation=-17 if leisure else int(awake) * (1 + int(work)),
        purpose=-4 if work else int(awake and a.ambition > 40),
        competence=-3 if work else int(awake and a.diligence > 60),
        recognition=-4 if doing in {"meet", "study"} else int(work and a.pride > 65),
        autonomy=-12 if leisure else int(work and a.independence > 55),
        security=4 if not p.food or p.hunger >= 18 or m.health < 65 else -2 if p.food >= 3 else 0,
    )
    for key, amount in pressure.items():
        m.needs[key] = _bound(m.needs[key] + amount)
    burden = (
        sum(v >= 75 for v in m.needs.values()) + int(p.hunger > 15) + int(p.fatigue > 18) + m.pain // 25
    )
    m.stress = _bound(m.stress + min(burden, 5) - (4 if not awake or leisure else 1))
    m.mood = (
        "distressed"
        if m.danger or m.stress >= 70
        else "in pain"
        if m.pain > 30
        else "hungry"
        if p.hunger >= 12
        else "weary"
        if p.fatigue >= 17
        else "lonely"
        if m.needs["belonging"] >= 70
        else "restless"
        if m.needs["novelty"] >= 75
        else "content"
        if leisure and m.stress < 20
        else "settled"
    )
    w.lives[n].mood = m.mood


def _routine(w: World, n: str) -> str:
    k = habit(w.people[n], w.at // H % 24)
    return "eat" if k in {"breakfast", "lunch", "supper"} else k


def _plans(w: World, n: str) -> list[Project]:
    return sorted((p for p in w.lives[n].plans if p.stage == "open"), key=lambda p: p.due)


def _review(w: World, n: str) -> bool:
    return w.minds[n].review <= w.at or any(p.due <= w.at for p in _plans(w, n))


def attention(w: World, n: str) -> str:
    """Only the owner of a private contribution may make it."""
    p, m = w.people[n], w.minds[n]
    if n == w.player or not social.awake(w, n):
        return ""
    t = social.inbox(w, n)
    if t:
        return f"{t.action.kind} from {t.actor}"
    k = _routine(w, n)
    if m.seeking and w.at < m.seek_until and social.recruiter(w, n, m.seeking):
        return "follow up your search for " + m.seeking
    if k == "sleep" or w.at < m.reconsider:
        return ""
    if (
        m.danger
        or p.hunger >= 16
        or p.wage_due >= 5
        or m.stress > 65
        or (not p.food and n in w.material.shortfalls)
    ):
        return "danger, deprivation or arrears"
    if _review(w, n):
        return "review your plans and recent experience"
    if (
        k == "eat"
        and p.place == p.home
        and m.traits.sociability >= 80
        and m.needs["attachment"] >= 24
        and social.present(w, n)
    ):
        return "a shared meal at home, a chance to talk or eat in peace"
    if (
        k == "leisure"
        and w.at - m.last_contact >= 3 * H
        and (m.needs["belonging"] + m.traits.sociability >= 116 or m.needs["attachment"] >= 80)
        and social.present(w, n)
    ):
        return "company or time alone"
    return ""


def considered(w: World, n: str, action: Intention) -> None:
    """Using a private opportunity once does not authorize any speech."""
    p, m = w.people[n], w.minds[n]
    t = social.inbox(w, n)
    if t and action.kind not in social.RESPONSES:
        t.considered = True
    m.reconsider = w.at + (6 * H if m.danger or p.hunger >= 16 else DAY)
    if m.review <= w.at:
        p.reviews += 1
        m.review = w.at + (10 - m.traits.ambition // 20) * DAY
        p.next_review = m.review
    m.last_topic = action.kind
    if action.kind != "travel":
        m.seeking = ""
    if action.reason:
        m.interpretations = (m.interpretations + [action.reason])[-3:]


def options(w: World, n: str, private: bool = True) -> list[Opportunity]:
    """Only the resident's calendar, current setting and known relationships enter here."""
    p, m = w.people[n], w.minds[n]
    if not p.alive or p.destination:
        return []
    hour = w.at // H % 24
    routine = _routine(w, n)
    span = min((h for h in p.habits if h > hour), default=24) - hour
    for a in social.appointments(w, n):
        if a.terms.due > w.at:
            lead = H if w.sites[a.terms.site] == w.sites[p.place] else w.config.road_journey
            span = min(span, max(1, (a.terms.due - w.at - lead) // H))
    local = p.home if w.sites[p.place] == w.sites[p.home] else p.place
    choices = [Opportunity(kind="rest", site=local, familiar=True)]
    if routine == "sleep" or p.fatigue >= 16:
        choices.append(Opportunity(kind="sleep", site=local, hours=span, familiar=True))
    if routine == "eat" and p.last_meal != w.at or p.hunger >= 14 and p.food:
        choices.append(Opportunity(kind="eat", site=p.place, familiar=True))
    if routine == "work" and p.standing and w.sites[p.shift] == w.sites[p.place]:
        choices.append(Opportunity(kind="work", site=p.shift, hours=span, familiar=True))
    if routine in {"study", "wash", "chores"} or p.thirst >= 10:
        choices.append(
            Opportunity(
                kind="wash" if p.thirst >= 10 else routine, site=local, hours=span, familiar=True
            )
        )
    if routine == "leisure" or m.needs["recreation"] >= 80:
        home = w.homes.get(w.lives[n].household)
        venue = home.gathering if home and w.sites[home.gathering] == w.sites[p.place] else p.place
        choices.extend(
            [
                Opportunity(
                    kind=m.pastime,
                    site=p.shift
                    if m.pastime == "fishing" and w.sites[p.place] == w.sites[p.shift]
                    else local,
                    familiar=True,
                ),
                Opportunity(kind="gather", site=venue, familiar=True),
                Opportunity(kind="study", site=local, familiar=True),
            ]
        )
    choices += social.options(w, n, private)
    if private and p.age >= 18 and not social.inbox(w, n):
        seeking = (
            p.wage_due
            or p.hunger >= 12
            or p.work == "traveler"
            or m.needs["novelty"] + m.traits.ambition > 120
            or any(x.peer for x in _plans(w, n))
        )
        for aim, site in social.POSTS.items():
            if site not in w.sites or site in {p.place, p.shift, p.home}:
                continue
            if aim.startswith("lodging"):
                if p.home and w.sites[p.home] == w.sites[p.place] or w.sites[site] != w.sites[p.place]:
                    continue
            elif not seeking or p.employment:
                continue
            choices.append(
                Opportunity(kind="travel", site=site, item=aim, reason="Seek terms in person")
            )
        if w.sites[p.home] != w.sites[p.place]:
            choices.append(Opportunity(kind="travel", site=p.home, item="return home", familiar=True))
    if (
        not private
        and w.sites[p.home] != w.sites[p.place]
        and routine == "work"
        and w.sites[p.shift] != w.sites[p.place]
        and w.at >= m.seek_until
        and not social.appointments(w, n)
    ):
        choices.append(
            Opportunity(kind="travel", site=p.home, item="return home", familiar=True, score=80)
        )
    if private and _review(w, n):
        plans = _plans(w, n)
        choices.append(Opportunity(kind="reflect", owner="social", item=w.lives[n].wish or m.value))
        for activity in (m.pastime, "gather", "study"):
            if activity != m.preference:
                choices.append(
                    Opportunity(
                        kind="routine",
                        owner="social",
                        item=activity,
                        reason="When free and well rested",
                    )
                )
        if plans:
            choices.extend(
                Opportunity(kind=k, owner="social", item=plans[0].aim, cause=plans[0].origin)
                for k in ("postpone", "abandon")
            )
    return choices


def _score(w: World, n: str, a: Opportunity, routine: str) -> Opportunity:
    p, m = w.people[n], w.minds[n]
    t, d = m.traits, m.needs
    k = a.kind
    risk = trait = need = relation = material = 0
    if k == "eat":
        need = min(120, p.hunger * 6) + p.thirst
        if not p.food:
            need = min(need, 15)
    elif k in {"sleep", "rest"}:
        need = max(0, p.fatigue - 12) * 6 + m.pain + (100 - m.health) // 2
        need += max(0, m.stress - 50)
    elif k == "wash":
        need = p.thirst * 6
    elif k in {"work", "chores", "repair", "study", "experiment", "read"}:
        need = (d["purpose"] + d["competence"]) // 9
        trait = t.diligence // 5
        if k in {"study", "read", "experiment"}:
            need += d["curiosity"] // 4
            trait = t.curiosity // 6
        if k == "work":
            material = 15 if p.food < 4 else 0
            risk += min(40, p.wage_due)
    elif k == "buy":
        need = (p.hunger * 4 if not p.food else 0) + d["security"] // 3
    elif k == m.pastime:
        need = (d["solitude"] + d["autonomy"] + d["recreation"]) // 3
        trait = (100 - t.sociability) // 3 + 8
    elif k in social.SPEECH | {"gather"}:
        need = (d["belonging"] + d["attachment"] + d["recognition"]) // 3
        trait = t.sociability // 3
        if k == "decline":
            trait = t.independence // 6
        if k == "reply":
            trait += t.empathy // 5
        if k == "follow up":
            trait += t.curiosity // 10
        if k == "gather" and p.place == a.site:
            trait -= 15
    elif k in {"steal", "desert", "divert"}:
        need = d["security"] + p.hunger * 2
        risk = t.honesty + t.loyalty // 2 + 100 - t.risk
    elif k == "travel" and a.item in social.POSTS:
        trait = (t.ambition + t.risk) // 5
        need = (d["purpose"] + d["novelty"] + d["security"]) // 5
        risk = t.loyalty // 6
    elif k == "reflect":
        trait = t.ambition // 4
    if a.target in w.people:
        b = social.impression(w, n, a.target)
        relation = (b.trust + b.affection + b.respect - b.resentment) // 3 + int(
            a.target in p.ties
        ) * t.loyalty // 8
        if k == "decline":
            relation = -relation
    if k not in {"rest", "sleep", "eat", "wash"}:
        risk += m.pain // 2 + max(0, p.fatigue - 14) * 4
        if w.weather[w.sites[p.place]] == "storm" and k in {
            "travel",
            "fishing",
            "walk",
            "garden",
            "gather",
        }:
            risk += (100 - t.risk) // 2
    cost = a.price + max(0, a.hours - 1)
    if a.site and a.site != p.place:
        cost += 4 if w.sites[a.site] == w.sites[p.place] else 28
    context = 64 if k == routine else 0
    if routine == "leisure" and k == m.preference and p.fatigue < 16 and p.hunger < 10 and not m.pain:
        context += 24
    if k in social.RESPONSES:
        context = 85
    if k == "meet":
        context = 155 + t.loyalty // 5
    if k == "sleep" and routine == "sleep":
        context = 110
    if k == "eat" and routine == "eat":
        context = 105
    repeat = min(8, m.habits.get(k, 0))
    if k in {m.pastime, "gather", "study"} and m.last_action == k:
        repeat -= 12 + d["novelty"] // 3
    parts = dict(
        baseline=a.score,
        need=need,
        trait=trait,
        relationship=relation,
        material=material,
        calendar=context,
        inertia=repeat,
        cost=-cost,
        risk=-risk,
    )
    return a.model_copy(update={"components": parts, "score": sum(parts.values())})


def rank(w: World, n: str, choices: list[Opportunity]) -> list[Opportunity]:
    routine = _routine(w, n)
    return sorted((_score(w, n, x, routine) for x in choices), key=lambda x: -x.score)


def context(w: World, n: str, *, private: bool = True) -> str:
    m = w.minds[n]
    p = w.people[n]
    t = social.inbox(w, n)
    deficit = sorted(m.needs, key=lambda k: (-m.needs[k], k))[:3]
    plans = _plans(w, n)
    commitments = [
        f"{paired.terms.item} with {social.paired(paired, n)} at {paired.terms.site}, day {1 + paired.terms.due // DAY} hour {paired.terms.due // H % 24}"
        for paired in social.appointments(w, n)
    ]
    traits = [f"{k} {v}" for k, v in m.traits.model_dump().items() if v >= 75 or v <= 35]
    recent = [
        f"{x.actor} to {x.action.target} ({x.action.kind}): {x.action.text[:120]}"
        for x in w.social.turns
        if private or x.action.kind != "confide"
        if x.actor == n or (x.action.target == n and x.delivered)
    ]
    relation = ""
    if t:
        bond = social.impression(w, n, t.actor)
        relation = f"{p.ties.get(t.actor, 'Acquaintance')} {t.actor}: {bond.shared} shared activities, trust {bond.trust}, resentment {bond.resentment}."
        if t.action.kind in {"propose", "counter"}:
            relation += f" {t.proposer} offers {t.action.item}."
    lines = [
        f"Waiting: {t.actor} {t.action.kind}: {t.action.text}" if t else "",
        relation,
        f"You value {m.value}, enjoy {m.pastime}. {', '.join(traits)} out of 100.",
        f"{m.mood}. Health {m.health}, pain {m.pain}, {p.hunger}h without food, fatigue {p.fatigue}. Needs: {', '.join(deficit)}.",
        "Appointments: " + ", ".join(commitments[:2]) if commitments else "",
        f"Plan: {plans[0].aim} {plans[0].reason if private else ''}, due day {plans[0].due // DAY + 1} hour {plans[0].due // H % 24}."
        if plans
        else "",
        "Last thought: " + m.interpretations[-1] if private and m.interpretations else "",
        *recent[-2:],
    ]
    return "\n".join(x for x in lines if x)[:1050]


def apply(w: World, n: str, action: Intention) -> None:
    if action.kind in social.SPEECH:
        social.speak(w, n, action)
        for plan in _plans(w, n):
            if (
                plan.peer == action.target
                and action.item == plan.aim
                and action.kind in {"letter", "ask"}
            ):
                plan.stage = "asked"
        return
    if action.kind == "travel":
        m = w.minds[n]
        m.seeking = action.item if action.item in social.POSTS else ""
        m.seek_until = w.at + DAY if m.seeking else 0
        return
    if action.kind == "meet":
        social.attend(w, n, action)
        return
    if action.kind == "routine":
        m = w.minds[n]
        if action.item not in {m.pastime, "gather", "study"}:
            raise Invalid("Unknown familiar activity")
        m.preference = action.item
        w.emit(n, "routine change", f"Prefer {action.item} in free time when rested. {action.reason}")
        return
    if action.kind not in {"reflect", "postpone", "abandon"}:
        return
    plans = _plans(w, n)
    if action.kind != "reflect" and (not plans or action.item != plans[0].aim):
        raise Invalid("No matching open plan")
    event = w.emit(
        n, "reflection", f"{action.kind} {action.item}. {action.reason}", causes=[action.cause]
    )
    if action.kind == "abandon":
        plans[0].stage = "abandoned"
    elif action.kind == "postpone":
        plans[0].due = w.at + 3 * DAY
        plans[0].reason = action.reason
    elif action.item and not any(x.aim == action.item for x in plans):
        w.lives[n].plans.append(
            Project(aim=action.item, reason=action.reason, since=w.at, due=w.at + 7 * DAY, origin=event)
        )
    w.lives[n].interpretation = action.reason


def completed(w: World, n: str, kind: str, crew: tuple[str, ...]) -> None:
    """A shared job is contact. Simply standing in the same building is not."""
    m = w.minds[n]
    m.habits[kind] = min(12, m.habits.get(kind, 0) + 1)
    m.last_action = kind
    if kind in {m.pastime, "gather"}:
        m.last_leisure = w.at
    if kind not in {"work", "gather"}:
        return
    for other in crew:
        if (
            other == n
            or w.people[other].place != w.people[n].place
            or not w.people[other].alive
            or w.people[other].destination
            or m.last_shared.get(other) == w.at
        ):
            continue
        m.last_shared[other] = w.at
        social.contact(w, n, other, kind, w.cause)
