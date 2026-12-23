# V4 Python audit · 23 December 2026

**Reviewed revision** `6b96fe937d9a087cf18932bfca0ae53094e8c9ab` on
`v4/communities`. [Runnable offline cases](v4-python-probes.md) accompany
this report. All findings below are open. This review changes no rules,
tests, saves, acceptance results or milestone status.

## Decision

Keep Communities at **E4, agency**. Fix the comparison tools first, then
trace access to food for dependents before changing prices, mortality,
personality weights or model prompts. A child can be left hungry despite
affordable portions. An adult can repeatedly miss a willing host. A study
can report that a player acted when the purchase never occurred. Those
failures change what can be inferred from a loss or an apparent refusal.

Treat the original campaign as a **playable world with a bounded set of
actions and life events**. It can retain a promise, change a workplace and
replay a winter. It can also credit work after one minute, accept an unpaid
promise as kept, or describe successful travel while leaving the character
where they started. Those are immediate problems for the player even if
Communities never expands.

The two games are separate. `make play` runs the main campaign. `make community`
runs the E2 experiment. A feature in one does not establish that the other
has it. The [roadmap](../../ROADMAP.md) records completed scenarios and the
[Communities checklist](../../COMMUNITIES.md) already distinguishes those
from open acceptance criteria.

Four findings need immediate attention in the affected paths. **01** concerns
whether an intervention happened, **02** concerns duplicated observations,
**05** concerns the time limit on local trials and **16** concerns a rejected
lethal combat turn. For the main game, start with recovery and player control
in **23–26**.

## Scope and confidence

I parsed all **148 tracked Python files, 43,749 lines** under V4, inventoried
definitions, imports and calls, then read the paths behind the findings and
their adjacent tests. The detailed review concentrated on E2, its research
scripts and the main campaign. The older experiments received a narrower
review of their entry, scheduling, state and journal boundaries. This is a
risk-based audit. It does not certify every function or every Python route.

| Area relative to V4 | Files | Lines | Main responsibility |
| --- | ---: | ---: | --- |
| `src/living_world/*.py` | 13 | 4,011 | Main campaign, API, generation, mechanics, presentation and Store |
| `src/living_world/societies/*.py` | 9 | 2,209 | A, shared journal, metering and inspector |
| `societies/region`, `living`, `life` under the package | 43 | 10,532 | B, C and D experiments and their own worlds |
| `societies/communities` under the package | 24 | 12,298 | E2 simulation, entry, browser, local decisions and Ledger |
| `scripts` | 30 | 5,049 | Studies, trials, setup, replay, soak and governance |
| `tests` | 29 | 9,650 | Automated checks and fixtures |

Python 3.12.3, rules v3, E2 checkpoint v6, new two-town worlds with 60
founders, seed 42 unless specified. Main campaign probes used Veyra and
Ash with local rules. All databases were disposable. I used no live inference,
subscription, private campaign, new long trial or human/browser playthrough. Stubbed answers exercise the route to a question and the effect
of an answer. They say nothing about model quality.

`make check-agents`, `make lint`, strict mypy over `src scripts tests` and
`make test` passed. The first sandboxed test run stalled in the web test
harness. The isolated rerun completed **399 tests in 132.48 seconds** with
**96.25% statement coverage of `src/living_world`**. The coverage target
excludes the experiment scripts. `scripts/check.py:8–40` verifies checklist
structure, links and boundaries. Neither measure tests the truth of a
feature claim. Full web CI was outside this Python review.

## Where decisions and effects live

- In the main game `api.act → Store._command → game.play` parses and
  applies a turn. `simulation.advance` owns the clock, `mechanics.attempt`
  owns seeded checks and `present` renders the result. The store freezes a
  resolved candidate before presentation, then appends it after validation.
  Replay compares the saved world, events, answers, actor and time.
