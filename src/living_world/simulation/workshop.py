"""Bind and validate the selected workshop method before applying its physical result."""

from ..domain import development
from ..domain.accounts import consume, make
from ..domain.presence import can_work, tool_here
from ..domain.resources import Asset, Batch
from ..domain.state import Invalid, Task, World
from ..mechanics import attempt
from . import production, toolcare

# Trial feedstocks are consumed even if the sample proves useless.
TRIALS = {
    "till": "grain",
    "fish": "cloth",
    "chop": "wood",
    "grind": "grain",
    "forge": "ore",
    "weave": "wool",
    "bake": "flour",
    "repair": "scrap",
    "hearth": "grain",
    "build": "wood",
}


def trial_material(w: World, n: str, skill: str) -> str:
    """A resident may know how to prepare a trial before having time to do it."""
    if w.people[n].skills.get(skill, 0) < 1 or skill in w.economy.methods.get(n, []):
        return ""
    return TRIALS.get(skill, "")


def sample(w: World, n: str, skill: str, charged: int = 0) -> str:
    material = trial_material(w, n, skill)
    if not material or w.people[n].labor + charged < 3:
        raise Invalid("Choose a familiar operation, a new trial and three available hours")
    return material


def trial_batch(w: World, n: str, skill: str, *, reserve: int = 0) -> Batch | None:
    """A familiar method, a sample and enough available labor for one attempt."""
    if not can_work(w, n):
        return None
    try:
        b = plan(w, Task(actor=n, verb="experiment", item=skill))
    except Invalid:
        return None
    return (
        b
        if all(w.people[n].inventory.get(k, 0) >= units + reserve for k, units in b.inputs.items())
        else None
    )


def _experiment(w: World, n: str, skill: str, *, charged: int = 0) -> None:
    material = sample(w, n, skill, charged)
    p = w.people[n]
    level = p.skills[skill]
    consume(w, n, material, 1)
    p.labor -= 3 - charged
    test = attempt(
        w,
        skill + " trial",
        level,
        3,
        ("repeatable improvement", "useful failed trial", "ruined sample"),
        int(p.aptitude.get(skill, 50) >= 75),
        stream=f"trial:{n}:{skill}",
    )
    source = w.emit(
        n,
        "trial",
        f"{n} tried a different {skill} process with {material}. Result was a {test.delta}.",
        check=test,
        skill=skill,
        changes={material: -1, "hours": -3},
    )
    development.attempted(w, n, source)
    if n != w.player:
        inspired = test.result == "success" or (
            test.result != "setback" and p.development.faculties.creativity >= 60
        )
        development.interpret(
            w,
            n,
            source,
            "skill in " + skill,
            1 if inspired else -1,
            "intrigued" if inspired else "frustrated",
            f"My {skill} trial yielded {test.delta}.",
        )
    if test.result == "success":
        w.economy.methods.setdefault(n, []).append(skill)
    if test.result != "setback":
        production.learn(w, n, skill, "trial with " + material, 4, cause=source)


def _salvage_pair(
    w: World, n: str, name: str, target: str, charged: int = 0
) -> tuple[Asset, Asset | None]:
    """The owner can give up one durable tool for scrap or a patch to another."""
    e = w.economy
    p = w.people[n]
    old = e.assets.get(name)
    if (
        old is None
        or not tool_here(w, n, old)
        or old.owner != n
        or old.original == 0
        or name in e.occupied
        or p.labor + charged < 3
    ):
        raise Invalid("No available equipment to dismantle")
    patch = e.assets.get(target)
    if target and (
        not patch
        or target in e.occupied
        or patch is old
        or not tool_here(w, n, patch)
        or patch.owner == w.player
        and n != w.player
        or patch.condition >= patch.original
        or patch.owner not in w.people
        or not w.people[patch.owner].alive
        or not e.donate.get(patch.owner, False)
    ):
        raise Invalid("No permission to patch that equipment")
    return old, patch


def _salvage(w: World, n: str, name: str, target: str, *, charged: int = 0) -> None:
    old, patch = _salvage_pair(w, n, name, target, charged)
    p = w.people[n]
    quantity = 2 + int(old.condition > old.original // 2)
    old.condition = old.original = 0
    p.labor -= 3 - charged
    if patch:
        patch.maker = n
        patch.quality = 1 + p.skills.get("repair", 0)
        patch.original = patch.condition = 4 + 4 * patch.quality
        quantity -= 2
    if quantity:
        make(w, n, "scrap", quantity)
    src = w.emit(
        n,
        "salvage",
        f"{n} stripped {name}" + (f" to patch {target}." if patch else "."),
        audience=[n, patch.owner] if patch else [n],
        causes=[old.source, patch.source if patch else 0],
        skill="repair",
        changes={"scrap": quantity, "hours": -3, "lost tool": -1},
    )
    old.source = src
    if patch:
        patch.source = src
    production.learn(w, n, "repair", "salvage " + old.tool, 3, cause=src)


def handles(t: Task) -> bool:
    return t.verb in {"experiment", "salvage"} or (
        t.verb == "repair"
        and t.item not in {"well", "cistern", "roof", "clothes"}
        and not t.item.endswith(" roof")
    )


def plan(w: World, t: Task, *, starting: bool = False) -> Batch:
    """Freeze a method, tool identity and sample. Better supplies cannot change a quote."""
    if not handles(t):
        raise Invalid("This operation does not use the workshop.")
    p = w.people[t.actor]
    if t.verb == "repair":
        return toolcare.plan(w, t, starting=starting)
    b = Batch(
        worker=t.actor,
        skill=t.verb,
        account=t.actor,
        town=p.town,
        hours=3,
        rank=0,
        improvised=False,
        detail=t.item,
    )
    if t.verb == "experiment":
        b.inputs = {sample(w, t.actor, t.item, t.charged): 1}
        b.rank = p.skills[t.item]
    else:
        old, patch = _salvage_pair(w, t.actor, t.item, t.target, t.charged)
        b.station = t.item
        b.equipment_source = old.source
        if patch:
            if starting:
                t.locks = [t.target]
                t.agreement = patch.source
                if patch.carried:
                    t.receive(patch.owner, "offer")
            elif t.agreement != patch.source or set(t.roles) != (
                {patch.owner} if patch.carried and patch.owner != t.actor else set()
            ):
                raise Invalid("The intended patch has changed.")
    return b


def check(w: World, t: Task) -> None:
    if not t.batch or t.batch != plan(w, t):
        raise Invalid("The agreed tool, sample or repair conditions changed.")


def complete(w: World, t: Task) -> None:
    t.require_completion(w)
    if t.verb == "repair":
        toolcare.complete(w, t)
        return
    check(w, t)
    if t.verb == "salvage":
        _salvage(w, t.actor, t.item, t.target, charged=t.charged)
    elif t.verb == "experiment":
        _experiment(w, t.actor, t.item, charged=t.charged)
