# Fifty years in Greyhaven and Alderwick

**The fifth pass is playable. The weakest part is deciding when to change
course.** A merchant with ample cash let the town run out of grain. Entering
as that merchant a month earlier, the player could buy time until harvest.
When we offered the same purchase to the autonomous merchant, the order
of two answers often determined her choice.

[Play from the saved history](../communities-play.md) or
[follow the grain comparison](community-grain.md). The rest of this page
contains spoilers.

## The evidence

| Question | What we saw | Where to check |
| --- | --- | --- |
| Can ordinary households adapt? | Without imported parts, labor on repairs rose from 124 to 232 hours in 33 days. Without flour, milling rose from 103 to 169 hours. | [Economy](../communities-economy.md) |
| Does cooperation depend on circumstances? | The same two people with an existing grudge cooked together when they needed each other. Giving one enough money to buy supper changed that choice. Correcting a false allegation also changed willingness to help. | [71 policy controls and paired cases](community-controls.md) |
| Can a life affect a grandchild? | Luz taught Edri to mill grain. Edri taught Evan. The second gain cites the first. Two children inherited during a food shortage and later died. | [Three generational traces](community-lineage.md) |
| Does participating matter? | Nine of twelve sampled cases differed from inaction at day 90. Three public votes left no measured lasting change. | [36 matched player branches](community-interaction.md) |
| Can someone play through the history? | Both visitor and resident completed 100 turns, then repeated the route on new branches after changes to factual replies. The driver checked visible controls, travel, interrupted waits, promises and replay. | [Browser results](community-browser.md) |
| Does the local model follow changing evidence? | In the last cohort 361 of 400 choices matched the stated goal. Both answers matched in 166 of 200 pairs. Four of five merchant choices changed with option order. | [Model studies](community-local.md) and [grain experiment](community-grain.md) |

## Time and cost

The E2 seed-42 history began with 30 people in each town. It ran without
a player. The world used individual policies for everyday life and the
verified local Qwen3 4B model for difficult choices. Each stage continued
from the prior checkpoint and replayed from the founding state. All
figures are cumulative.

| Elapsed | Revision | Greyhaven / Alderwick | Local questions | Input tokens | Output tokens | Computation seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 day | 1 | 30 / 30 | 5 | 953 | 30 | 3.671 |
| 30 days | 2 | 30 / 30 | 6 | 1,155 | 36 | 4.497 |
| 1 year | 14 | 30 / 30 | 15 | 2,908 | 90 | 11.736 |
| 5 years | 63 | 39 / 37 | 57 | 11,093 | 342 | 45.108 |
| 50 years | 611 | 3 / 49 | 1,695 | 333,813 | 10,170 | 1,405.953 |

The day-one extrapolation exceeded twelve hours. By year five the
population-adjusted forecast was 571 seconds. The measured run took
2.46 times that forecast. The two generation commands together took
24 minutes 48 seconds including verification. The twelve-hour limit
was never approached. The journal counts time spent simulating and
waiting for replies in committed frames, excluding the subsequent
checkpoint writes and offline replay. Inference alone took 1,344.4
seconds. Peak resident memory of the Python process was 91,524 KiB,
excluding the model server and GPU. Stored frame contents for this
line occupied about 175 MiB before SQLite indexes and auxiliary tables.
The final state digest is
`83973dc1752fb865d2713a1827d01f6b0b345f229b37a8660b1ac40eb43ca760`.

The 343,983 tokens cover the founding history only. Diagnostic cohorts,
the earlier E1 run, play and comparisons have separate costs. No game
request went to a subscription, paid API or remote fallback. These local
tokens cannot establish a weekly Codex percentage. Claude remains untested.

## What changed over fifty years

There were 135 births, 143 deaths, 66 partnerships, 100 apprenticeships
and 113 completed projects. Seven founders, fourteen children of the
founding generation, twenty-five in generation two and six in generation
three survived. There were 29 broken commitments and 319 expired appeals
without help. The birth and death counts reconcile with 52 living people.
The chronology contains 484,733 events, of which 245,489 were food aid.
Many are repeat transfers within households. Counting them as distinct
relationships would greatly overstate the social depth.

