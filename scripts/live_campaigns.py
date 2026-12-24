"""Opt-in subscription acceptance runs on dedicated data. Never imported by the test suite."""

from __future__ import annotations

import argparse
import json
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.campaign import Command, Premise, Turn, World
from living_world.campaign_clock import here
from living_world.game import anchored_scene, observations
from living_world.persistence import Store, unpack
from living_world.projections import scene
from living_world.providers import validate_models

CASES = {"apprentice": 100, "council": 100, "duelist": 100, "custom": 100, "station": 50}
REQUIRED = {
    "apprentice": {"PromiseKept", "LoanMade", "LoanRepaid", "LetterDelivered", "ProjectCompleted"},
    "council": {
        "LetterIntercepted",
        "EvidenceExamined",
        "Petition",
        "Hearing",
        "Conflict",
        "Residence",
    },
    "duelist": {
        "InjurySustained",
        "Treatment",
        "Recovery",
        "Lesson",
        "Landfall",
        "Captivity",
        "Escape",
    },
    "custom": {"SharedMeal", "LetterDelivered", "Residence", "ProjectCompleted"},
    "station": {"LetterIntercepted", "Hearing", "Inspection", "Settlement", "ProjectCompleted"},
}


def premise(case: str, route: str, architect: str) -> Premise:
    models = {"Narrator": route}
    if case == "custom":
        return Premise(
            name="Sen",
            seed=513,
            background="Mountain courier",
            setting="Custom",
            premise="A highland trade route served by a string of public inns, hand-operated cable cars, and a school for shepherds. No magic, early twentieth century technology. A lost delivery complicates a wedding. Give the starting town a compact walkable centre. Use concise descriptions.",
            models={**models, "Architect": architect},
        )
    name, job, seed = {
        "apprentice": ("Mell", "Apprentice shipwright", 1),
        "council": ("Perrin", "Counting house clerk", 12),
        "duelist": ("Nael", "Returning sailor", 0),
        "station": ("Em", "Maintenance trainee", 59),
    }[case]
    return Premise(
        name=name,
        seed=seed,
        background=job,
        setting="Far Lantern" if case == "station" else "Veyra",
        models=models,
    )


