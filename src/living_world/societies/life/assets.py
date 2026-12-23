"""Material memory. Titles are the projection of the weakest physical component."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...mechanics import attempt
from ..living.economy import transform
from ..living.world import title
from ..region.life import market
from ..region.state import Fact
from .material_types import Competence, Component, Construction, Observation

if TYPE_CHECKING:
    from .world import World


def potential(w: World, n: str, domain: str) -> int:
    apt = w.minds[n].aptitude
    match domain:
        case "swordsmanship" | "guard" | "build":
            paired = apt.coordination + apt.strength
        case "archery" | "repair" | "fish":
            paired = apt.coordination + apt.perception
        case _:
            paired = apt.reasoning + apt.memory
    return min(100, 52 + paired // 4)


def enroll(w: World, n: str) -> None:
    w.material.observations[n] = {}
    skills = w.material.skills[n] = {}
    p = w.people[n]
    domain = w.jobs[p.work].craft
    if domain == "home" or not w.jobs[p.work].pay:
        return
    training = {domain: min(3, p.skills["craft"])}
    if domain in {"build", "smith", "wheel", "saw", "net"}:
        training["repair"] = min(3, p.skills["craft"])
    if domain == "guard":
        training.update(archery=1, swordsmanship=2)
    for key, level in training.items():
        skills[key] = Competence(
            familiarity=level * 22,
            understanding=level * 17,
            judgment=level * 16,
            potential=potential(w, n, key),
            techniques={f"{key} fundamentals": 0} if level >= 2 else {},
        )


def rank(w: World, n: str, domain: str) -> int:
    s = w.material.skills[n].get(domain)
    if not s:
        return 0
    # Familiarity can support routine work. Only tested judgment can support mastery.
    if (
        min(s.familiarity, s.understanding, s.judgment) >= 78
        and len(s.contexts) >= 5
        and len(s.techniques) >= 2
    ):
        return 4
    return min(3, s.familiarity // 20, 1 + s.understanding // 24, 1 + s.judgment // 23)


def feedback(
    w: World,
    n: str,
    domain: str,
    context: str,
    challenge: int,
    source: int,
    *,
    ceiling: int = 100,
    example: bool = False,
) -> bool:
    """Record diminishing returns only against a real, sourced observation."""
    if not 0 < source <= w.serial or challenge <= 0 or not context:
        return False
    skills = w.material.skills[n]
    if domain not in skills:
        skills[domain] = Competence(potential=potential(w, n, domain))
    s = skills[domain]
    count = s.contexts.get(context, 0)
    if source <= s.last_feedback or count >= 3:
        return False
    s.contexts[context] = count + 1
    s.last_feedback = source
    level = rank(w, n, domain)
    cap = min(ceiling, s.potential, 20 + 20 * challenge)
    progress = max(1, (3 + s.potential // 20 + challenge - level) // (1 + count))
    before = rank(w, n, domain)
    s.familiarity += min(progress, max(0, cap - s.familiarity))
    if challenge >= level:
        s.understanding += min(progress, max(0, cap - s.understanding))
        if not example:
            s.judgment += min(progress, max(0, cap - s.judgment))
    if rank(w, n, domain) > before:
        w.emit(
            n,
            "learning",
            f"{n} can now handle more demanding {domain} after {context}.",
            causes=[source],
            changes={"level": rank(w, n, domain)},
        )
    return True


def lesson(w: World, teacher: str, student: str, domain: str, cause: int = 0, hours: int = 1) -> bool:
    """Both schedules and consent have been settled by the joint activity resolver."""
    p, q = w.people[teacher], w.people[student]
    level = rank(w, teacher, domain)
    if teacher == student or min(hours, level) <= 0 or not (p.alive and q.alive) or p.place != q.place:
        return False
    instructor = w.material.skills[teacher][domain]
    learner = w.material.skills[student].get(domain, Competence())
    technique = next(
        (
            t
            for t in sorted(instructor.techniques)
            if t not in learner.techniques
            and learner.understanding >= (0 if t.endswith(" fundamentals") else 35)
        ),
        "",
    )
    detail = technique or ("diagnosing mistakes" if level >= 3 else "basic form")
    src = w.emit(
        teacher,
        "lesson",
        f"{teacher} demonstrates {detail} in {domain} to {student} for {hours}h.",
        [teacher, student],
        [cause],
        {"hours": hours, "instructor": level},
    )
    cap = min(instructor.familiarity, level * 25)
    feedback(
        w, student, domain, f"{domain} demonstration of {detail}", level, src, ceiling=cap, example=True
    )
    if technique:
        w.material.skills[student][domain].techniques[technique] = src
    return True


def study(w: World, n: str, domain: str, technique: str, cause: int) -> bool:
    """A validated, legible technical record can convey a method but no practice."""
    if not any(
        technique in book[domain].techniques and book[domain].techniques[technique] <= cause
        for book in w.material.skills.values()
        if domain in book
    ):
        return False
    if not feedback(w, n, domain, "text on " + technique, 2, cause, example=True):
        return False
    w.material.skills[n][domain].techniques[technique] = cause
    return True


def idea(w: World, n: str) -> tuple[str, str, str] | None:
    """Combine familiar working practices with a different, locally available input."""
    for domain, stock, method in [
        ("repair", "cloth", "waxless woven gasket"),
        ("cook", "fish", "split smoke racks"),
        ("crop", "wool", "wool mulch"),
        ("archery", "boards", "laminated limbs"),
        ("build", "parts", "pinned ribs"),
    ]:
        if rank(w, n, domain) >= 2 and method not in w.material.skills[n][domain].techniques:
            return domain, stock, method
    return None


def experiment(w: World, n: str, method: str) -> bool:
    plan = idea(w, n)
    if not plan or method != plan[2]:
        return False
    domain, stock, _ = plan
    if not transform(w, n, {stock: 1}, {}):
        return False
    level = rank(w, n, domain)
    trial = attempt(
        w,
        domain + " experiment",
        level,
        3,
        ("validated a repeatable method", "learned why the trial failed", "lost the sample"),
        (w.minds[n].aptitude.creativity - 50) // 25,
    )
    src = w.emit(
        n, "experiment", f"{method} using {stock}: {trial.delta}.", changes={stock: -1}, check=trial
    )
    if trial.result != "setback":
        feedback(w, n, domain, f"{trial.result} trial of {method}", 4, src)
    if trial.result == "success":
        w.material.skills[n][domain].techniques[method] = src
    return True


def knows(w: World, n: str, domain: str, method: str) -> bool:
    return domain in w.material.skills[n] and method in w.material.skills[n][domain].techniques


def construct(w: World, key: str, maker: str, domain: str, source: int = 0) -> None:
    t = w.titles[key]
    quality = 32 + rank(w, maker, domain) * 15
    if knows(w, maker, "build", "pinned ribs"):
        quality += 6
    parts = {
        "vessel": ("ribs", "caulking"),
        "dwelling": ("walls", "roof"),
        "book": ("binding", "paper"),
        "sword": ("edge", "tang"),
        "roof": ("flashing", "rafters"),
        "land": ("drainage", "fence"),
        "livestock": ("shelter", "pen"),
        "oven": ("lining", "flue"),
    }.get(t.kind, ("frame", "fittings"))
    w.material.works[key] = Construction(
        maker=maker,
        built=source,
        parts=[
            Component(
                name=part,
                condition=t.condition,
                quality=quality,
                defect=max(0, 55 - quality - i * 10),
                source=source,
            )
            for i, part in enumerate(parts)
        ],
    )
    project(w, key)


def initialize(w: World) -> None:
    title(w, "Inn roof", "Fara", "Inn", "roof", ["Dain", "Fara", "Bess"])
    w.titles["Inn roof"].condition = 35
    if "Hall" in w.sites:
        for n in w.offices["Garrison"].members:
            title(w, "service sword" if n == "Maud" else n + " sword", n, "Keep", "sword", [n])
        title(w, "record book", "Hugh", "Hall", "book", ["Hugh", "Fenn"])
    for key, t in w.titles.items():
        maker = {"book": "Fenn", "sword": "Hal", "vessel": "Bess", "roof": "Bran"}.get(
            t.kind, w.goods[key].owner
        )
        construct(w, key, maker, w.jobs[w.people[maker].work].craft)
        for n in set(t.users + [w.goods[key].owner]):
            remember(w, n, key, 0)


def project(w: World, key: str) -> None:
    t = w.titles[key]
    parts = w.material.works[key].parts
    t.condition = min(x.condition for x in parts)
    t.quality = (
        "fine"
        if min(x.quality for x in parts) >= 75
        else "serviceable"
        if t.condition >= 40
        else "fragile"
    )


def remember(w: World, n: str, key: str, source: int) -> None:
    t = w.titles[key]
    w.material.observations[n][key] = Observation(
        at=w.at, source=source, condition=t.condition, detail=f"{key} {t.condition}/100, {t.quality}"
    )


def accessible(w: World, n: str, key: str) -> bool:
    a = w.goods[key]
    return n in {a.keeper, a.owner, *w.titles[key].users} and w.people[n].place == a.site


def observe(w: World, n: str, key: str, cause: int = 0) -> bool:
    if key not in w.titles or not accessible(w, n, key):
        return False
    item = w.material.works[key]
    text = ", ".join(
        f"{p.name} {p.condition}/100" + (" (flaw)" if p.defect and rank(w, n, "repair") >= 1 else "")
        for p in item.parts
    )
    src = w.emit(n, "inspection", f"{key}: {text}.", [n], [cause, *[p.source for p in item.parts]])
    remember(w, n, key, src)
    w.material.observations[n][key].detail = f"{key} {text}"
    return True


def wear(w: World, key: str, load: int, actor: str = "") -> None:
    item = w.material.works[key]
    old = w.titles[key].condition
    for i, part in enumerate(item.parts):
        part.wear += load * (12 + part.defect + i * 3)
        loss, part.wear = divmod(part.wear, 50 + part.quality)
        part.condition = max(0, part.condition - loss)
    project(w, key)
    new = w.titles[key].condition
    source = 0
    if any(new < threshold <= old for threshold in [60, 25, 1]):
        seen = [n for n in w.titles[key].users if accessible(w, n, key) and w.people[n].alive]
        source = w.emit(
            actor or "weather",
            "wear",
            f"{key} worn down to {new}/100.",
            seen,
            [max(p.source for p in item.parts)],
            {"condition": new - old},
        )
        for p in item.parts:
            p.source = source
        for n in seen:
            remember(w, n, key, source)
        if key == "Inn roof" and new < 25:
            roof(w, "leaking over best room", source)
    if actor:
        remember(w, actor, key, source)


def roof(w: World, value: str, source: int) -> None:
    key = "Inn/roof"
    w.facts[key] = Fact(
        subject="Inn",
        property="roof",
        value=value,
        since=w.at,
        source=source,
        replaces=w.facts[key].source,
    )


def repair(w: World, n: str, key: str, preventive: bool = False) -> bool:
    if key not in w.titles or not accessible(w, n, key):
        return False
    t = w.titles[key]
    assembly = w.material.works[key]
    if t.condition >= 100 or assembly.last_service == w.at:
        return False
    account = market(w, w.sites[w.people[n].place]) if preventive else n
    if not transform(w, account, {"parts": 1}, {"scrap": 1}):
        return False
    skill = rank(w, n, "repair")
    flawed = max(part.defect for part in assembly.parts)
    test = (
        None
        if preventive
        else attempt(
            w,
            "repair " + key,
            skill,
            1 + int(t.condition < 25),
            ("rebuilt worn parts", "patched weak points", "could not seat the replacement"),
            int(knows(w, n, "repair", "waxless woven gasket")),
        )
    )
    result = test.result if test else "cost"
    gain = {"success": 65, "cost": 30, "setback": 0}[result]
    before = t.condition
    assembly.last_service = w.at
    if gain:
        for part in assembly.parts:
            part.condition = min(100, part.condition + gain + skill * 4)
            part.quality = min(100, 38 + skill * 14 + int(result == "success") * 6)
            part.repairer = n
            part.defect = max(0, 18 - skill * 6 - int(result == "success") * 4)
            part.wear = 0
        project(w, key)
    src = w.emit(
        n,
        "maintenance" if preventive else "repair",
        f"{n} worked on {key}. {test.delta if test else 'Routine servicing'}. Condition {before} to {t.condition}.",
        [n],
        [max(part.source for part in assembly.parts)],
        {"condition": t.condition - before, "parts": -1, "scrap": 1},
        test,
    )
    if gain:
        for part in assembly.parts:
            part.source = src
        if key == "Inn roof" and t.condition >= 60:
            roof(w, "sealed", src)
    remember(w, n, key, src)
    feedback(
        w,
        n,
        "repair",
        f"{t.kind} {'flaw' if flawed else 'wear'} {result}",
        1 + int(before < 30) + int(flawed > 0),
        src,
    )
    return True