- In E2, the CLI and Python browser share `Ledger.run → play.prepare →
  play.step`. The clock reaches the next due event, completes tasks, starts
  orders, settles appeals and hearings and handles combat. At midnight
  `clock._day` resets labor, runs kin, economy, social activity, requests,
  government and personal reviews. Notices follow. A notice after this
  settlement can only affect a later opportunity.
- `economy.daily` receives freight, renews resources, posts prices and
  records opening capacity. Official reviews precede work. Water priority,
  contracts, purchases, work and distribution affect the resources left for
  meals. `provision.nourish → survival.settle → kin.death` connects intake,
  damage, succession and estates. `accounts` reconciles transfers, while
  callers decide who has authority, how much time passes and who learns of
  a transfer. A balanced transfer can still have the wrong payer or witness.
- `World.emit` assigns witnesses, causes and watch interruptions. The ledger
  indexes those audiences. A mistaken witness can therefore survive replay
  and appear in a player's journal. The inspector and player pages are
  separate. E2 reuses common rules, mechanics, database support, the journal
  schema, founder data, trait fields and D's local inference adapter.
  A–D use the older `archive.Journal` family. E2 has its own frame logic.
- E2 records accepted receipts separately from attempts and checks each
  replayed frame. This is valuable for finding the first divergence. Replay
  answers whether the same commands reproduce the same result. The study
  must separately check whether the intended commands were issued.

## Findings and regression criteria

**P0** blocks reliance on the affected comparison, outcome or operating
limit. **P1** changes a consequential result or removes a plausible option.
**P2** limits depth or a narrower path. Priorities describe impact, with
frequency unknown unless measured. Numbers in the owner column refer to
[adaptation steps](../../ADAPTATION.md). E means files
under `src/living_world/societies/communities/`, M means files under
`src/living_world/`. Line numbers refer to the reviewed revision.

**Command** means an offline turn through the actual store or ledger.
**Fixture** means isolated state or a direct domain call, sometimes followed
by the real clock. **Study** means the actual research code on disposable
data. **Stub** means a controlled reply, exception or clock. **Trace**
means source evidence only. The last column describes proposed work.

