# What sustains two settlements

The strongest evidence is that identical people can choose differently when
their alternatives change. The most serious weakness is the speed of collapse
once water runs out. Headcounts alone conceal this.

## Scope and reproducibility

These are deterministic policy trials. Each starts from a separate opening.
A year is 365 days. People outside the region remain alive and keep their
possessions. Annual traces count those present. In the [full panel](community-panel.csv),
the endpoint includes living people temporarily away, grouped by home town.
Each row retains its final state digest. [Detailed regional rules](../communities-economy.md)
and [individual and kinship rules](../communities-kin.md) describe the accounting.

Run the commands from `v4/`. The matrix uses seeds 41 through 60 and repeats
41 through 45 for a century. The first three confirmation seeds were also used
during a rules transition. We retained those results and added three fresh
confirmations, 613, 907 and 1279. No history was discarded for having an empty
town, shortfall or unusual outcome.

```sh
export PYTHONPATH=src
export PYTHONHASHSEED=271
.venv/bin/python scripts/community_trials.py freight
.venv/bin/python scripts/community_trials.py matrix --workers 12 > /tmp/community-matrix.jsonl
.venv/bin/python scripts/community_trials.py holdout --workers 3 > /tmp/community-confirmation.jsonl
.venv/bin/python scripts/community_panel.py /tmp/community-matrix.jsonl /tmp/community-confirmation.jsonl
PYTHONHASHSEED=158 .venv/bin/python scripts/community_losses.py 44 48
```

| Group | Histories | Living at end, min / median / max | Births | Deprivation deaths | Missed portions | Joint projects |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Greyhaven, 1 year | 20 | 29 / 30 / 30 | 0 | 0 | 0 | 0 |
| Region, 5 years | 20 | 73 / 81 / 86 | 479 | 0 | 498 | 687 |
| Region, 50 years | 20 | 30 / 135 / 177 | 3,165 | 921 | 138,503 | 2,986 |
| Region, 100 years | 5 | 74 / 104 / 171 | 1,373 | 715 | 56,812 | 1,574 |
| Confirmation, 50 years | 6 | 115 / 138 / 146 | 902 | 200 | 35,568 | 985 |

Counts other than endpoint ranges sum across each group. The groups with the
same seeds have overlapping early years. A project requires a completed
agreement and contributions. Food aid and everyday household work have
separate records. Missing one portion counts once even if the resident later
recovers. Deprivation includes thirst. A large number of skipped portions can
reflect a larger population exposed for longer.

![Annual population of Greyhaven and Alderwick in twenty matched histories](community-population.svg)

Nineteen of twenty regional histories still had both towns occupied at year 50.
Two century histories had at least one annual observation with a town empty.
All five ended with both towns occupied. Travel, settlement and succession
can put people back in a place. These trials do not establish a stable
carrying capacity. The regional trials at year 50 had between 0 and 44,103
coins of unpaid wage claims, median 7. Domestic coin rose from 7,173 to a
median of 40,509.5, backed by finite counterpart accounts. A bounded price
rule and large outside market remain strong assumptions.

## Tests of dependence

- Keep the same grudge and the same people. Give the proposed cook enough
  money to buy one meal. The shared supper changes from two contributions
  and two meals to refusal with both ingredients retained. Cooperation leaves
  the prior harm in memory.
- Retract a false theft allegation. The listener who previously withheld a
  portion offers it. The accused never stole anything in either history.
- Deny delivery of parts or flour separately and together. With parts denied,
  33-day repair labor increases from 124 to 232 hours. With flour denied,
  grinding increases from 103 to 169. With both denied, the totals are 232
  and 164. All four matched histories feed all residents for those 33 days.
  Starting reserves and the availability of novices matter. The additional
  outside-closure cases allow only selected inter-town lanes. No flour was
  actually delivered in those cases, so they cannot isolate its effect.

The autonomous counts put these demonstrations in context. For example,
the seed-42 regional policy run has 92 completed projects and 53 broken
commitments at year 50. It also records 946 requests that remained unmet
at the deadline. People often buy and eat immediately and keep little to
spare. The residue of a shortage is concentrated among those for whom
ordinary recourse has already failed. Repeated unmet appeals and routine
visits still need scrutiny. A counted exchange alone says little about its
importance.

## When the spring goes dry

These two cases were chosen **after** inspecting the population paths. For
each, replay the same first 42 years, copy the complete state, then follow
the last eight years under three conditions. The unchanged controls matched
the original final digests with a different Python hash seed and daily
observation. The recharge control doubles natural replenishment without
refilling the reservoir. The reserve control exercises a new order by each
local office holder. It gives drinking water precedence over production
without increasing the supply. Imposing the order in this comparison does
not establish that either chair would have proposed it spontaneously.

| Seed | Rule after year 42 | Greyhaven / Alderwick, year 50 | Deprivation deaths, both towns, 50 years | Missed portions, 50 years | Worst single day in Greyhaven, final 8 years |
| --- | --- | --- | ---: | ---: | ---: |
| 44 | Existing use | 0 / 61 | 128 | 7,004 | 30 |
| 44 | Double recharge | 25 / 92 | 82 | 10,929 | 8 |
| 44 | Drinking first | 38 / 83 | 74 | 18,393 | 9 |
| 48 | Existing use | 13 / 17 | 146 | 12,674 | 24 |
| 48 | Double recharge | 90 / 18 | 82 | 17,785 | 7 |
| 48 | Drinking first | 82 / 22 | 88 | 20,784 | 10 |

In seed 44 the coastal spring reached zero on 20 days in the final eight
years. In seed 48 it reached zero on 53. Synchronized illness and abrupt
losses remain too easy. The order can reduce a peak while leaving people
hungry. A focused matched test also changes work performed that day when
the same thirty residents compete for the same thirty measures of water.
The controls do not establish the size of the effect for other populations.

## Authority and conflict

The political tests use explicit interventions. No autonomous muster occurred
in the panel. In a fresh seed-42 world, taking office as Hugh and ordering a
raid moves eight coins to Alderwick and obstructs the road. Cato, Fenn and
Sol each lose fifteen health by hour 23. Parley delays the sixth exchange
beyond the observation window. Withdrawing, closing the crossing or losing
enough volunteers prevents fighting. Separate tests cover witnesses,
unsupported allegations, contested land, the command of the Sea Lark, tax
limits, minting, arrest, release, ballots and a player's right to remain
passive under threat. Armed conflict currently represents one short clash.
Formation tactics, occupation and extended campaigns remain outside this
evidence.

## Development failures retained

An early integrated run lost all 64 people including four births. Sixty-one
deaths followed deprivation. Another ended year 50 with nineteen people.
Unsold food, inaccessible wages and harvest losses could coexist. Subsequent
rules allow payment in goods, reserve seed from prior harvests, open fields
within the local acreage, and allow volunteer cooks and household repairs.
An earlier pre-shelter panel still recorded 910 deprivation deaths over
twenty 50-year runs. A separate seed-9 diagnostic left a single person in
Greyhaven. E2 retains the severe outcomes above. These versions changed
several rules, so their totals cannot isolate the effect of any single one.
