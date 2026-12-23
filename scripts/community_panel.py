"""Publish the complete control panel with a common scale for comparable annual traces."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from pydantic import BaseModel


class Trial(BaseModel):
    label: str
    seed: int
    days: int
    alive: int
    population: dict[str, int]
    births: int
    deaths: int
    hunger_deaths: int
    missed: int
    projects: int
    journeys: int
    unions: int
    apprenticeships: int
    domestic: int
    outside: int
    arrears: int
    sources: dict[str, int]
    annual: list[list[int]]
    digest: str


def plot(rows: list[Trial]) -> str:
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 900" role="img" aria-labelledby="title desc">',
        '<title id="title">Fifty years in two settlements</title>',
        '<desc id="desc">Annual population in Greyhaven and Alderwick for twenty policy simulations, seeds 41 through 60. Greyhaven empties in run 44. Both towns decline in run 48.</desc>',
        '<rect width="1080" height="900" fill="#f7f5ee"/>',
        '<g font-family="system-ui,sans-serif" fill="#203331">',
        '<text font-size="32" font-weight="650" x="32" y="49">Fifty years in two settlements</text>',
        '<text font-size="16" x="32" y="81">Each chart starts with 30 residents in each town. Dots mark the population at year 50.</text>',
    ]
    for i, (place, color) in enumerate([("Greyhaven", "#006a72"), ("Alderwick", "#a84427")]):
        x = 36 + i * 165
        out.append(
            f'<path d="M{x} 111h26" stroke="{color}" stroke-width="3"/><text x="{x + 36}" y="116" font-size="16">{place}</text>'
        )
    out.append(
        '<text x="1039" y="116" text-anchor="end" font-size="15">Same scale throughout · 0 to 120 residents</text>'
    )
    for i, r in enumerate(rows):
        x = 32 + i % 4 * 257
        y = 151 + i // 4 * 145
        out.append(
            f'<g transform="translate({x} {y})"><text font-size="16" font-weight="650" x="0" y="0">Seed {r.seed}</text>'
        )
        for t in [0, 30, 60, 90, 120]:
            out.append(
                f'<path d="M0 {118 - 0.8 * t}H230" stroke="{("#9faeaa" if t == 0 else "#dfe2db")}"/>'
            )
        for j, color in enumerate(["#006a72", "#a84427"]):
            values = [30] + [a[j] for a in r.annual]
            assert len(values) == 51 and max(values) <= 120
            coords = " ".join(
                f"{k * 4.6:.1f},{118 - 0.8 * value:.1f}" for k, value in enumerate(values)
            )
            out.append(
                f'<polyline points="{coords}" stroke="{color}" stroke-width="2.25" stroke-linejoin="round" fill="none"/>'
            )
            out.append(f'<circle cx="230" cy="{118 - 0.8 * values[-1]:.1f}" r="3" fill="{color}"/>')
        out.append("</g>")
    return "\n".join(out + ["</g></svg>", ""])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("matrix", type=Path)
    p.add_argument("confirmation", type=Path)
    p.add_argument("--out", type=Path, default=Path("docs/acceptance"))
    args = p.parse_args()
    rows = [
        Trial.model_validate_json(x)
        for path in [args.matrix, args.confirmation]
        for x in path.read_text().splitlines()
    ]
    assert len(rows) == len({(r.seed, r.days) for r in rows}) == 71
    with (args.out / "community-panel.csv").open("w") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(
            "trial seed years living greyhaven alderwick births deaths deprivation_deaths missed_meals unions projects apprenticeships relocations domestic_coins outside_coins unpaid_wages thefts musters final_digest".split()
        )
        for row in rows:
            out.writerow(
                [
                    row.label,
                    row.seed,
                    row.days // 365,
                    row.alive,
                    row.population.get("Greyhaven", 0),
                    row.population.get("Alderwick", 0),
                    row.births,
                    row.deaths,
                    row.hunger_deaths,
                    row.missed,
                    row.unions,
                    row.projects,
                    row.apprenticeships,
                    row.journeys,
                    row.domestic,
                    row.outside,
                    row.arrears,
                    row.sources.get("theft", 0),
                    row.sources.get("muster", 0),
                    row.digest,
                ]
            )
    fifty = [r for r in rows if r.label == "region" and r.days == 18250]
    assert len(fifty) == 20
    (args.out / "community-population.svg").write_text(plot(fifty))


if __name__ == "__main__":
    main()