| ID · priority · owner | Classification and first failing link | Evidence and consequence | Repair and minimum regression |
| --- | --- | --- | --- |
| 01 · P0 · 0 | Defect · `scripts/community_branches.py:378–435`, `branch` | **Study.** Enter Ada, wait one hour, resume a “timely” arm with `buy 1 food`. It returned the intended purchase as the action and verified revision 4. Only routine authorization appeared in effects. The code checks differing action text, skips issuing a missing action once time has moved on, then labels the arm from the plan. | Validate the actual command sequence, timestamps, actor, targets, branch origin and pending work against the registered arm. Require one intended attempt and separately record success or obstruction. Reject missing, duplicate, late and extra actions. Retain legitimate interrupted resumes. |
| 02 · P0 · 0 | Defect · E `journal.py:448–480` → `scripts/community_observations.py:18–29` | **Study.** Advance to day 1, then one more hour. An unchanged daily intake counted twice. One quiet day and 54 adult-days became two and 108. At the same two-day endpoint, a single advance yielded 108 adult-days and a split at 25 hours yielded 162. The observer also runs at partial frame ends. | Separate event delivery from daily settlement callbacks. Count each completed settlement once. Compare one advance, split advances and resumed frames ending off midnight using identical endpoints. Preserve intervening events. |
| 03 · P1 · 0 | Defect · `scripts/community_grain.py:30–63` → E `play.step:839–860`, `freight.py:210–267` | **Study.** The late intervention returned one order and an empty actions list. Early returned two orders for one authorization and its lapse. Each wait resets events. The same event kind covers signatures, lapses and cancellations. Supply is regional, while meals and losses are Greyhaven's. | Collect each step before the next reset. Count distinct signatures, dispatches, deliveries, cancellations and lapses by destination. Reconcile to cargo and cash. Test early, late, wait and cancelled orders. |
| 04 · P1 · 0 | Evidence gap · `scripts/community_observations.py:30–54`, `community_trials.py:25–38,139`, E `appeals.py:191–216` | **Trace.** The assistance study counts three event kinds and omits the explicit `assistance` event for answering a request. It reads home at observation time. Endpoint population includes people away, while residence series exclude them. | Report the precise subset now. For broader claims capture household and residence at transfer time, reconcile independent assistance channels by transfer and avoid counting a water delivery twice. Test an answer, a move and a person away at close. |
| 05 · P0 · 0 / 5 | Defect · E `journal.py:264–290,407–435`, `scripts/community_trials.py:164–195` | **Stub.** A local autonomous one-second advance with a simulated 43,201-second frame returned normally and recorded 43,201,000 ms. The final-frame return precedes the limit check. Work on failed frames is absent from the accepted wall total. The trial script has a forecast gate, ordinary CLI advances do not. | Count elapsed attempts across failures, check before starting or resuming work and before another call, and flag final-frame overruns. Preserve already accepted results. Test below, at and above 12 hours, failed calls, pause and resume. No actual over-budget trial was run. |
| 06 · P1 · 1 | Design flaw · E `provision.py:331–463,474–502` → `exchange.spot:44–80` | **Fixture.** Effie needs three meals at one coin each. Remove Lark cottage cash, food and spare labor, leave market stock and isolate treasury relief. Balances 0, 1, 2, 3 yield 0, 0, 0, 3 portions. The caller requires full funding before calling the partial-fill exchange. | Allow affordable portions or specify a deliberate allocation rule with recorded reasons. Reconcile the remaining need, donor reserves and actual consumption. Compare several needy households in both claim orders so the first claimant cannot silently determine the policy. |
| 07 · P1 · 1 / 4 | Missing capability · E `appeals.request_help:254–292`, `plans.review:207–219`, `kin._dependent:891`, `provision.household_recourse` | **Fixture and trace.** Ten-year-old Effie has no appeal after the shortfall. Under-12s skip requests, under-18s skip personal review. Guardian payment, food against arrears, pooled supplies, care and labor exist. A ward's unmet need does not itself open a guardian's tracked request. | Give a present carer evidence of a ward's forecast shortfall and a choice to reserve, pay, seek help, arrange care or decline before harm. Record the recipient, authority, displaced use and retry. Compare an absent guardian, poor guardian, willing neighbor and player guardian without automatic consent. |
| 08 · P1 · 1 | Evidence gap · E `economy.py:258–271` → `survival.py:152–191,278–335` | **Fixture.** After two days without meals or drinks, set Jon to 5 health and give all three meals but no drink. Food injury 0, potential water injury 11, realized loss 5, death category `mixed`. It uses remaining hunger and thirst. Also, `after` is after work but before meals. Limit labels are sampled after fallback attempts. | Separate accumulated exposure, proximate damaging mechanism and capped loss. Capture affordability and access at each decision, then closing stocks. Test hunger recovery with lethal thirst, the converse, both active and a last portion sold between claimants. Preserve historical labels. |
| 09 · P1 · 2 | Defect · E `exchange.py:44–80` → `freight.post:27–58` → `plans.market_review:518–609` | **Fixture.** Alys sold two meals to the market. After posting and lowering grain to one, Mira's evidence said the market had “sold 2 recently”. Both directions increment `traded`. Funded unmet orders separately omit people with no purchasing power. | Split market sales from procurement. Keep funded demand distinct from observed deprivation. Show the same corrected facts to policy, local deliberation and players where entitled. Test purchases, sales and an unfunded need independently. |
| 10 · P1 · 2 | Defect · E `economy.py:218–240` → `freight.commission:210`, `draw_grain:245` | **Fixture.** Sign before the day-1 draw, remove each arriving lot to maintain demand and run one draw daily. Days 1–31 dispatch 31 lots of 72, then lapse on day 32. A promise of at most 30 purchases includes both endpoints. Automatic review can sign before the same day's draw. | Define the first eligible settlement and count 30 settlement windows. Test signing before and after the daily draw, blocked days, expiry, cancellation and paid cargo still in transit. |
| 11 · P1 · 2 / 4 | Architectural weakness · E `economy.daily` → `provision.py:253–255,304–329,435–445` versus `freight.present:391–403` | **Fixture.** With extra boards on day 7, public stores spent 24 coins and attributed the purchase to Ada whether she was eligible or jailed until day 9. The maintenance and treasury meal checks omit custody and health. | Distinguish standing public spending from a new personal decision. Store author, term, ceiling and revocation for standing duties. Use shared availability checks for new authorizations. Test custody, incapacity, vacancy, takeover and valid standing authority. |
| 12 · P1 · 2 / 6 | Defect · E `exchange.spot:64–71` → `state.World.emit:250–299`, `economy.py:288–296` | **Command plus fixture.** Move Mira to Alderwick, then let Alys buy one meal in Greyhaven through non-routine spot exchange. The transaction names both as witnesses. A public event also includes its actor by default even if remote. | Separate account ownership from witnessing. Require presence, delegated records or a delayed message. Check the viewer's history, watches and next prompt while absent, in transit and after return. Retain actual remote notices with a source. |
| 13 · P1 · 4 | Defect · E `politics.py:240–253,462–477,528–541,1030–1041` | **Command plus fixtures.** Ada diverts three Greyhaven coins and travels. Mira's audit finds nothing. Odo's Alderwick audit finds the Greyhaven withdrawal. In a separate hearing, Mira reports incident 1, Jon supports, then a new diversion and audit occur. The verdict consumes incident 5. The claim is keyed by person and the hearing reads current suspicion. | Keep distinct incidents with origin town, affected account and evidence. Bind testimony to submitted evidence, allow explicit amendments before closure and record exactly which incidents were decided. Test travel, two withdrawals, late evidence and the existing one-verdict rule. |
| 14 · P1 · 4 | Defect · E `politics.py:565,1069,1089–1095` → `clock.py:232–241,273–315` | **Fixture plus clock.** A one-day sentence imposed at midnight, 01:00, noon and 23:00 lasted 24, 47, 36 and 25 hours. The clock excludes release deadlines. Midnight settlement resets labor and processes the economy before release. | Put release in the event queue. Specify priority against a simultaneous shift, order or election. Test the last second of custody, exact release and a reload one second before it. Cover arrests and hearings. |
| 15 · P1 · 4 | Defect · E `kin.daily:1695–1704` → `_seek:1386–1410`, `hosts:1071–1101`, `_ask_bed:1158–1211` | **Fixture plus clock.** Give Ruan hunger 4 and close the road for 20 days. The clock logs a stay. In isolated retries on days 0, 2 and 4 he keeps selecting remote Bo. Asking Fara locally produces a bed offer. Remote hosts sort first and only index zero is tried. | Remember known barriers, reconsider another known contact and respect each host's availability, cost and consent. Test refusal, a full home, a closed route and later reopening. A failed letter is neither a preference to stay nor a host's refusal. |
| 16 · P0 · 4 | Defect · E `politics.combat:785–814` → `kin.death:779–809`, `state.check:302–326` | **Command.** As visitor Kestrel, threaten Ruan whenever no fight exists and otherwise strike him. After 16 commands, the next blow deals 34 against 6 health. Health becomes −28. The zero-only death test leaves him alive. The ledger rejects the turn, clears pending work and still replays through revision 17. The prior checkpoint is intact. | Clamp realized damage, resolve lethal outcomes once, link death to the fatal blow and scope `pending_harm` to a still-relevant warning. Test less than, equal to and greater than remaining health, a new encounter, surrender, succession and replay. |
| 17 · P1 · 4 / 6 | Design flaw · E `play.start:716–730` → `politics.incident:865–885`, `combat:753–795` | **Command.** Threat at second 60, then three strikes at 61, 62 and 63. Ruan went from 100 to 70 and Kestrel stayed at 100. Each strike chooses the attacker and brings the next exchange forward, overriding the 12-second interval. A stance watch can stop before the blow. | Schedule intent for the next legitimate opportunity. Test rapid commands versus waiting, defense, parley, a watched stance and the separate raid cadence. Retain the player's right to abstain. |
| 18 · P1 · 4 / 6 | Defect · E `clock.begin:93–118` → `social._contribute:402–420` → `economy.perform` | **Command from accepted project.** Alys and Ruan agree to gather. `contribute Ruan` and `work gather` both cost two labor and produce two food. They consume 60 and 7,200 seconds respectively. Only the literal work verb gets production timing. | Resolve work type and duration once for direct, scheduled and joint tasks. Retest a project close to its deadline, a midnight boundary, interruption, and the analogous `answer` versus `carry` water paths. |
| 19 · P1 · 4 / 6 | Defect and design flaw · E `play.py:786–795` → `social.react:16–90`, `state.emit:283–299`, `clock.advance:273` | **Command.** Kestrel tells Ada “Go away. I hate you.” ten times. Ada gains 10 trust and 10 affection in 100 seconds. With a speech watch she gains the same in zero seconds. Every exchange is treated as a friendly visit in both directions. A self-triggered watch stops the clock after awarding the effect. | Separate familiarity from positive evidence. Charge speech time before the next command or persist the remainder. Compare repeated abuse, ordinary conversation, refusal and actual aid, with and without a watch. Avoid deciding the player's feelings for them. |
| 20 · P1 · 6 | Defect · E `clock.travel:10–20` → `play.py:797–799` | **Command.** Watch journey, travel to Alderwick, wait five hours of the six-hour trip and turn back. Kestrel is immediately available in Greyhaven at second 18,000. Deleting the travel entry erases the return leg. | Track progress and return time. Reconcile provisions and reserved beds. Test immediate cancellation, late retreat, blocked roads, a moving household, reload and arrival. |
| 21 · P1 · 5 | Missing capability · E `decisions.py:47–66,109–124,323–387` | **Stub.** An observed reply with choice 3, decline, and words “I promise you the whole treasury.” was displayed verbatim. The free reply uses the words regardless of choice. The checks catch some digits and protected strings. They cannot establish meaning. No treasury movement or binding pledge occurred. | Bind consequential speech to allowed facts and explicit offers. Preserve room for attributed uncertainty and lies. Verify refusal, inconsistent choice and words, unsupported promises and follow-up after a real transfer. Score constrained recall separately from free dialogue. |
| 22 · P2 · 2 / 4 | Missing capability · E `politics.py:784,1017–1026`, `production.equip:171–190`, `freight.post:27–58` | **Trace.** Minting consumes `iron`. The normal production and quote paths use ore and parts. The power test supplies iron with `endow`. Combat looks for a `tools` inventory quantity while ordinary equipment is owned, condition-bearing assets. | Connect minting to a reachable input with authority and costs, or narrow the issuance claim. Resolve combat equipment from eligible assets or drop the unused modifier. Verify from founding through play without endowing a test item. |
| 23 · P1 · main recovery | Defect · M `persistence.py:147–183,351–401` | **Command plus stub.** Fail presentation after `work` freezes. Submit `look` at the same revision with a different key. It succeeds. Resume discards the frozen job as superseded. A branch lock serializes running writers but leaves unfinished work unprotected between calls. | Require resume, explicit abandonment or a fork before another branch turn. Preserve rolls and costs across reconnect. Test the same key, a different key, competing clients and a failed presenter. The accepted timeline itself remained consistent. |
| 24 · P1 · main agency | Defect · M `game.py:213–257,504–515` | **Command.** “Did I promise to pay you 100 coins?” creates a promise to Iria. `fulfill` removes it and awards trust at zero elapsed time. Balances remain 18 and 15. The action pops the oldest text without evidence of performance. | Require affirmative commitment. Tie measurable terms to delivery, amount and beneficiary. Let unstructured promises be reported or acknowledged explicitly. Test questions, quotations, negation, partial payment, multiple obligations and a missed deadline. |
| 25 · P1 · main agency | Defect · M `game.py:366–433,494–499` → `simulation.py:315–321`, `institutions.trial:319–322` | **Command.** Arrange 11 minutes for `release from confinement`, direct capture, then wait a minute. An ordinary appointment frees the captive. The label `tea` leaves them captive. Separately, Direction “I am uninjured” produces a significant wound. | Give custody its own typed deadline and authority. Keep labels inert. Parse affirmative Direction outcomes explicitly and clarify negation or ambiguity. Check escape, recapture, a real sentence and contradictory wording. |
| 26 · P1 · main time | Defect · M `game.action:516–518,609–616` → `simulation.advance` | **Command.** Arrange tea one minute ahead and help Harbour Guild. Progress goes from 0 to 2 at the interruption, with no completed contribution event. Personal projects also advance before the four-hour wait. Ordinary shifts already check completion. | Reserve work first and commit after time or explicit partial milestones. Check interruptions a minute in, immediately before completion, and at completion. Confirm progress, player record and public outcome agree. |
| 27 · P1 · main actions | Defect · M `game.parse:97–141` → `endeavor:152–210` | **Direct game.play call.** At Red Quay, `attempt cross the dangerous bridge to Anchor House` rolls “You manage it, but lose two hours” on seed 42. Location remains Red Quay. Seed 43 fails. The generic handler can declare success without a corresponding state transition. | Bind supported attempts to a concrete effect or ask for clarification before rolling. Preserve harmless expressive actions. Test a reachable route, guarded route, unavailable method and generic activity across all outcome bands. |
| 28 · P1 · main consent | Design flaw · M `game.py:519–524,669–683`, `institutions.crime:281–300` | **Command.** Tovan's Keepsake passes into Ash's custody on `borrow Keepsake` at zero cost and time. Ownership and `return` work. Any present owner holding an item qualifies with no lending decision, even though taking the same thing through theft carries risk. | Record an offer or an owner's acceptance, refusal, terms and return. Verify a stranger, trusted borrower, previous theft and overdue item. Preserve posted sales and distinguish physical custody from ownership. |
| 29 · P2 · older D | Defect · M `societies/life/journal.py:24–36` → `life/world.py:175–181` | **Fixture.** Enter with duplicate visitor name Ada. Validation fails after the separate fork commits. The unusable attempt leaves the child name occupied at revision 0. | Validate before forking or commit fork and entry atomically, as E2 does. Retry the corrected name. Defer until D maintenance because this path is separate from E2. |
| 30 · P2 · older B/C | Defensive gap · M `societies/region/engine.py:233–286`, `living/engine.py:197–217` | **Synthetic fixture.** Set Ewan's alive flag false in the starting state and fork. B and C allow entry and replay it. A and D reject the equivalent selection. I found no ordinary B/C death producer in these paths. | Reject invalid viewpoints on entry if these experiments are reused. This is a boundary inconsistency with no demonstrated impact on normal histories. |

