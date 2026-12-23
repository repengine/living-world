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

### Review after implementation

The following checks refer to `5ce8f23` unless a later revision is given.
The [experiment report](adaptation.md) preserves the failures and
comparisons, including changes prompted by the long runs.

| Phase and findings | Change and independent challenge | Limits |
| --- | --- | --- |
| 0 · A0, A14 | The runner uses one spawned worker per condition. Daily observations precede clearing. Exceptions produce failed rows. The ledger counts rejected and pending submissions separately. Reversing the six historical arms preserved digests. In the new world day one had 60 drink requirements and 180 food requirements. | A terminated process may leave an incomplete file. The panel explicitly marks missing rows. |
| 1 · A1, A2 | `clock` schedules work before crediting its yield. `survival` records intake, concurrent injuries, lost work and recovery for residents and travelers. Reconciled the five cohort partitions with ledgers. The mixed, meals-only and drinks-only tests check both diagnosis and outcome. | One shift of kitchen capacity is an estimate. A missing miller at closing cannot on its own explain a death. Earlier warnings are in the journal. |
| 2 · A3, A4 | Employment, gifts and extra shifts have independent permissions. Test Mira at 89, 90 and 91 before settlement. All order 72 flour while available. Custody blocks all three. Expired quotes, the buyer's consent, separate purses, outstanding freight, death and transfer of cargo have negative tests in `test_adaptation.py`. | The four-day quote, shared freight capacity and seller's replenishment estimate are coarse. No full market for negotiated credit or joint expeditions. |
| 3 · A5 | Priority now precedes competing contracts. Travel debits provisions. Rotation with 15 drinks for 30 people over seven days gives each three or four. A sick person needs actual help. Split withdrawals cannot evade a drinking reserve. Draining and disabling works during the second controlled drought added 90 missed drinks and 69 missed portions over three days. | Care initially consumed the last hour needed to fill a jar. Matched three-measure trips, recovery time and pre-shift access corrected that case. Seed 53 then exposed missing field decisions. See `27cbcc7` and the follow-up meal rule in `0b59506`. |
| 4 · A6–A9 | Recheck presence, hours and consent on promises and delivery. Merge public hearings, permit independent challenges, record objections and require eligible labor. Nominees and hosts can decline. Estate, office, cargo and lodging transfer separately. Tests cover refusal, separate voting authority, travel, household care and return. | No general requisition power. A person beyond the region has unobserved circumstances. Household and friendship decisions remain simplified. |
| 5 · A10–A11 | Ordinary days call the same pre-work assessment, with local or policy decisions. The supplier can decline. A changed arrival deadline reopens deliberation. Unchanged facts and an unrelated menu change do not revive a will. A four-way fixed-seed test separates order from judgment. | Changed-fact accuracy fails. A receipt proves which choice was made. It does not explain motive. |
| 6 · A12 | Shared time scheduling, dated entry from an earlier frame, visibility checks, unspent waits, interruption, replay and branch-only takeover have regression cases. Phone and desktop trials exposed a clipped sentence. Strip an incomplete trailing clause at the grammar limit without another call. | The diary, display and automated checks cannot establish human understanding. Dialogue still makes unsupported assertions. |
| 7 · A13 | Sample daily before choosing branches, include unentered controls and keep failed cases. Compare stocks and people at the same elapsed times. Preserve temporary losses and publish subgroup denominators. An independent intake observer reproduced the same terminal digest in all 80 paired histories. | A day-boundary screen can miss intraday opportunities. Founder comparisons exclude person-days when one side was absent. |
| 8 · reopened findings | Check both falling stocks and effective access. Drought exposed that `conserve` was reachable only by explicit instruction. The severe Alderwick cases exposed a relief estimate that assumed everyone could buy. The lineage audit caught a lost proficiency link when a method immediately followed a lesson. `0b59506` records both edges and tests their presence. | The first local history still has one broken direct edge, excluded from proof. The later access comparison and remaining losses belong to separate builds. |

The century review also exposed repeated ballots after the last eligible
voter died. `8ed6573` skips those records. The repeated histories kept
the same populations. The private Timeline now groups the preceding
warnings, decisions, requests and town orders separately from direct
causes on a death record. A branch and event number bound the query.
The inspector excludes later events, and the player cannot access the
private list. The test covers false matches to other people and towns.

A final review of the first local deprivation death branched four actual
deliberations in `27cbcc7`. The alternatives script verified the prefix
and original response before changing one decision and using policy
continuations. In two branches the hearing approved spending that the
treasury could not cover. The old logic made the person eligible to ask
again with no new evidence. It also lacked the recipient of an unanswered
appeal when selecting the next contact. In `47bd359`, two paired tests
check the consequence of hearing an unfunded result, a second contact's
availability, the time limit, and an unchanged friendship. A new request
can still fail. Only a recent personal experience changes the choice.
The tests cover access to food, with other needs left independent.

A further defect appeared when petitions doubled. The excess was
concentrated in complaints. A single suspicion survived every judgment,
and a hearing could use knowledge held by a bystander. In `2791b61`
a complaint vote binds the incident numbers submitted by supporters.
The same evidence cannot support a second detention. The earlier
allegation remains on record. The test
`test_same_incident_cannot_reopen_after_verdict_but_new_evidence_can`
checks two witnesses, rejection, detention, release, another audit,
a reload and a genuinely new withdrawal. The study now attributes
petitions by matching their event number to the hearing subject.
Where an earlier trial lacks this measurement, use the corresponding
revision to reconstruct it. Do not classify by the speaker's motive.

The cross-system review used separate readers for physical survival, continuity
and play. Deterministic regression cases live in `test_adaptation.py` and
`test_communities_{survival,authority,player,world,kin,power,economy,browser}.py`.
The `community_reference`, `community_trials`, `community_crisis` and
`community_exposure` scripts complement the focused cases.
