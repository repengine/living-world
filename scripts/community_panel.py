"""Publish registered outcomes and seasonal series, including failures and missing rows."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from pydantic import BaseModel, field_validator

from living_world.domain.resources import Totals

TOWNS = ("Greyhaven", "Alderwick")
ARMS = {
    "baseline": "development",
    "imposed": "imposed",
    "development": "development",
    "repaired": "development",
    "century": "century",
    "continuity": "century",
    "confirm-base": "confirmation",
    "confirmation": "confirmation",
    "offer-base": "followup",
    "offer": "followup",
    "offer-century": "century",
    "checked-century": "century",
    "redirect": "followup",
    "redirect-century": "century",
    "verdict": "followup",
    "verdict-century": "century",
}
SEEDS = {
    "development": range(41, 61),
    "imposed": range(41, 61),
    "century": range(41, 46),
    "confirmation": range(81101, 81121),
    "followup": range(81201, 81221),
}


class Trial(BaseModel):
    seed: int
    label: str = ""
    days: int = 0
    day: int = 0
    error: str = ""
    alive: int = 0
    population: dict[str, int] = {}
    births: int = 0
    deaths: int = 0
    hunger_deaths: int = 0
    missed: int = 0
    required: int | None = None
    days_exposed: int | None = None
    missed_drinks: int | None = None
    away_days: int | None = None
    first_empty: dict[str, int] = {}
    peaks: dict[str, int] = {}
    alerts: list[dict[str, int | str]] = []
    causes: dict[str, int] = {}
    months: dict[str, int] = {}
    cohorts: dict[str, Totals] = {}
    seasonal: list[list[int]] = []
    digest: str = ""
    mode: str = ""
    towns: int = 0
    apprenticeships: int | None = None  # Historical trials counted the initial request
    mentorships: int | None = None
    journeys: int = 0
    tenure: int = 0
    unions: int = 0
    sources: dict[str, int] = {}

    @field_validator("cohorts")
    @classmethod
    def complete_counters(cls, values: dict[str, Totals]) -> dict[str, Totals]:
        if any(v.model_fields_set != Totals.model_fields.keys() for v in values.values()):
            raise ValueError("Missing intake counter")
        return values

    def row(self, arm: str) -> list[str | int | None]:
        info: list[str | int | None] = [arm, self.seed, self.days or self.day, self.error]
        if self.error:
            return info
        assert self.mode == "policy" and self.towns == 2
        assert self.label == ARMS[arm]
        assert self.days == (36500 if self.label == "century" else 18250)
        assert len(self.seasonal) == 4 * self.days // 365
        if self.cohorts:
            assert sum(self.causes.values()) == self.hunger_deaths
            for group in ("age", "town", "person", "home", "wealth"):
                sample = [v for k, v in self.cohorts.items() if k.startswith(group + ":")]
                assert sum(v.missed for v in sample) == self.missed
                assert sum(v.missed_drinks for v in sample) == self.missed_drinks
                assert sum(v.required for v in sample) == self.required
                assert sum(v.days for v in sample) == self.days_exposed
                assert all(
                    v.drink_required == v.drank + v.missed_drinks and v.required == v.eaten + v.missed
                    for v in sample
                )
        return info + [
            self.alive,
            *(self.population.get(t, 0) for t in TOWNS),
            self.births,
            self.deaths,
            self.hunger_deaths,
            *(
                self.causes.get(k, 0) if self.cohorts else None
                for k in ("food", "water", "mixed", "unknown")
            ),
            self.missed,
            self.required,
            self.missed_drinks,
            self.days_exposed,
            self.away_days,
            *(self.first_empty.get(t) for t in TOWNS),
            max(self.peaks.values(), default=0),
            max(self.months.values(), default=0),
            sum(a["kind"] == "severe" for a in self.alerts),
            self.apprenticeships,
            self.mentorships,
            self.journeys,
            self.tenure,
            self.unions,
            self.digest,
        ]


def read(folder: Path, arm: str) -> list[Trial]:
    seeds = SEEDS[ARMS[arm]]
    result: dict[int, Trial] = {}
    path = folder / arm
    for line in path.read_text().splitlines() if path.exists() else ():
        trial = Trial.model_validate_json(line)
        if trial.seed not in seeds or trial.seed in result:
            raise ValueError(f"Unregistered or duplicate seed {trial.seed} in {arm}")
        result[trial.seed] = trial
    return [result.get(seed, Trial(seed=seed, label=arm, error="missing")) for seed in seeds]


def plot(panel: dict[str, list[Trial]], series: tuple[str, str], caption: str) -> str:
    cap = max([30] + [max(r[1:3]) for arm in series for t in panel[arm] for r in t.seasonal])
    top = ((cap + 19) // 20) * 20
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1190 1090" role="img" aria-labelledby="title desc">',
        '<title id="title">Fifty years in two settlements</title>',
        f'<desc id="desc">Twenty matched histories with four observations each year. {caption}.</desc>',
        '<rect width="1190" height="1090" fill="#fbf8f0"/>',
        '<g font-family="system-ui,sans-serif" fill="#203331">',
        '<text font-size="32" font-weight="650" x="32" y="49">Fifty years in two settlements</text>',
        f'<text font-size="16" x="32" y="81">Seasonal population · 0 to {top} residents · {caption}</text>',
        '<text x="896" y="81" font-size="17" fill="#006a72">Greyhaven</text><text x="1020" y="81" font-size="17" fill="#a84427">Alderwick</text>',
    ]
    for i, pair in enumerate(zip(*(panel[arm] for arm in series), strict=True)):
        x = 32 + i % 4 * 286
        y = 127 + i // 4 * 192
        assert pair[0].seed == pair[1].seed
        out.append(
            f'<g transform="translate({x} {y})"><text font-size="16" font-weight="650">Seed {pair[0].seed}</text>'
        )
        for pos, trial in enumerate(pair):
            y0 = 79 + pos * 79
            if trial.error:
                out.append(f'<text y="{y0 - 26}">Failed or unavailable</text>')
                continue
            for h in (0, 31, 62):
                out.append(f'<path d="M0 {y0 - h}h258" stroke="#d4dcd6"/>')
            for j, color in enumerate(("#006a72", "#a84427")):
                values = [30] + [r[j + 1] for r in trial.seasonal]
                coords = " ".join(
                    f"{k * 1.29:.1f},{y0 - value * 62 / top:.1f}" for k, value in enumerate(values)
                )
                out.append(
                    f'<polyline points="{coords}" stroke="{color}" stroke-width="1.7" fill="none"/>'
                )
        out.append("</g>")
    return "\n".join(out + ["</g></svg>", ""])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, default=Path("docs/acceptance"))
    args = p.parse_args()
    panel = {arm: read(args.folder, arm) for arm in ARMS}
    with (
        (args.out / "adaptation-panel.csv").open("w") as f,
        (args.out / "adaptation-exposure.csv").open("w") as g,
        (args.out / "adaptation-alerts.csv").open("w") as h,
        (args.out / "adaptation-participation.csv").open("w") as participation,
    ):
        out = csv.writer(f, lineterminator="\n")
        groups = csv.writer(g, lineterminator="\n")
        alerts = csv.writer(h, lineterminator="\n")
        participation_rows = csv.writer(participation, lineterminator="\n")
        kinds = (
            "appeal",
            "unmet",
            "resolved",
            "assistance",
            "refusal",
            "petition",
            "hearing",
            "ballot",
            "justice",
        )
        participation_rows.writerow(["arm", "seed", *kinds])
        columns = "arm seed days error living greyhaven alderwick births deaths deprivation food water mixed unknown missed required missed_drinks resident_days away_days greyhaven_empty alderwick_empty peak_rolling peak_fixed severe_onsets apprenticeships mentorships relocations elections unions digest".split()
        out.writerow(columns)
        groups.writerow(
            [
                "arm",
                "seed",
                "group",
                *Totals.model_fields,
                "missed_pct",
                "missed_per_1000_days",
                "dry_per_1000_days",
            ]
        )
        alerts.writerow(["arm", "seed", "town", "day", "kind", "start", "end", "deaths"])
        for arm, rows in panel.items():
            for trial in rows:
                row = trial.row(arm)
                assert trial.error or len(row) == len(columns)
                out.writerow(row + [None] * (len(columns) - len(row)))
                if not trial.error:
                    participation_rows.writerow(
                        [arm, trial.seed, *[trial.sources.get(k, 0) for k in kinds]]
                    )
                for a in trial.alerts:
                    alerts.writerow(
                        [
                            arm,
                            trial.seed,
                            *[a.get(k) for k in ("town", "day", "kind", "start", "end", "deaths")],
                        ]
                    )
                for key, v in sorted(trial.cohorts.items()):
                    if not key.startswith("person:"):
                        groups.writerow(
                            [
                                arm,
                                trial.seed,
                                key,
                                *v.model_dump().values(),
                                round(v.missed * 100 / v.required, 4),
                                round(v.missed * 1000 / v.days, 3),
                                round(v.missed_drinks * 1000 / v.days, 3),
                            ]
                        )
    for file, series, caption in (
        ("seasonal", ("confirm-base", "confirmation"), "Original above, revised below"),
        ("meals", ("offer-base", "offer"), "Earlier allowance above, perishable meal offers below"),
        ("requests", ("offer", "redirect"), "Meal offers above, revised requests below"),
        ("verdicts", ("redirect", "verdict"), "Before case review above, corrected hearings below"),
    ):
        (args.out / f"adaptation-{file}.svg").write_text(plot(panel, series, caption))
    if any(trial.error for rows in panel.values() for trial in rows):
        raise SystemExit("Incomplete rows retained")


if __name__ == "__main__":
    main()