## Which capabilities need a narrower description or more work?

### Main campaign

**Return visits reveal a lasting change, then repeat it.** I followed
the [vision](../vision.md) in Veyra. Ash promises Iria a return for supper,
goes to Anchor House and waits in 90-day blocks. I checked in on copies at
each boundary to leave the continuing control unchanged. For seed 43 Iria
was at Anchor House on day 91 and accessible back at Red Quay on days 181
and 271. Each time “How have you been?” produced the same reply about her
sister's boat and schoolroom. Her work counter rose from 27 to 61 to 99.
The supper promise remained outstanding. Across the 24 original residents
the number of finished pursuits was 14, 22 and 24. Seed 42 gave 11, 22 and
24. These two runs illustrate how that content runs out. They cannot establish a population rate.

`pursuits.py:14–68` spends time and money on four sessions, changes the site
and saves a recollection. That is a persistent accomplishment. The completed
pursuit then drops out of the options. `game.py:237–242` gives that one
recollection precedence over newer milestones. `society.py:143–155` asserts
that someone agreed to help on the sixth work session without an identified
helper or agreement. Personal projects also finish after three increments
regardless of materials or the title's meaning. Let residents revise or
retire goals, choose collaborators who can refuse, fail, continue quietly
or pursue something else. Select a response from changes since the last
meeting. Compare helping, breaking a commitment, keeping it and staying away
with the same seed. A quiet interval should remain a valid answer.

