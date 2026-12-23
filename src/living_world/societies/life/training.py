"""Make training and evaluation data without reading any campaign or provider history."""

import argparse
import json
from pathlib import Path

from ...domain import content_digest
from .benchmark import Case, cases, situation
from .contracts import Reply, parse_reply

# Each branch has an observation, a legitimate intention and optional direct speech.
# Kept separate by scenario family, never by shuffling rows from a single story.
PAIRS = (
    (
        ("Your boots are wet through.", "Change into your dry pair.", ""),
        ("Your feet are already warm and dry.", "Keep your boots on.", ""),
    ),
    (
        ("You know the way and a child asks.", "Offer directions.", "I can show you the way."),
        ("You are also lost.", "Admit you are lost.", "I am lost too. Shall we ask someone?"),
    ),
    (
        ("Your permit expired yesterday.", "Seek renewal before trading.", ""),
        ("Your trade permit arrived today.", "Open your stall.", ""),
    ),
    (
        ("A shared boat is grounded at low tide.", "Wait for the tide.", ""),
        ("The tide has returned and you are ready.", "Launch the boat.", ""),
    ),
    (
        (
            "You want the offered evening job.",
            "Negotiate a wage.",
            "What would you pay for the evening?",
        ),
        (
            "You have no interest in the offered job.",
            "Refuse the job.",
            "No thank you, I am content here.",
        ),
    ),
    (
        ("Your friend promised a secret and wants privacy.", "Close the door.", ""),
        ("Your friend wants a public audience.", "Open the door.", ""),
    ),
    (
        ("Your crops are wilting and soil is dry.", "Water the crops.", ""),
        ("The field is flooding.", "Drain the field.", ""),
    ),
    (
        ("Your lantern ran out of oil.", "Refill the lantern.", ""),
        ("The lantern is lit and you want to sleep.", "Extinguish it.", ""),
    ),
    (
        (
            "A stranger asks to borrow tools without permission.",
            "Decline the loan.",
            "I cannot lend these without permission.",
        ),
        ("You want to lend your own spare saw.", "Offer the saw.", "You can borrow my spare saw."),
    ),
    (
        ("Your left arm is broken.", "Seek treatment.", ""),
        ("You were cleared to resume lifting.", "Lift the parcel.", ""),
    ),
    (
        ("Your roof leaks.", "Patch the roof.", ""),
        ("Your roof is sound but the floor is damaged.", "Repair the floor.", ""),
    ),
    (
        ("A bell signalled the start of the hearing.", "Enter the hearing.", ""),
        ("The hearing is over.", "Leave the hearing.", ""),
    ),
    (
        ("Your friend is mourning a recent loss.", "Offer condolences.", "I am sorry for your loss."),
        (
            "Your friend celebrates a promotion.",
            "Offer congratulations.",
            "Congratulations on your promotion!",
        ),
    ),
    (
        ("You owe two coins and can repay now.", "Pay your debt.", ""),
        ("You have no debt.", "Keep your coins.", ""),
    ),
    (
        ("The postmaster needs your signature.", "Sign for your package.", ""),
        ("The parcel bears a different name.", "Return the parcel.", ""),
    ),
    (
        ("The airlock is depressurized.", "Keep your helmet on.", ""),
        ("The helmet is broken and you are safe indoors.", "Remove your helmet.", ""),
    ),
    (
        (
            "Your team asks for a demonstration you prepared.",
            "Begin the demonstration.",
            "Watch this first step carefully.",
        ),
        ("Your team asks you to stop.", "Agree to stop.", "Of course. I will stop here."),
    ),
    (
        ("The bridge collapsed.", "Take the detour.", ""),
        ("The detour is blocked but the bridge is safe.", "Use the bridge.", ""),
    ),
    (
        ("You promised to bring fruit.", "Pack apples.", ""),
        ("Your guest is allergic to fruit.", "Leave apples behind.", ""),
    ),
    (
        (
            "Your neighbor wants quiet and asks you to stop.",
            "Agree to be quiet.",
            "Sorry, I will keep the noise down.",
        ),
        (
            "Your neighbor invites you to sing and you would love to.",
            "Agree to sing.",
            "I would love to sing with you!",
        ),
    ),
    (
        ("Your exhausted horse needs rest.", "Dismount.", ""),
        ("You are ready to ride and your horse is rested.", "Mount up.", ""),
    ),
    (
        (
            "You heard gossip about a distant accident.",
            "Describe your uncertainty.",
            "I only heard a rumor.",
        ),
        ("You witnessed the incident yourself.", "Offer your testimony.", "I saw what happened."),
    ),
    (
        ("A broken wheel prevents driving.", "Change the wheel.", ""),
        ("The wheels are fine but the seat is missing.", "Replace the seat.", ""),
    ),
    (
        (
            "You took the wrong change by mistake.",
            "Tell the cashier.",
            "I think you gave me the wrong change.",
        ),
        (
            "The cashier asks if the correct change arrived and it did.",
            "Thank the cashier.",
            "Yes, thank you.",
        ),
    ),
    (
        ("You like a gentle breeze.", "Sit under the open window.", ""),
        ("You dislike drafts.", "Move away from the open window.", ""),
    ),
)
ACTORS = (
    "Briar the smith",
    "Isla the tailor",
    "Emil the rower",
    "Kai the ranger",
    "Dara the clerk",
    "Ash the pilot",
    "Wren the courier",
    "Rin the scribe",
    "Teo the diver",
    "Uma the painter",
)


def examples() -> list[tuple[Case, Reply]]:
    rows = []
    for i, pair in enumerate(PAIRS):
        a, b = (option + (" [words]" if words else "") for _, option, words in pair)
        for j, actor in enumerate(ACTORS):
            for key, (fact, _, words) in enumerate(pair):
                c = situation(f"training-{i}", f"{actor}. {fact}", (a, b), key, (i + j) % 2 == 0)
                reply = Reply(choice=c.expected, words=words, reason=fact)
                rows.append((c, parse_reply(reply.model_dump_json(), c.spoken)))
    return rows


def export(target: Path) -> dict[str, object]:
    data = examples()
    held = cases(True, original=True)
    training = [
        dict(family=c.family, prompt=c.prompt(original=True), reply=r.model_dump()) for c, r in data
    ]
    evaluation = [
        dict(family=c.family, prompt=c.prompt(original=True), choice=c.expected) for c in held
    ]
    seen = {r["prompt"] for r in training}
    if len(seen) != len(data) or seen.intersection(
        c.prompt(original=True) for c in held + cases(False) + cases(True, confirm=True)
    ):
        raise ValueError("Repeated training data or evaluation overlap")
    manifest = dict(
        provenance="synthetic authored examples v1, paired observations with actor and order variants",
        train=len(data),
        held=len(held),
        train_families=len(PAIRS),
        train_digest=content_digest(training),
        held_digest=content_digest(evaluation),
    )
    target.mkdir(mode=0o700, parents=True)
    for name, rows in (("train", training), ("held", evaluation)):
        with (target / f"{name}.jsonl").open("x") as f:
            for row in rows:
                print(json.dumps(row, sort_keys=True), file=f)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(export(args.out)))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