In the [seed-42 policy control](community-panel.csv), 152 lived at year
50. There were 160 births, 24 deprivation deaths, 92 completed projects,
6,163 missed portions and 37,678 coins in outstanding wage claims.
The local history had 98 deprivation deaths, 5,641 missed portions and no
remaining wage arrears. The two histories experienced different populations,
exposure and later draws. A lower missed-meal total in the history with
more deaths does not mean food was more secure. These endpoints cannot
isolate the effect of a particular model choice.

A closer comparison concerns Giles. He inspected the survey on day one
in both histories. The policy filed the petition on day two and recovered
the disputed strips on day four. The local model saw the claim 56 times.
It chose routine 38 times and the common table 17 times before filing on
day 9,242. Events 182005 and 182006 record the choice and request. Two
days later Ned announced the transfer at event 182029. Giles died aged
75 on day 13,698. Levin succeeded to his estate. The claim was actionable
for decades. The records do not establish a convincing reason for waiting
that long.

## Audit of contested decisions

The audit takes evenly spaced positions among choices with at least two
options, then follows direct event links. All selected choices were
private and among the alternatives shown. “Repeated” compares the most
recent earlier contested choice by that actor in the same sampling mode.
“Effect” includes an attempted action that ran into an obstacle.

| Sample | Actors | Repeated | Repeated despite changed options | Linked effect | Kept routine |
| --- | ---: | ---: | ---: | ---: | ---: |
| 200 mixed decisions | 64 | 102 | 29 | 137 | 63 |
| 200 private model decisions | 43 | 145 | 63 | 32 | 168 |

Six decisions overlap. The mixed sample contained 124 policy choices and
76 private model choices. Of the 137 linked effects, 76 were gifts to
market stores and 21 were obstacles. In the model sample inheritance
planning was offered 180 times. The remaining 32 choices beyond routine
included 27 market gifts. The full model history offered a will on
1,448 of 1,695 calls. It recorded 1,444 choices to keep a routine, 216
contributions to stores and only three decisions to make a will.

The test is a structural audit supplemented by reading cases. It is not
a blind human assessment of 400 unique lives. A resident's priorities
can be reasonable even when their choice differs from a policy score.
The concentration on wills and a single kind of gift points to a narrow
set of competing alternatives and repeated review of unchanged concerns.

## Where acceptance stops

Keep E4 open. Expand the evidence available to a decision maker about
foreseeable consequences and previous refusals. Measure position bias on
fresh cases and suppress redundant invitations to make the same decision.
Only promote a change if it also preserves the ability to decline,
privacy and the stability of ordinary routines. The word choice in
unconstrained conversation still produces unfounded reports.

The region can sustain real cooperation and lose an entire town.
Synchronized deprivation remains too steep. No spontaneous military
muster occurred in the panel. Intervention tests cover a limited clash,
and ordinary proximity is still town-wide. This experiment cannot yet
support conclusions about kingdom-scale diplomacy or realistic population
equilibrium. Keep expansion and subscription testing on hold.

## Reproduce

The following review commands read the installed `e-generations` journal.
Replay consumes the recorded replies. The audits print private evidence.

```sh
export PYTHONPATH=src
make community ARGS="--line e-generations replay"
.venv/bin/python scripts/community_audit.py --line e-generations --count 200
.venv/bin/python scripts/community_audit.py --line e-generations --count 200 --mode deliberation
.venv/bin/python scripts/community_lineage.py --line e-generations
```

To generate another history, use a fresh line and the verified local
service described in the [play guide](../communities-play.md). Review
the first four checkpoints before launching the second command. A new
generation can differ from the saved run.

```sh
PYTHONPATH=src .venv/bin/python scripts/community_trials.py history --line another-coast --days 1825
PYTHONPATH=src .venv/bin/python scripts/community_trials.py history --line another-coast --days 18250
```

## Verification

With the local model server shut down and `PYTHONHASHSEED=849`, all 46
preserved lines replayed. These comprised the earlier five-year E1 diagnostic,
the 50-year E2 history, 36 sampled intervention branches, four grain trials
and four browser stories. Replaying a child also verifies its source revision.
The standalone V4 `make ci` run passed 313 tests with 96.32% Python coverage,
type and formatting checks, browser controls and long campaign checks.

At the repository root the governance check still reported the missing
root `SKILL.md`. Formatting reported 21 files outside Communities. Root
typing reported four unused ignores in the earlier save routes and an
overload error in the fourth-pass life world. The separate root test run
had 6,748 passes and four failures in governance and the older playtest
soak harness. Those results are outside the standalone V4 test count.