**Character and Faction have limited authority.** `simulation.py:120–240`
offers eligible residents work, rest, a qualifying visit, passing on a report
or their one pursuit. Principals get daily consideration and others generally
get weekly consideration. Locations change by assignment. Dusk returns NPCs
home. Before completion the faction votes are wait, invest one, invest one or
invest two. Afterward purchases, relief and paid vacancies have effects.
`institutions.py:94–183` settles against a shared stock and periodic outside
shipments. These are useful choices within a small economy. Expand travel,
work conflicts, attendance, individual sponsors, dissent, negotiation and
alternative uses of money before promising deep institutional deliberation.
For marriage, `society.py:25–32,97–140` records partners and feelings but
announces joined households without updating residence or household membership.
Let both parties choose living arrangements and check inheritance afterward.

**Custom worlds use a shared structure.** `generation.py:246–297,333–402`
accepts generated cultures, sites, goals, institutions and a mystery.
Routes follow list positions, ages follow an index formula, the first three
residents start with the player and missing pursuits get a generic commission.
The same keepsake and tools recur. Authored packs load additional family and
calendar data through `initialize`. The custom path skips that call.
The Story Guide receives the premise and question (`persistence.py:427–441`).
Describe the feature as generation within this structure. For broader
settings, validate authored geography, ages, initial kinship, occupations,
equipment and local obligations together. Give the guide a spoiler-safe
current scene and visible unresolved matters. Test two settings where the
same intended action should have different requirements. Live Architect,
Character, Faction and Guide quality remain unverified here.

