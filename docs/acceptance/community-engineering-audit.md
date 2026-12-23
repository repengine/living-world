# Communities engineering audit

**Reference** `a447bdc`, reviewed at `228d2f0`. No differences in V4 source,
tests or scripts. The preliminary review used seed 42, E2, fresh households
and fixed answers. No inference or long trials were needed. These are
mechanism failures. Their impact on whole histories needs separate study.

## What can run

`__main__.py` selects a world. The browser uses the same ledger.
`journal.Ledger.run` prepares a command, guards the pending revision,
invokes `play.step`, checks the world and commits the frame. A question
uses actor, prompt, seed and grammar for reuse. A frame can replay
exactly even when the question was never offered. For autonomous days
`clock._day` orders weather, labor reset, family changes, scheduled orders,
the economy, optional market review, relationships, appeals, government,
personal reviews and finally player notices. A warning in the last step
cannot change an injury already settled that day.

| Action | Policy | Standard local | Local with market review | Player |
| --- | --- | --- | --- | --- |
| Four-day purchases | Delegate and pledge required | Same | Same | Delegate excluded even with routines |
| Emergency grain | No direct review | No direct review | Delegate may decide after work | Merchant signs or resident petitions |
| Drinking priority | No chair proposal in plans | Same | Same | Chair orders or resident petitions |
| Donate to an appeal | Personal policy after deadline | Same | Same | Explicit act |
| Estate, claim or occupation | Weighted alternatives | Selected dilemmas call model | Same | Explicit action subject to role |
| Advance and return | Command checkpoints | Receipts retained | Same | Wait, watch, resume and branch |

With 200 grain at opening, ordinary day-one advance left 146 in all
three autonomous modes. Only the experimental mode asked Mira about
buying. A recorded stub chose to wait. Scoring the other two as refusals
would invent choices. In an ordinary transaction, `exchange.spot` checks
affordability, transfers coins and goods and updates trade. `accounts.verify`
counts cargo as well as stores. This catches lost goods but cannot prove
that a purchase had permission. Delivery changes the buyer's stock. Work,
cooking and access must still succeed before `provision.nourish` feeds anyone.

## Initial findings

Each row starts open. Critical findings block the affected conclusion.
High priority findings affect interpretation or an important opportunity.
Follow the function names in the Communities package unless a script is named.

| ID, phase, priority and class | Source, small case and consequence | Repair and verification needed |
| --- | --- | --- |
| A0 · 0 high evidence gap | `community_trials.control` clears events periodically. `community_losses.follow` searches warning prose. Exactly 30 drinks for 30 people counts as dry after all drink. Reused workers can leak experimental patches. | Isolate conditions, retain failures and count actual exposure. |
| A1 · 1 critical design flaw | `provision.nourish` adds three hunger for a missed drink. Feed Jon twice with an empty spring. Zero missed meals, hunger six, health 90. At 500 water, zero hunger and health 100. Plans and illness consume this state. | Separate intake, impairment and recovery. Reconcile mixed causes. |
| A2 · 1 critical defect | `clock._execute` bypasses duration. Kestrel's gather cost two hours but an instruction due in one minute yielded two food after 60 seconds. | Share scheduling and test interruption. |
| A3 · 2 critical design flaw | `economy.settle` sets pledge once. `freight.orders` suppresses the whole dispatch cycle. Set Mira's independence before settlement to 89, 90 and 91. Leave ten grain. Flour ordered was 72, zero and zero. Provision, production, shelter and politics also read it. | Separate job from gifts and labor. Preserve refusals. |
| A4 · 2 critical defect | `freight.authorized` allowed jailed Mira to order 72 flour. `ship` let Bess send 36 boards and debit player Odo's market 72 coins. `orders` reads exact distant stocks and funds. Cereal surplus ignores incoming lots. | Require authority on both sides, bounded bids, pending cargo and consistent succession. |
| A5 · 3 critical defect | `economy.daily` protects water only around workday. With Ada reserving 30 drinks and no refill, hiring Vera for a hearth shift via contracts first leaves 29. Traveling Jon draws from origin. Seven days with 15 drinks leaves some at health 24, others at 100. | Guard competing withdrawals, account for carried water and rotate claims. |
| A6 · 4 critical defect | `appeals.present` and `settle` allow jailed Ruan with no hours to satisfy Alys's private request after 18 hours. Coins fall from 14 to 13. `social.react` and bonds in `ties` can remember an impossible favor. | Check capacity at commitment and settlement. Compare trust after refusal and correction. |
| A7 · 4 critical defect | `politics.hearing` lapses when chair away, leaving votes behind. Two road requests create two hearings. Alys and ten-year-old Effie carry a repair with no labor, cutting closure from day 100 to three. | Independent review, consolidated petitions, eligible voters and real work. |
| A8 · 4 critical defect | `kin.death` passes office to a child until freight selects Cato. Kit inherits food across a closed road. `kin.move` and `World.living` let Ruan at 11 health leave seven days, unchanged after three. | Separate estate and mandate. Account for survival away. Test return. |
| A9 · 4 high missing capability | `plans.alternatives` offers cash relief and road repair. `implement` maps other petitions to pasture. An empty treasury leaves the actual need untouched. | Offer water and grain independently and trace changed plans. |
| A10 · 5 critical design flaw | `plans.market_review` signs delegate, empty grain and affordability. With a fixed wait and grain 450, 150, one and zero, only 450 and zero called. The merchant test checks exhaustion but misses the last useful day. | Compare danger and arrival deadlines including paid freight. Verify normal scheduler. |
| A11 · 5 high architectural weakness | `plans.review` signs the entire ranked menu. A gift can reopen an unchanged will. `decisions.Question.prompt` supplies an answer index. `community_study` swaps order between people. | Remember evidence per decision. Compare orders at fixed sampler seed. |
| A12 · 6 critical defect | `play.step` truncates 90-day wait to 30 after interruption. Browser selects day zero on day one of two-day advance. Roof inquiry reveals remote state. CLI turn enter mutates base. | Retain deadlines, reconstruct entry on child and restrict observation. |
| A13 · 7–8 high evidence gap | `community_branches` samples commitments with three player arms only. `community_panel` summarizes annual endpoints and fixed chart range. Temporary extinction and late arrivals disappear. | Retain loss windows and include unentered branches. |
| A14 · 0 high defect | Ledger deletes work on invalid command. Scheduled unknown dance consumed a stub receipt of eight tokens, then showed zero usage. | Persist attempt costs apart from accepted decisions and replay. |