def move(w: World, i: int) -> str:
    exits = list(w.places[w.pc.place].routes)
    return "go " + exits[(i // 3) % len(exits)]


def scenario(case: str, w: World, i: int) -> Command:
    near = here(w)
    target = near[0] if near else ""
    starts = {
        "apprentice": [
            "talk Where do you work?",
            "promise I’ll bring the mallet back before winter.",
            "go Anchor House",
            "rent",
            "go Ropewalk",
            "go Boat Yard",
            "work",
            "train",
            "wait 8 hours",
            "project Make an oar",
            "work",
            "project Make an oar",
            "project Make an oar",
            "wait 1 month",
            "wait 6 hours",
            "go Ropewalk",
            "go Anchor House",
            "go Red Quay",
            "talk Hello",
            "fulfill",
            "loan 3",
            "repay",
            "send Thank you for keeping the yard open.",
            "wait 3 days",
        ],
        "council": [
            "talk Which of the ships were expected first?",
            "send What did you see?",
            "intercept",
            "join Harbour Guild",
            "go Outer Mole",
            "go Orchard Road",
            "go Archive",
            "search",
            "petition Council of Nine",
            "talk What do you know about the register?",
            "petition Council of Nine",
            "go Council Porch",
            "supply Harbour Guild",
            "battle Council of Nine",
            "negotiate Council of Nine",
            "rent",
            "work",
        ],
        "duelist": [
            "fight",
            "treat",
            "wait 4 months",
            "wait 11 hours",
            "apprentice",
            "go Anchor House",
            "rent",
            "train Fighting",
            "work",
            "go Red Quay",
            "I lose the duel and wash ashore.",
            "look",
            "go Red Quay",
            "I am captured.",
            "I escape to Anchor House.",
            "talk How are you?",
        ],
        "custom": [
            "look",
            "talk Where do you work?",
            "promise I will deliver a letter.",
            "visit",
            "send What news of the wedding?",
            "wait 3 days",
            "work",
            "train",
            "rent",
            "look",
        ],
        "station": [
            "talk How are the repairs going?",
            "send I think one of the coolant lines is blocked.",
            "intercept",
            "go Relay",
            "search",
            "go Dock Nine",
            "talk What about the tender?",
            "petition Dock Union",
            "go Crew Mess",
            "go Air Plant",
            "power",
            "mediate",
            "work",
            "train",
            "project Repair the filter",
            "project Repair the filter",
            "project Repair the filter",
            "wait 1 month",
            "look",
        ],
    }
    first = starts[case]
    if i < len(first):
        text = first[i]
        if case == "apprentice" and i in (18, 19, 20, 21, 22):
            target = "Iria"
        elif case == "council" and i == 9:
            target = "Mara"
        elif case == "station" and i == 6:
            target = "Rin"
        elif case == "duelist" and i == 4:
            target = "Neris"
        elif case == "duelist" and i == 10:
            target = ""
    else:
        step = (i - len(first)) % 10
        common = [
            "work",
            move(w, i),
            "talk How have you been?" if target else "search",
            "wait 12 hours",
            "train",
            move(w, i + 2),
            "visit" if target and w.pc.coins else "look",
            "work",
            "search",
            "wait 1 day",
        ]
        if case == "duelist":
            common = [
                "fight" if target else move(w, i),
                "train Fighting",
                "test Fighting",
                "work",
                move(w, i),
                "work",
                "train",
                "wait 10 hours",
                "persuade" if target else "look",
                "wait 1 day",
            ]
        if case == "council":
            group = list(w.groups)[(i // 10) % len(w.groups)]
            common[0] = (
                "contract " + group
                if w.groups[group].site == w.pc.place and w.groups[group].hiring(w.at)
                else "work"
            )
            common[2] = "talk Any news?" if target else "search"
            common[4] = "supply " + group if w.pc.coins >= 2 else "work"
            common[9] = "wait 1 week"
        if case in ("apprentice", "custom", "station"):
            common[4] = "test " + w.craft
            common[7] = (
                "project "
                + ["Restore a counter", "Fit shutters", "Carve a sign", "Make a folding seat"][i // 30]
            )
            if w.pc.projects.get(common[7][8:]) == 3:
                common[7] = "train"
        text = common[step]
        if any(not x.treated and x.due for x in w.pc.wounds):
            text = "treat" if w.pc.coins >= 2 else "wait 4 months"
        elif w.pc.needs_rest:
            text = "wait 4 months"
    return Command(
        key=f"turn-{i + 1}",
        revision=i,
        text=text,
        target=target,
        mode="Direction" if text.startswith("I ") else "Action",
        pace="Conversation"
        if text.startswith("talk ")
        else "Routine"
        if text in ("work", "train")
        else "Scene",
    )


def audit(db: Store, case: str, p: Premise) -> None:
    """Check observed results as well as repeatability. Never start a model during this pass."""
    count = CASES[case]
    assert not db.pending() and db.replay(case) == count
    seen: set[str] = set()
    previous: World | None = None
    changed_home = False
    answers = 0
    with db.connect() as conn:
        for row in conn.execute("SELECT * FROM history WHERE branch=? ORDER BY rev", (case,)):
            w = unpack(row["world"])
            assert (w.player, w.seed, w.models) == (p.name, p.seed, p.models)
            rev = row["rev"]
            if previous:
                assert scenario(case, previous, rev - 1) == Command.model_validate_json(row["cmd"])
                changed_home |= w.pc.home != previous.pc.home
            replies = json.loads(row["answers"])
            if p.models["Narrator"] != "local":
                assert replies, (case, rev, "missing live response")
            answers += len(replies)
            turn = Turn.model_validate_json(zlib.decompress(row["turn"]))
            events = turn.visible(w)
            seen.update(e.kind for e in events)
            if not w.has_testimony() and not w.inquiry:
                public = turn.line + " " + json.dumps(scene(w), ensure_ascii=False)
                assert w.mystery.truth.casefold() not in public.casefold(), (
                    case,
                    rev,
                    "early disclosure",
                )
            if anchored_scene(w, turn):
                assert observations(w, turn) in turn.line, (case, rev, "missing event")
            if previous and any(e.kind == "Authored" for e in events):
                assert w.streams.get("action") == previous.streams.get("action")
            if case == "duelist" and rev == 1:
                assert any(e.check and e.check.result == "setback" for e in events)
            previous = w
    assert previous and REQUIRED[case] <= seen, (case, REQUIRED[case] - seen)
    if case in {"station", "council"}:
        assert previous.inquiry and previous.letters[0].status == "intercepted"
    if case == "station":
        assert previous.dispute and previous.dispute.mediated
    if case in {"custom", "council"}:
        assert changed_home
    if case == "custom":
        assert previous.creation_brief == p.premise and len(previous.people) >= 21
    print(
        case, "replayed", count, "turns,", answers, "recorded responses, day", previous.day, flush=True
    )


def run(root: Path, case: str, route: str, architect: str, audit_only: bool = False) -> None:
    folder = root / case
    if audit_only and not (
        (folder / "world.sqlite3").is_file() and (folder / "scenario.json").is_file()
    ):
        raise ValueError("No saved run to audit.")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    identity = folder / "scenario.json"
    p = premise(case, route, architect)
    if identity.exists():
        if identity.read_text() != p.model_dump_json():
            raise ValueError("Campaign settings changed. Use a fresh acceptance directory.")
    elif any(folder.iterdir()):
        raise ValueError("Use an empty dedicated acceptance directory.")
    else:
        identity.write_text(p.model_dump_json())
    db = Store(folder)
    if audit_only:
        audit(db, case, p)
        return
    if not db.list():
        db.preview(p, case)
        db.approve(case)
    count = CASES[case]
    rev = db.replay(case)
    print(case, "starting at", rev, flush=True)
    for i in range(rev, count):
        with db.connect() as conn:
            w = unpack(db.latest(conn, case)["world"])
        c = scenario(case, w, i)
        view = db.command(case, c)
        assert view["revision"] == i + 1
        if (i + 1) % 10 == 0:
            print(case, i + 1, flush=True)
    audit(db, case, p)
    transcript = db.view(case)["history"]
    (folder / "read.json").write_text(json.dumps(transcript, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--narrator", required=True)
    parser.add_argument("--architect", default="local")
    parser.add_argument(
        "--audit-only", action="store_true", help="Check existing runs offline without advancing them."
    )
    parser.add_argument("cases", choices=CASES, nargs="+")
    args = parser.parse_args()
    validate_models({"Narrator": args.narrator, "Architect": args.architect})
    if len(args.cases) != len(set(args.cases)):
        parser.error("Use each case once.")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(run, args.directory, k, args.narrator, args.architect, args.audit_only)
            for k in args.cases
        ]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