### Communities

**An available action is different from a considered action.** I reduced
Greyhaven market grain to one measure in a fresh world using
`accounts.consume` and advanced through the first midnight. The current
path is `clock._day → economy.daily → plans.market_review →
freight.draw_grain → freight.orders`. There is no separate experimental
market switch on this route. The old [engineering audit](community-engineering-audit.md)
describes an earlier revision.

| Mira's position | Supply decision observed | Greyhaven dispatch by Mira |
| --- | --- | --- |
| Autonomous policy | Authorized the reserve | 72 grain |
| Local route, stub selects authorize | Two options presented, authorized | 72 grain |
| Local route, stub selects retain | Two options presented, explicitly retained usual arrangements | 72 flour under ordinary trade |
| Player occupying Mira's role, no instruction | No automated supply decision | None |
| Custody through day 2 | No supply decision | None |

The last two rows contain no refusal. The flour dispatch is also important.
Declining the emergency purchase preserved another way of buying supplies.
This one-day check demonstrates authority and dispatch only. It does not
demonstrate delivery, production or a meal reaching a particular child.

`plans.py:207–343,443–486,518–609` ranks a predefined set, suppresses
repeated reviews and sends selected dilemmas to private judgment. Official
grain and water decisions offer two choices. Much routine allocation, aid,
lodging and voting remains policy-driven. Log why a review did not run,
which facts and alternatives were available, permission at execution, the
actual obstacle and the next reason to revisit. Keep those diagnostics
private. Separate candidate coverage, judgment quality and consequences.
The [current checklist](../../COMMUNITIES.md) already records unreliable
changed-evidence choices. A successful deterministic test cannot close that gap.