The review followed representative paths through the runtime, entry points,
ledger, policy, inference, family, authority, production and accounts. The six
Communities test files and nine study scripts are the starting evidence.
The 33-day blockades, merchant exhaustion and signature tests cover useful
properties. Exhaustive command combinations, later generations, actual model
quality and historical death counts remain unverified by these probes.

## Follow-up

Record changed rules, tests, unaffected controls, remaining risks and revisions
as repairs proceed.

### Phase 0 · A0 and A3

The isolated runner exports `a447bdc` for each arm, verifies the checksum
of the copied founding frame at revision 578, then uses offline policy
for 365 days starting at day 17,275. Only the trade arm removes the
single pledge check from the exported freight function. The pledge arm
changes Anya's personal flag instead. The emergency orders start immediately.
All six final digests matched their own reverse-order repeat with
`PYTHONHASHSEED=849`. No inference was used.

| Change | Regional deprivation deaths | Missed portions | Greyhaven after a year |
| --- | ---: | ---: | ---: |
| None | 97 | 3,573 | 2 |
| Routine authority alone | 7 | 2,170 | 89 |
| Anya's whole pledge | 3 | 1,674 | 97 |
| Drinking priority | 97 | 3,573 | 2 |
| Grain order | 0 | 291 | 99 |
| Both orders | 0 | 291 | 99 |

The initial count of 96 includes only those present at entry. At day 25
there were 98. Greyhaven was empty at day 90 in the control and later
resettled. The wider pledge reproduces the reported three deaths. The
difference of four cannot be assigned to one of its other uses without
another comparison. The new rules must allow a merchant to work while
declining personal contributions.

Run from `v4/` with a stable standalone copy of the old ledger. The script
never writes the journal. Use the older package through an export for all
historical policy comparisons.

```sh
export PYTHONPATH=src
.venv/bin/python scripts/community_reference.py "$COPY"
PYTHONHASHSEED=849 .venv/bin/python scripts/community_reference.py "$COPY" --reverse
BASE=$(mktemp -d)
git archive a447bdc src rules | tar -x -C "$BASE"
PYTHONPATH="$BASE/src" .venv/bin/python scripts/community_trials.py freight
PYTHONPATH="$BASE/src" .venv/bin/python scripts/community_trials.py quick
```

Eight freight cases matched the original digests in fresh workers, also
in reverse order at hash seed 184. The first four had 60 survivors and
zero misses by day 33. Cutting parts increased repair hours from 124 to
232. Cutting flour raised milling hours from 103 to 169. Baseline seed 42
had 60 alive at one year and 76 at five years with four and six misses.
Each job has a fresh interpreter, failures retain the input and produce a
nonzero exit. Outcome summaries still need direct exposure accounting.
