"""Measure both versions' food intake at the same boundary. Store no journal or speech."""

import argparse
import csv
import json
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch

from community_trials import control

from living_world.domain.state import World
from living_world.settings.coast import opening
from living_world.simulation import provision

DAYS = 18250


def measure(folder: Path, arm: str, seed: int, expected: str) -> None:
    original = provision.settle_meals
    founder = {n: bytearray(DAYS + 1) for n in opening(seed).people}
    required = days = missed = 0

    def observe(w: World, town: str, names: list[str]) -> None:
        nonlocal required, days, missed
        original(w, town, names)
        for n in names:
            if w.people[n].born_today(w.day):
                continue
            meal = w.economy.exposures[n]
            if meal.day != w.day or not 0 <= meal.missed <= meal.required <= 3:
                raise ValueError("Missing or inconsistent daily intake")
            days += 1
            required += meal.required
            missed += meal.missed
            if n in founder:
                if founder[n][w.day]:
                    raise ValueError("Intake counted twice")
                founder[n][w.day] = meal.required * 4 + meal.missed

    with patch.object(provision, "settle_meals", observe):
        row = control((seed, DAYS, True, "development"))
    if row.get("digest") != expected or missed != row["missed"]:
        raise ValueError(f"{arm} {seed} failed endpoint check")
    result = dict(
        required=required, days=days, missed=missed, founders={k: v.hex() for k, v in founder.items()}
    )
    (folder / f"{arm}-{seed}.intake").write_bytes(zlib.compress(json.dumps(result).encode()))


def compare(folder: Path, out: Path) -> None:
    with out.open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            "arm seed all_days required missed shared_days shared_required shared_missed other_days other_required other_missed".split()
        )
        for a, b in (("baseline", "repaired"), ("confirm-base", "confirmation")):
            for line in (folder / a).read_text().splitlines():
                seed = json.loads(line)["seed"]
                pair = [
                    json.loads(zlib.decompress((folder / f"{arm}-{seed}.intake").read_bytes()))
                    for arm in (a, b)
                ]
                assert pair[0]["founders"].keys() == pair[1]["founders"].keys()
                common = needed = 0
                lost = [0, 0]
                for n in pair[0]["founders"]:
                    for x, y in zip(*(bytes.fromhex(row["founders"][n]) for row in pair), strict=True):
                        if x and y:
                            assert x // 4 == y // 4
                            common += 1
                            needed += x // 4
                            lost[0] += x % 4
                            lost[1] += y % 4
                for arm, r, m in zip((a, b), pair, lost, strict=True):
                    writer.writerow(
                        [
                            arm,
                            seed,
                            r["days"],
                            r["required"],
                            r["missed"],
                            common,
                            needed,
                            m,
                            r["days"] - common,
                            r["required"] - needed,
                            r["missed"] - m,
                        ]
                    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("arm", choices=["baseline", "repaired", "confirmation", "confirm-base", "compare"])
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--out", type=Path, default=Path("docs/acceptance"))
    args = p.parse_args()
    if args.arm == "compare":
        compare(args.folder, args.out / "adaptation-common.csv")
        return
    with ProcessPoolExecutor(max_workers=args.workers, max_tasks_per_child=1) as pool:
        jobs = [
            pool.submit(measure, args.folder, args.arm, row["seed"], row["digest"])
            for row in map(json.loads, (args.folder / args.arm).read_text().splitlines())
        ]
        assert len(jobs) == 20
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