**Trace access as well as physical capacity.**
`water.distribute:363–434` accounts for sources, stores, carriers, jars,
time and queue position. `shelter.mend:28–75` consumes materials and labor.
`survival.stocktake` estimates processing capacity in a particular order.
A capacity estimate cannot establish who knew of spare supplies, could
authorize a work shift, could deliver before a deadline or had duties that
took precedence. Preserve an ordered account of attempted sources, payment,
permission, carrier, time and remaining deficit at the point of choice.
Compare alternate schedules under identical opening supplies before
attributing harm to scarcity or personality.

The [existing adaptation report](adaptation.md) recorded 39,233 of 60,313
missed portions among children under twelve and 60,155 in Alderwick. Those
are overlapping breakdowns. It also reported 247 deprivation deaths and
food still on sale at three severe alerts. These historical counts motivate
the next review. The small cases above cannot assign a share of those losses
to a specific rule, establish intentional withholding or revise past totals.

**Player interaction is still command-driven.** E `play.py:574–606` offers
ten suggested methods or clarification for an unrecognized local action.
The player must affirm the proposed method. That preserves control. Expand
the range of supported objectives and ask only about the missing target,
method or consent. `I feel` records an event, while `I intend to` sets a goal.
`clock.py:30–32` moves the displayed site and `kin.near:131–142` generally
uses the whole town for contact. Describe town-scale contact accurately.
If a private conversation or a race to reach someone matters, give those
sites meaningful access, hearing and travel constraints.

**Exit and long-term consequences need wider tests.** In the two-town world
`kin._migrate:1557–1568` sends the actor to the host search. The automatic
season away on that path belongs to the single-town branch. A lack of such
departures cannot establish a wish to stay. Give people feasible alternatives
with route evidence, a destination, consent, care for dependents and a way
to return. Check what happens to a real debt, a child, a post and a workplace
after departure or death. Preserve the existing estate, kin and apprenticeship
mechanisms when adding alternatives.

The [matched play report](adapt-play.md) already records an effect from
taking over a resident and gaps in natural shortage, authority, migration
and carrier opportunities. A watched action, a deliberately late attempt,
routine takeover and an unentered history answer different questions. Keep
them separate. Audit the saved command histories for finding 01 before
relying on a resumed comparison. There is no evidence here that the published
48 branches contained the constructed error.

## Repair sequence and evidence to retain

1. **Verify the measurements.** Address 01–05 before using the affected
   reports or scheduling expensive inference. Add tests of the scripts with
   interrupted and non-midnight histories. Keep the original reports at
   their own revisions. Record unmatched endpoints and deaths explicitly.
2. **Protect play and persistence.** Fix 16 and 23 first in their respective
   games. Cover near-lethal damage, retries and branches. Then check time,
   consent, access and witness boundaries in 11–14, 17–20 and 24–28.
   Test player commands through the journal in addition to domain helpers.
3. **Explain one dependent's first missed portion.** Work backward to the
   last affordable delivery or shift and forward to consumption. Isolate
   06–10 and 15 with fixed stocks, willing and unwilling helpers, a blocked
   route, an absent guardian and a nearby unaffected case. Compare missed
   portions, lost work and harm to other households. Keep rule corrections
   separate from threshold changes.
4. **Check depth after correctness.** Revisit the same people over multiple
   seasons, vary the player's action and keep quiet controls. Verify recorded
   reasons for action and inaction before considering further local inference
   under the project's benchmark and time rules. Keep E4 active and defer
   kingdom expansion.

The closest existing tests are useful starting points.
`tests/test_communities_power.py:41–54,100–124,354–384` supplies minting
material, exercises one player strike, and checks repeat judgment with a
manual midnight release. `tests/test_communities_social.py:146–154` checks
joint labor directly. `tests/test_play.py:153–161,238–246,351–359,481–489`
checks recall, ownership, timing and consistency. Add the neighboring
negative and interruption cases from the findings table alongside them.
