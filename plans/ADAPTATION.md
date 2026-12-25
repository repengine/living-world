# Communities under pressure

> **Historical reference.** This checklist describes an earlier build. Its active
> phase, operating instructions and budgets are superseded. Use [the design](DESIGN.md)
> and [current roadmap](ROADMAP.md) for consolidation and the open E4 requirements.

**Original plan for the [Communities agency experiment](COMMUNITIES.md).**
Work in Greyhaven and Alderwick, starting with the same 60 people. The question is
whether ordinary people notice a problem, find help, decide what to do and live
with the consequences. A quiet season, a costly compromise and a preventable
disaster can all be credible outcomes. Nothing schedules a crisis or requires
anyone to save the town.

### Implementation status

The [audit and follow-up](docs/acceptance/community-engineering-audit.md)
and [measured results](docs/acceptance/adaptation.md) cover phases 0–8.
Checks below indicate implemented and exercised work. An open item may
have working parts or a completed test with a failed threshold.

The first open engineering question is distinguishing actual access failures
from depleted physical capacity in the same household across time. The
direct intake records work. Reconstructing every earlier feasible option
still requires a researcher and controlled replay. The private inspector
now links the last month of warnings, choices and orders from each death.
The first local case exposed unanswered requests and two unfunded relief
hearings in alternative histories. Reviewing the resulting petition count
then exposed repeated judgments on the same evidence. Both repairs are
covered by the [follow-up review](docs/acceptance/adaptation.md).

**E4 stays open.** The local model failed changed-evidence choices.
Century runs lost entire settlements. No kingdom work follows.

**Original audit procedure (completed).** Read the implementation and challenge
its assumptions before running another long history. Fix the underlying
mechanisms, then establish whether a person can act in time and make a
defensible choice from the evidence they have. Review the code before and
after each phase. Keep the player in every stage. Hold expansion to kingdoms
until the final review.

| Steps | Question to settle | Evidence |
| --- | --- | --- |
| Preliminary audit | Which behaviors can the current code actually produce and measure? | Source traces, small counterexamples and prioritized repairs |
| 0–1 | Why did people go without food or water? | Matched histories and the first missed chance to act |
| 2–3 | Could help physically reach them in time? | A delivery or project traced through to the people it helped and the work it displaced |
| 4 | Can people organize, object, learn or leave on their own? | A second shortage and the influence of experience from the first |
| 5 | Does the model respond to evidence consistently? | Same choices in different orders, then different facts in the same order |
| 6 | Can a player recognize and change an unfolding situation? | Matched branches and return visits |
| 7–8 | Do improvements survive changes of place, people and generation? | Twenty fresh regional histories and an audit of every collapse |

## What changed the diagnosis

| Evidence | What it establishes | What remains open |
| --- | --- | --- |
| [Greyhaven grain crisis](docs/acceptance/community-grain.md), founding revision 578 | On day 17,275 Anya held both offices. Her independence was 90, her pledge was false, the market had 32,198 coins and 1,260 grain. Alderwick had 22,759 grain and the outside store had 24,000. | A distant stock figure alone says nothing about permission, surplus, transport or delivery before injury. |
| [Matched player branches](docs/acceptance/community-grain.md) | Buying early cost 602 coins. Buying 30 days later cost 720. Both branches had 99 coastal residents after 90 days and no new deprivation deaths. Without the order, Anya died on day 58 after entry. | The inaction branch ends at her death. The original playerless history continued and lost 97 more people to deprivation over the crisis. |
| [Twenty regional controls](docs/acceptance/community-panel.csv), seeds 41–60 | The saved rows total 921 deprivation deaths, 138,503 missed portions and 2,552 living at year 50. The [water comparisons](docs/acceptance/community-controls.md) already show that protecting drinking water can also reduce meals. | The older engine combines hunger and thirst. A dry spring near a death is evidence of exposure, insufficient to classify its cause. |
| [Local decision studies](docs/acceptance/community-local.md) and [history audit](docs/acceptance/communities.md) | 166 of 200 pairs were correct in both circumstances. Four of five merchant decisions changed with option order. Making a will appeared in 1,448 of 1,695 deliberations. Three wills resulted. | The playerless policy controls contain no model calls. Better prompts cannot explain or resolve their losses. |

The first investigation focused on the emergency order. An earlier condition
determined whether ordinary trade ran at all. In `economy.settle`, independence
below 90 sets a pledge used for household contributions. `freight.orders`
consults that pledge before it will perform any routine trade. The same flag
also appears in emergency consent and volunteer labor. Changing Anya's entire
pledge would affect several behaviors at once.

Claude's independent experiments give us three replication targets. They are
reported observations, separate from the checked-in results.

- A model-free year from the crisis reportedly produced 97 deaths under
  existing arrangements, three with ordinary trade restored and zero with
  an early standing grain order. Reconstruct the precise starting date and
  intervention before claiming an exact replication.
- Roughly 571 of 921 deaths reportedly followed an empty spring within ten
  days. Check the interval and count each person once. Trace the sequence of
  missed drinks, meals, illness, production loss and injury.
- With both emergency measures imposed, Claude reported 640 deaths, four
  histories with 20 or more losses in a month, 2,904 survivors and 222,240
  missed meals. The original comparison had ten such histories. Determine
  how much of the extra hunger comes from longer lives, interrupted work,
  water diversion, unequal access and exhausted imports.

## A concrete standard for believable behavior

A miller sees shorter flour runs. She knows she has two children to feed,
remembers a neighbor who once lent her a cart, and can see a posted grain
price. She cannot see the next town's private reserves. She might ask a carter
what is for sale, offer labor, pressure the merchant, or protect her own
pantry. The carter can decline because of an earlier unpaid debt. Another
resident can offer a guarantee. If the grain arrives without fuel or anyone
well enough to grind it, the intervention can still fail.

This is a test example. Do not assign these actions to particular founders.
The same processes must work after the founders die, with unfamiliar
occupations and with a player occupying any of the relevant roles.

For every important episode follow the chain below.

1. **Circumstance.** What physically changed, who owns what, and how much time remains?
2. **Observation.** Who learned about it, when, from whom and with what uncertainty?
3. **Opportunity.** What could each person attempt, what would it cost and whose agreement is needed?
4. **Choice.** What did the person choose, defer or refuse, and which evidence or standing instruction supported it?
5. **Execution.** Did the action start, consume resources, get interrupted, arrive and actually help?
6. **Aftermath.** Who benefited, bore the cost, changed their mind, remembered it or later challenged the account?

A blank link is a diagnostic finding. Never fill it with an invented motive.

## Preliminary engineering audit

**First deliverable.** Before phase 0, record the review in
`docs/acceptance/community-engineering-audit.md`. Inspect the current code
and compare it with reference revision `a447bdc`. Use source, existing
evidence and small offline probes. Reserve long runs, new model calls and
the confirmation seeds for the later experiments.

### Trace the whole system

- [x] Inventory the runtime under `src/living_world/societies/communities/`,
  the dependencies it actually calls, the browser and command entry points,
  `tests/test_communities_*.py` and `scripts/community_*.py`. Record reviewed
  areas and gaps. Follow behavior across files wherever ownership changes.
- [x] For each consequential action, trace the real caller through scheduling,
  observation, available choices, permission, execution, settlement and later
  reaction. Record who can write the relevant state, who reads it, when it
  expires and what causes a fresh decision. Follow failed attempts too.
- [x] Compare the same situation under ordinary autonomous policy, local
  deliberation, a player taking the role and any special experiment switch.
  Mark each action reachable, conditional, unavailable or unverified. Identify
  the exact condition and whether the distinction serves a purpose. Verify
  reachability through the clock or a real command as well as direct calls.
- [x] Work backward from harm and forward from an ordinary successful day.
  Check whether evidence survives journaling, replay and reporting. Trace a
  helpful intervention through to the recipient and the cost to someone else.

| Area | What to inspect and challenge |
| --- | --- |
| Architecture and time | In `state.py`, `resources.py` and `clock.py`, map shared flags, duplicated authority, update order, stale caches, unused paths and configuration defaults. Can an earlier update silently erase a later choice? |
| Economy and work | Follow an order through `economy.py`, `accounts.py`, `exchange.py`, `freight.py` and `production.py`. Reconcile prices, wages, ownership, reserves, labor, cargo and payment. Who can commit another person's money? |
| Physical survival | Trace a meal and a drink through `provision.py`, `production.py`, `shelter.py` and `kin.py`. Check units, renewal limits, priority, illness, work capacity, injury and recovery. Can two causes collapse into one statistic? |
| Individual behavior | Follow a need through `plans.py` and the daily scheduler. Inspect hard thresholds, omitted options, default choices, repeated deferrals and the evidence that causes reconsideration. |
| Cooperation and knowledge | In `appeals.py`, `social.py` and `ties.py`, follow a debt, promise, refusal and correction. Does a later decision use what the individual learned? Who never heard it? |
| Public authority | Trace mandates, hearings, votes and succession through `politics.py` and the market. Test a vacant post, a conflicted office holder and a disputed order during transfer. |
| Generations | Follow care, skill, property, obligations and knowledge through birth, migration, incapacity and death in `kin.py` and its callers. Check for lost claims and knowledge acquired without a source. |
| Model integration | Inspect `decisions.py`, `plans.py` and `journal.py` for missing evidence, option bias, suppression, response validation, retries and reuse of past answers. Can a model ever see the choice being scored? |
| Player and persistence | Trace `__main__.py`, `play.py`, `browser.py`, `book.js` and the ledger. Check visibility, consent, elapsed time, interruption, branching and equivalent physical consequences for the same authority. |
| Tests and measurement | Read fixtures, assertions, worker setup, sampling and aggregation. Look for bypassed prerequisites, expected answers copied from the implementation, mixed run modes, lost failures, double counting and survivor bias. |

### Start with three reproducible cases

These isolated checks establish how the reference functions behave. Their
impact on whole histories still needs a matched comparison.

1. **Trade authority.** In seed 42, set Mira's independence before
   `economy.settle` first initializes her pledge. Leave ten measures of grain
   in Greyhaven's market and call `freight.orders`. At 89 the market ordered
   72 units of flour. At 90 and 91 it ordered nothing. Trace every reader
   of the pledge. Change only the authority for routine trade in the first
   trade repair. Check that declining a donation remains possible.
2. **Reconsideration.** With the experimental market review enabled and a
   fixed reply to wait, reduce grain from 450 to 150 to one to zero. The
   merchant was asked at 450 and zero. Inspect the signature in
   `plans.market_review` and the test
   `test_merchant_can_wait_reconsider_and_order_without_player`. Add a case
   where waiting one more day loses the last viable delivery and a control
   where an identical report brings no new information.
3. **Availability by mode.** Trace `clock._day` into `plans.market_review`.
   Only the combination of `w.local` and `MARKET_MODEL` reached the question
   in the isolated check. Use a recording stub to verify which histories
   actually select this configuration through the ordinary entry points.
   Distinguish an unavailable option, a suppressed review, an explicit refusal
   and a failed delivery in the report. Preserve offline operation.

### Prioritize repairs

Keep one findings table in the review. For each entry record the revision,
function and caller, intended behavior and rationale, observed behavior,
smallest reproducer, affected people and modes, consequence, severity,
owning phase, proposed repair and verification status. Mark a suspicion
as unverified until traced. Link fixes to commits and regression tests.
Prioritize errors that corrupt observations, violate consent or conservation,
or silently remove a person's last viable response. Then weigh the harm,
frequency and number of other systems that depend on the affected rule.

| Classification | Response |
| --- | --- |
| Defect | Reproduce the violated rule, repair the implementation and retain the failing case as a regression test. |
| Design flaw | Explain why the implemented rule is implausible. Revise it and any tests that encode the old assumption. |
| Missing capability | Specify who needs the action, what they know, its cost and consent, and how success or failure changes the world. |
| Architectural weakness | Identify coupled responsibilities or duplicate rules. Simplify ownership and verify unaffected behavior. |
| Calibration issue | Test nearby values after the mechanism works. Report sensitivity and tradeoffs. |
| Evidence gap | Improve observation or measurement and leave the conclusion open until verified. |

**Audit exit.** Account for every area above. Identify the first broken
link for each confirmed failure and assign it to the earliest affected
phase. Repair defects in the comparison tools before trusting their output.
Block only work that depends on an unresolved finding. Record lower-impact
deferrals and their reasons. A completed review does not close its findings.

## Code review and improvement in every phase

Apply this cycle to phases 0–8, including the experimental tools and final
analysis. Keep a short record alongside each phase's evidence.

1. **Review before editing.** Revisit the relevant findings. Read the live
   callers, guards, writes and consumers. State what should be possible and
   why. Choose a failure case and a nearby case where the rule should hold.
2. **Improve the implementation.** Reproduce the problem at the smallest
   useful scale. Correct the cause, remove unnecessary complexity and add
   missing behavior. Separate structural cleanup, rule changes and tuning
   so each can be checked. Record why an existing rule was retained when
   the review finds it sound.
3. **Review the finished change.** Read the diff and unchanged neighboring
   paths in a separate pass. Try to disprove the fix using a different actor,
   timing or constraint. Check tests against the intended behavior. Use an
   independent reviewer where available for cross-system changes.
4. **Verify and decide.** Run focused regressions, then an integrated short
   case through the ordinary entry point. Compare both outcomes and costs.
   Record the change, remaining risks and evidence for proceeding. If a
   larger trial exposes a surprise, keep its result, reduce it to a small
   case and reopen the responsible review before repeating affected work.

Close a phase when its review and checks are recorded and no unresolved
finding undermines its claims. Keep engineering completion separate from
the longer studies in phase 7. If those studies overturn a claim, reopen it.

## 0. Establish a fair comparison

- [x] **Review and improve the trial tools.** Trace a seed from the command
  line through worker setup, world creation, sampling and the published
  table. Make the actual run mode and active rules visible. Check that a
  failed run remains in the table and a deliberately changed condition
  affects only its own worker. Reconcile a short case by hand.
- [x] Use `a447bdc` as the reference implementation. Record the simulator, rules,
  fixtures, Python environment, seed, model and experiment configuration for
  each comparison. Keep historical reports and original saves untouched.
  Use a disposable checkout of that commit for historical replay.
- [x] Develop directly on the current Communities implementation under
  `src/living_world/societies/communities/`. Replace obsolete logic and
  remove redundant experiment switches after testing. No old-save loader,
  migration project or permanent duplicate resolver is required. A fresh
  world should use the improved behavior by default.
- [x] Extend `scripts/community_trials.py`, `scripts/community_losses.py`
  and `scripts/community_panel.py`. Start one clean process per seed and
  condition. Pass explicit configuration to each worker. Repeat a subset
  in reverse launch order and under a second Python hash seed. Compare
  state digests, event totals and individual outcomes. Record crashes,
  empty towns and interrupted attempts.
- [x] Verify the existing day-33 freight cases. Use the published seed-44
  and seed-48 water failures to design short controlled cases. Reserve the
  full baseline reproduction for phase 7. Read a copy of the historical
  crisis at its original revision using the reference code. Construct a
  small, independently checked crisis fixture for the new code. Label it a
  reconstruction. Separately test natural shortages in fresh worlds.
- [x] Define one-change comparisons for the short cases. Start with
  the original rules, routine trade alone, drinking priority alone, grain
  orders alone, and both orders. Document trigger, timing, consent assumptions
  and stopping rule for each imposed intervention. Use these as measures of
  what is physically possible. Run each comparison as its mechanism is
  repaired. Score autonomous behavior separately.

**Exit evidence.** A verified short baseline, an input manifest, a crisis
timeline and a list of discrepancies. If an outside experiment lacks an
exact trigger description, qualify the nearest specified comparison.

## 1. Identify the bottleneck while people can still respond

The main work belongs in `state.py`, `resources.py`, `economy.py`, `production.py`,
`provision.py`, `clock.py`, `journal.py` and the inspector in `browser.py`.

- [x] **Review and improve attribution.** Follow `clock._day` through
  `economy.daily` and `provision.nourish` to the injury and the published
  count. Check when travel, water withdrawal and work occur. Replace
  inference from warning text in `community_losses.py` with recorded
  exposures. Verify the report against a hand-counted mixed shortage.
- [x] Separate missed meals, missed drinks, accumulated hunger, thirst,
  illness and injury. Preserve the cause of each warning through recovery
  or death. Permit multiple contributors. Keep the final injury distinct
  from earlier causes and explicitly mark cases with insufficient evidence.
- [x] At the start and end of a workday account for available workers and
  hours, dependents, stores, seed, pending shipments, water withdrawals,
  processing capacity, spoilage, price, purchasing power and unpaid claims.
  Track a day's intended consumption as well as actual consumption.
- [ ] Measure edible coverage using ready portions plus what available
  people, tools, fuel, water and time could turn into meals. Do not count
  the same grain as seed, flour and food. Keep prospective imports separate
  from delivered supplies. Calculate travel, preparation and distribution
  time before judging a remedy timely.
- [ ] Distinguish empty stores, unaffordable goods, refusal, lack of access,
  lack of workers, a blocked route and a failed or late intervention.
  Record the first limiting condition and any later limits. Mark who could
  observe each sign. A market delegate knows local books. A villager may
  see a queue or hear a dated quote. A researcher can inspect both towns.
- [x] Use the existing clock. Settle arrivals and current commitments,
  observe and choose before competing withdrawals, reserve actual costs,
  recheck when work completes, then settle consumption, injury and memory.
  Carry information from one stage to the next. No purchase can reach
  yesterday's hungry resident.
- [ ] Aggregate routine daily flows. Preserve individual evidence for first
  warnings, changed conditions, choices, refusals, failed attempts, transfers
  affecting a shortage and material outcomes. Link the inspector from a
  death back to its warnings and the last plausible opportunities.

**Tests.** Feed everyone with an empty spring. Withhold food with plentiful
water. Combine both, remove one input at a time, and examine illness during
the same period. A full barn with no mill, fuel or labor must have a distinct
diagnosis. One continuous advance, daily advances and save/resume must agree.
A player waiting through visible danger gets an opportunity to act before
the next irreversible consequence when warning is possible.

## 2. Restore ordinary trade and give people alternatives

The main work belongs in `economy.py`, `freight.py`, `accounts.py`, `exchange.py`,
`provision.py` and `plans.py`.

- [x] **Review and improve the whole purchase.** Trace `freight.authorized`,
  `orders`, `commission`, `draw_grain` and `dispatch`. Check differences in
  eligibility, who can spend the buyer's funds and how pending lots count
  against demand. Make the authority repair separately from pricing and
  quantity changes. Review both settlements' books after delivery.
- [x] Split the merchant's standing authority from household pooling,
  donations, extra shifts and willingness to accept a new public commitment.
  Audit every use of `pledge`. Ordinary purchasing and selling follow the
  accepted job mandate. Independence can influence supplier choice, margin,
  reserve size and desired discretion. A refusal to trade needs a specific
  reason, a date and an owner.
- [ ] Give the merchant a visible purchasing mandate with limits on spending,
  debt and reserved seed. Record when it is suspended, renewed, disputed or
  transferred. Preserve player control when the merchant is a player.
- [ ] Replace arbitrary surplus multiples with an estimate of the seller's
  own needs until replenishment, uncertainty, obligations and transport.
  Keep a buffer. A nearby market may reasonably sell only part of a lot,
  demand payment, counteroffer, extend credit or refuse.
- [ ] Replace direct decisions based on invisible remote stock with dated
  requests, offers and trade reports. Preserve the distinction between
  hearing of grain, obtaining a quote, securing a lot, paying for it and
  receiving it. Let a resident or group of buyers use a carrier or make
  the trip themselves when the official channel fails.
- [x] Route private purchases, standing orders and public relief through
  the same accounts and freight logic. Respect household permission, road
  capacity shared by competing consignments, travel, load, tolls, custody,
  spoilage and the outside market's finite inventory and cash. Never pay
  twice for cargo already in transit.

**Tests.** Hold every other input fixed and sweep independence through 89,
90 and 91. No threshold alone should shut down trade. Repeat with the
merchant absent, jailed, dead, replaced, unwilling to donate, or controlled
by the player. Test a solvent buyer with an empty market, an insolvent buyer
with food on sale, a neighbor with grain but no safe surplus, a washed-out
road, a paid shipment delayed during succession and a genuinely exhausted
region. Show which actual meals an affordable delivery made possible.

## 3. Make hardship uneven and give water a real cost

The main work belongs in `provision.py`, `production.py`, `resources.py`,
`shelter.py`, `kin.py` and `social.py`.

- [x] **Review and improve allocation.** Trace the spring reserve through
  work, release, household use and recovery. Check what a traveler can draw
  and whether position in the daily queue determines repeated deprivation.
  Correct custody and access before adjusting injury rates. Reconcile every
  measure in a small case with competing farm and household claims.
- [x] Keep food and water as separate physical constraints. Hungry people
  may be fed but still thirsty. A person need not lose both a drink and
  three meals because the spring was empty. Replace the single deprivation
  penalty with explicit exposure, impairment, recovery and incapacity.
  Treat these as game rules to calibrate against observed behavior.
- [x] Give people and households finite storage. Water must be collected,
  carried, stored, consumed and possibly lost. Deduct withdrawals from the
  source. A full household jar, an able helper or an earlier delivery
  buys time. Travel consumes provisions. Account for people in transit
  once, and prevent access to the same store from both towns.
- [x] Let age, existing health, workload, shelter, caring responsibilities,
  accessible reserves, friendship and actual help change exposure and
  ability to recover. Keep a distinction between inability and unwillingness
  to help. Track who carried water for whom and what work was sacrificed.
  Never stagger deaths by adding arbitrary random delays.
- [x] Allocate scarce water according to access, accepted rules and competing
  claims. A drinking priority protects households but can reduce milling,
  baking, livestock or crops where the process uses water. Record the
  displaced output. Rotate equally placed claims deterministically and
  test that names and container iteration order do not decide survival.
- [x] Offer conservation, rationing, hauling from a reachable source,
  sharing stored water, repair and a new well. A well requires access to
  land, prospecting, labor, materials, maintenance and a finite groundwater
  source. Commit its cost over time. A poor site can yield little or fail.
  A cistern captures water only when conditions permit. No action creates
  an unbounded supply. A project too slow for this week can still matter
  next summer.
- [x] Treat the loss of work capacity as part of the crisis. Let a healthy
  novice help grind grain, fuel an oven, cook a smaller batch or care for
  dependents when the usual worker cannot. The substitution consumes time
  and inputs and may yield less. Allow real failure when everyone is too ill.

**Tests.** Compare equal settlements with one changed condition at a time.
Use enough water for drinking alone, an empty spring with full jars, a full
spring with no carrier, a full barn with too few healthy cooks, and an early
versus late well. Reverse names and input order. Compare a sick dependent
with and without a willing helper. A poor, well-supported household can
outlast a wealthy isolated one when supplies cannot be bought. Confirm who
pays the cost and what other work is left undone.

## 4. Turn unmet needs into individual and collective action

The main work belongs in `plans.py`, `appeals.py`, `social.py`, `politics.py`,
`kin.py` and `clock.py`. Use the same underlying actions for a player,
a resident acting privately and a person exercising a public mandate.

- [x] **Review and improve access to action.** Start with a rejected request.
  Check whether the result reaches `appeals.request_help`,
  `plans.alternatives`, `plans.implement` and the relevant political or
  household actions. Give people a way to pursue a viable alternative on their
  own. Recheck a justified refusal and its effect after succession.

### Recognize and respond

- [ ] Wake someone when their situation materially changes. Examples include
  a failed purchase, a dependent missing a drink, an offer expiring, a
  carrier failing to arrive, a repeated refusal or the loss of a worker.
  A regular market report can give a merchant earlier warning than other
  residents. Let multiple reports share one underlying event.
- [ ] Generate alternatives from what this person believes, including
  asking for information or doing nothing. Evaluate urgency, time to help,
  expected benefit, danger, duties, reputation, means and the cost of
  displacing work. A remedy that looks possible can fail when attempted.
  Record why a practical alternative was unknown, unaffordable, rejected,
  displaced or missed.
- [ ] Replace the recurring request for coins when money cannot help.
  Someone denied a cash payment might seek food, water, tools, transport,
  employment, credit, a shared purchase, a negotiated release of stock or
  different officials. Recognize which obstacle changed. People may give
  up for good reasons. A refused request must not generate a daily duplicate.
- [x] Support trust, promises, fear of default and resentment on either
  side. Friends and estranged colleagues can still coordinate when their
  alternatives are worse. Someone who cannot deliver despite trying should
  be able to explain, provide evidence, renegotiate or lose trust. Rumors
  can spread accusations. Later corrections reach only their recipients.

### Make authority contestable

- [x] Let a resident ask the merchant directly, ask the chair for drinking
  priority or public purchases, solicit support, demand accounts, propose
  another delegate or seek a new election. Co-sign an existing hearing
  instead of creating twenty petitions for one problem. Preserve evidence
  of an objection even if the vote fails.
- [x] Let the chair and merchant initiate action from their own observations
  before anyone petitions. Use the same drinking priority and grain orders
  available in play. Record who accepted the costs, who could revoke the
  order, when it expires and which later evidence could change it.
- [ ] Separate public money, market assets and private wealth. A chair's
  authority over one purse does not transfer another. Define the scope,
  duration, vote, witnesses and revocation of any emergency authority.
  Requisition requires an actual power or a contested attempt, with
  compensation, debt, resistance and reputational effects where applicable.
- [x] A resident holding two offices cannot veto review of their own conduct
  by controlling the hearing. Provide a petition route to eligible residents
  for an independently witnessed vote, including when the incumbent is
  absent. Nominees can decline. Protect a player's right to abstain.
  A double office is possible and creates exposure to scrutiny.
- [x] On resignation, incapacity, removal or death, transfer responsibility
  explicitly. Reconcile keys, books, debts, paid cargo and live authority
  exactly once. Keep earlier actions attributable to their authors.
  A rejected alternative candidate leaves a vacancy or the existing
  appointment according to the vote's recorded terms.

### Give people a credible exit

- [ ] Allow a threatened resident to seek temporary lodging, send a dependent
  to consenting kin, leave with others, change livelihood, flee alone or
  stay to defend a home. Reconsider danger before the existing 120-day
  migration review. Married people and carers must have options.
- [ ] Require the relevant adults' consent, child care, route, time, food,
  carrying capacity and an actual destination. A move can divide a family,
  leave a debt behind or put pressure on the host. Preserve identity,
  property, prior relationships, local knowledge and a possible return.
  Track people who leave the region separately. Never let departure erase
  a death risk from the statistics.

**Tests.** Give otherwise identical residents a trusted supplier, a broken
promise, a corrected rumor, a depleted treasury or a blocked road. Observe
which alternatives changed and why. Repeat with a merchant who is also chair,
a successful recall, an unsuccessful vote, a replacement who will not serve
and a public order stalled by lack of labor. Exercise unaided survival, group
departure, refusal of lodging and return. Neither cooperation nor revolt has
a required frequency.

### Test whether experience changes the next response

Repeat a comparable dry spell after recovery. Compare a household that
received timely help, one whose delivery failed, and one that never learned
about the route. Hold current means and weather fixed in a controlled
comparison. Look for changes in whom they ask, when they begin, what they
store or whether they still trust an offer. Trace any change to a memory,
agreement, physical improvement or record. Remove just that source and
repeat. Someone can reasonably stick with a sound practice. A later
office holder must have a way to learn what the previous one discovered.

## 5. Make model calls count and test whether choices hold up

The main work belongs in `decisions.py`, `plans.py`, `journal.py` and the
existing decision, encounter, audit and grain study scripts. Start this
stage once the physical and social alternatives work offline.

- [x] **Review and improve decision timing.** Trace an unavailable action,
  a deferred decision and a failed execution separately. Repair the
  merchant's reconsideration rule using changed danger, expected arrivals
  and time left to act. Verify with a recording stub that a new deadline
  prompts review and an unchanged report does not. Check the assembled
  prompt, returned choice and executed action before evaluating any model.

### Decide when a private call is justified

- [ ] Separate a change in evidence from a scheduled review. Routine work,
  an existing trade mandate and familiar reversible choices can use a
  personal policy. Reserve local deliberation for a real conflict between
  motives, an important commitment, a new high-stakes response or original
  speech. A repeated decision needs a recorded material change.
- [ ] Remember what was considered, the decisive circumstances, the choice,
  unresolved obstacle and reason to reconsider. A deferred will can return
  after a change of heirs, a new dependent, an estate dispute or serious
  illness. An unrelated invitation, reordered menu or another birthday
  alone should not revive it. Test the same process with Giles's claim,
  a career change and a long-unresolved grievance.
- [x] Remove the example answer number from the choice prompt. Present
  parallel alternatives with engine-derived consequences, uncertainty and
  meaningful reasons to wait. Keep storage identifiers, hidden rankings
  and researcher judgments private. Distinguish a chosen intention from
  successful execution. Preserve the first valid answer.
- [ ] Give merchants the population they serve, recent sales and unmet
  demand, current ready meals, usable grain, a range for days remaining,
  known pending freight, earliest and adverse arrival estimates, the cost
  of a small or large order, cash left, payroll and observed danger.
  A forecast must use known evidence and identify unknown supply. Tell the
  merchant if waiting risks severe harm. A buyer with delayed shipments
  or a genuine reserve problem may reasonably wait or order less.
- [ ] Keep one private record per meaningful decision. Independent actors
  may deliberate concurrently against frozen observations. Order conflicts
  deterministically, recheck feasibility on execution and reuse only exact
  accepted work after interruption. No invisible second chance to obtain
  a preferred choice. Keep diagnostic probes outside the world.

### Measure reliability separately from preference

- [x] Begin with isolated cases holding the actor, date, instructions,
  evidence, model, decoding and sampler seed fixed. Permute only display
  order and compare semantic choices. Separately reverse one decisive fact
  with order held fixed. Cover urgent need, genuine surplus, competing
  payroll, already paid cargo, impossible delivery, a hostile counterparty
  and stable periods. Include situations in which buying is the mistake.
- [ ] Before running the final test, freeze 200 fresh paired cases with
  explicit, scoreable objectives. Each pair has two evidence states and
  each state appears in both orders. Report all 800 first submissions,
  malformed answers, matching objectives, both states right in a fixed
  order, order agreement, and success on all four presentations. Publish
  results by objective. Measure preference-sensitive cases separately with
  a blind review of the available evidence, options and plausible tradeoffs.
- [ ] Proposed decision targets are at least 98% valid first replies, 90%
  of pairs correct in both evidence states in the fixed order, and 95%
  agreement under reordered equivalent choices. Count invalid replies as
  failures. Report harms and family-level failures even when the aggregate
  passes. A model that always waits should fail the changed-evidence cases.
  A model that always intervenes should fail the prudent-restraint cases.
- [ ] Repeat 40 two-exchange conversations. Include status of actual orders,
  refusals, changes of delegate, false reports, old events, private debts
  and promises. Test factual support and appropriate uncertainty in open
  replies as well as in evidence-bound answers. A volunteered private
  balance, invented delivery or false claim of authority is a failure.
  No dialogue can change a ledger or another person's consent.
- [ ] Measure calls, tokens, latency, invalid submissions, retries and
  resumed work by actor and purpose. Report calls per thousand adult-days,
  share with no new evidence, time to decisive action and how often urgent
  decisions were missed. Test that the number of redundant will reviews
  falls without suppressing genuinely changed estate decisions. No call
  quota can substitute for appropriate judgment.

If order bias persists, keep the results, identify the unreliable decision
families and compare narrower evidence presentations or another local model
on fresh cases. Keep a real option to refuse. No change to prompt order,
sampling or training is justified solely by obtaining a more favorable
ending for Greyhaven.

## 6. Let a player enter while the outcome is still open

Implement the player side alongside each earlier stage in `play.py`,
`clock.py`, `browser.py` and the existing browser driver. This stage
checks that the pieces work together.

- [x] **Review and improve the path from warning to action.** Trace
  `clock._situation` through the displayed notice, a free-text attempt,
  the command handler and the resulting world change. Repair notices
  that arrive after the last useful decision or advertise unavailable
  powers. Compare the same role under autonomous control and after entry,
  including a reload during a pending order.
- [ ] Show the first local sign, the person or institution involved, what
  the viewpoint knows, how current that information is and what may happen
  if nobody acts. Let the player ask questions, inspect accessible records,
  speak privately, post a request, offer help, contest authority, set a
  watch, authorize limited routine activity, interrupt it or walk away.
  Keep the main experience in prose with compact mechanics and optional
  detail. Leave exact hidden balances and competing intentions to the
  research inspector.
- [x] Stop a wait on personally observable danger, a relevant deadline or
  a watched change. Suppress repeat notifications until something changes.
  An order, hearing, meeting or project continues to consume world time.
  Preserve a chance to intervene between the announcement and final effect
  whenever there really is time. Never freeze other residents while the
  player travels or spends a day working.
- [x] Support entry on a date within an old simulation interval by restoring
  the preceding checkpoint and advancing on a child history to the desired
  instant with recorded decisions. Verify the state at entry. Never borrow
  the future of the parent after divergence. Keep the parent unchanged.
- [ ] Let a newcomer hear public information and earn access. Let an
  established resident inherit their actual knowledge, household, office
  and promises. Compare an official, a resident without authority, a
  potential carrier and a bystander. Never act for a player in a vote,
  commitment, departure or exchange without their instruction.
- [ ] Make long consequences discoverable through people, documents,
  physical works, prices, obligations and inherited property. A child
  can learn of a past rescue from a surviving witness or record. Family
  connection alone conveys no factual knowledge.

### Matched play evidence

Select at least twelve genuine openings **before** inspecting outcomes.
Sample across both settlements, dates and roles. Include a shortage
response, a price or access dispute, a shared project, a challenge to
authority, household support and migration when they arise. Record all
eligible openings and exclusions. If a type never occurs, publish the gap
and test it separately under controlled conditions.

For each, compare the unentered history, entry with routine care but no
intervention, a timely response, and an alternative or delayed response.
Keep the same starting facts, exogenous shocks and valid receipts for
identical private inputs. Compare immediate effects at matched elapsed
time, then 7, 30 and 90 days, the next relevant season and one year for
durable changes. On death, record the last common observation. Any later
continuation as a different person is a separate branch.

Repeat the two 100-turn browser journeys on a fresh local history as visitor
and resident. Exercise desktop, phone, reload, interruption, explanation,
refusal, contested consent, absence and return. Verify a physical chain
from an actual decision to an outcome and at least one visible response
from another person. Changes in text, random-stream position or IDs alone
do not count. No quota requires interventions to succeed. Separately ask
a human player to describe what they knew, when they could act and what
they believe changed. Keep automated and human evidence distinct.

## 7. Run the experiments in increasing order of cost

- [x] **Review and improve the comparisons.** Check the final trial scripts
  against phase 0, including how they count people in transit, handle
  interrupted runs and separate imposed interventions from voluntary ones.
  Recalculate a sample row from its underlying events. Correct any mismatch
  and repeat the affected short comparisons before scaling up.

Run the small checks during development. Use this sequence for longer
studies once the relevant phase reviews pass. Phases 5 and 6 specify the
model and play studies carried out here.

| Stage | Population and duration | Evidence required before increasing scope |
| --- | --- | --- |
| Deterministic checks | Individual days, households and two-town cases | Conservation, warning before preventable harm, access, consent, attribution, concurrent claims, interruption and replay |
| Quick comparisons | Seed 42, 33-day freight cases, a season, one year, then five years | Resolve the trade cutoff, separate water and food failures, and exercise successful, failed and unnecessary intervention |
| Reference reproduction | Original 20 seeds, 41–60, two towns for 50 years on `a447bdc` | Reproduce all published policy endpoints, including the water failures in 44 and 48. Resolve discrepancies before interpreting differences |
| Development panel | Same 20 seeds and duration on reviewed revisions | Matched changes from the reference, worst cases, timing and missing opportunities |
| Long continuity | Five original century controls, 41–45 | Inspect inheritance, office turnover, transfer of skills and records, migration, depleted stores, repair and recovery across generations |
| Local pilot | Controlled private decisions and conversations, then a fresh two-town seed-42 history | Validate prompts, privacy, order stability, event usefulness, costs and resumability before higher volume |
| Final confirmation | Twenty previously unused seeds, **81101–81120**, two towns for 50 years | Frozen comparison against the original implementation on those same seeds. Publish every row, including extinction, error and missing evidence |
| Play and review | A fresh local 50-year history if affordable, matched opportunities and browser trials | Review the decision audit, actual play, three generational paths and any unexplained failure before a scale decision |

**These numbers are proposed study settings.** The historical 20 and five
century runs overlap. The 20 new seeds are reserved for confirmation. Check
the experiment register for previous use before proceeding. Freeze the seed
list, rules, controls, primary measures, thresholds and sampling protocol
before opening the confirmation results. Run the two versions as separate
processes from their respective revisions. For a changed simulator compare
matched conditions and distributions. Exact replay applies within a version.

On the development seeds, add changes in stages. Compare trade alone, then
water and food accounting, household differences, autonomous public decisions,
and alternative responses by residents. Repeat representative histories
with each important mechanism removed individually. Isolate effects when
possible and report interactions when they cannot be separated. Probe
one change to Anya's trading permission without changing her household
pledges. Treat a forced policy and a successful player intervention as
evidence of feasibility only.

Repeat a fixed quiet period with ample supplies. Add separate stress cases
for rolling drought, harvest loss, route closure, an absent specialist,
an unwilling delegate, poverty amid plenty and multiple simultaneous
shortages. Use changes to weather, resources, access or commitments.
Never inject a prescribed conflict, rescue or ending into an ordinary run.

### Recover the cause of hunger

For each day record required portions, portions actually eaten, drink
requirements, draws, unmet demand and resident-days at risk. Divide missed
portions by required portions and also report misses per thousand resident-days.
Show both totals and rates for each town, age group, household and wealth
group. Keep births, deaths, arrivals, departures and days away in the
denominators where applicable.

Compare cumulative unmet demand among people present in both runs up to their
last common observation. Separately report additional exposure among longer-lived
or newly born people. Trace failures back through food on hand, affordability,
allocation, cooking, fuel, working health, irrigation and next harvest. Classify
overlaps explicitly. Compare a time-limited drinking order, an enduring order,
and competing water uses at identical starting stocks. A mortality improvement
with worse chronic hunger needs an explanation and a judgment about the burden.

### Check breadth, cooperation and lasting history

- Report time from first credible sign to first practical response, completion,
  unmet appeals, the fraction of actions that reached a beneficiary in time,
  losses despite access, recovery time and repeated failures after learning.
- Count distinct households and repeated partners, who initiates aid, donor
  costs, exchanges across grudges, refusal when alternatives improve,
  reciprocity after a season and damage to trust after preventable failure.
  Ordinary transfers within a household are a separate count.
- Report both settlements together and individually. A rescue that empties
  a neighbor's pantry or exports vulnerable residents is a real cost.
- Trace at least three independent histories across generations, including
  inherited property or debt, a technique or maintained project, and an
  obligation or reputation transmitted by a known path. Include loss,
  forgetting or a mistaken report where available. Test a later intervention
  with and without access to the relevant record. Distinguish family
  resemblance from demonstrated transmission.
- Sample 200 consequential choices across roles and circumstances and a
  separate 200 private decisions if available. Disclose overlap, repeated
  actors and a shortfall if fewer qualify. Include refusals and missed
  actions. For selected cases reconstruct the evidence, alternatives,
  actual choice and what changed before the next review.

### Cost and operating limits

Use deterministic controls to find missing actions before spending local
inference. No Codex, Claude or paid game requests. Claude testing remains
TBD. Stage the local pilot in small batches before the full paired study.
Count every submission and separately report new, replayed, failed and
interrupted work. Track token totals, inference and elapsed time, peak RAM,
GPU use and disk growth. Retain resumable receipts outside Git.

Benchmark the local history at one day, 30 days, one year and five years.
Forecast the remaining cost using population, observed calls per person,
cost per call and separate quiet and crisis rates. Compare against the
earlier 343,983 local tokens and 1,405.953 computation seconds. Use the
twelve-hour ceiling for a 50-year run. Checkpoint and stop if the forecast
exceeds it or if integrity fails. Never complete a failed local test by
switching to a policy. A replay must succeed with the server offline.

## 8. Decide whether the region is ready to grow

- [x] **Review and improve the final diagnosis.** Work backward from a
  collapse or near loss and a successful recovery. Inspect the actual
  branches taken, including how the report classified skipped decisions.
  Challenge the explanation with a competing cause. If a missed code path
  changes the conclusion, reopen its phase, fix it and recheck affected
  results. Preserve the original finding and identify superseded evidence.

**Across the twenty fresh histories, no town may perish with a feasible
remedy unless the evidence shows whose informed choice prevented it and
why.** An unresolved cause blocks expansion. A physically unavoidable
loss can be credible.

1. **Find every loss.** Track the first day a previously inhabited town
   has no residents, even when later resettled. Distinguish people traveling,
   evacuation, permanent relocation and deaths. Also flag at least 20
   deprivation deaths in any rolling 30 days or a 25% population loss in
   30 days, so near-extinction cannot hide behind one survivor. Report
   fixed-month counts too for comparison with the earlier study.
2. **Reconstruct feasible help.** Starting at the first warning, examine
   food, water, money, authorizations, helpers, genuine offers, roads,
   transport, fuel, labor and processing deadlines. Include feasible
   combinations such as credit plus a carrier or an available miller plus
   water. Trace how a resident could have learned of each option in time.
   Ask whether a known or reasonably discoverable action could avert loss.
   A market balance, a neighboring stockpile or willingness alone is
   insufficient. Once everyone is incapacitated, looking only at the final
   day's options is too late.
3. **Test the missing action.** Branch at the last viable moment and change
   one decision or the smallest necessary coordinated set. Use ordinary
   authority, costs, timing, information and consenting participants.
   Compare an earlier and a too-late response. Verify survival through
   the next replenishment period and inspect costs to the other settlement.
   For uncertain outcomes use paired repeats and report sensitivity.
4. **Classify the result.** Physical impossibility requires documented
   constraints. A choice-caused loss requires named people with a real
   alternative, evidence available to them, documented reasons or prior
   commitments, an attributable sequence of effects and a tested comparison.
   Label inferred motives as uncertain. A missing action, unreachable
   hearing, absent warning, accounting error, arbitrary trait cutoff,
   answer-position artifact or insufficient evidence leaves the case open.
   Failed search for a remedy is not proof that none existed.
5. **Review the whole panel.** Publish the full paired distributions,
   worst cases, frequency of severe months, duration of hunger, effect on
   neighbors, failures and uncertainty. If no natural collapse occurs,
   retain the controlled challenges and near-loss reviews. Any unresolved
   preventable loss, unreliable major decisions, inaccessible player remedy,
   hidden information leak or failed replay holds expansion. If tuning
   follows confirmation, preserve that result and reserve another fresh set.

## Delivery and decision record

Work in small commits on the V4 line. Update the audit findings with
each phase's source review, improvements, counterexamples and remaining
risks. For behavior changes, include deterministic tests, a player-facing
example and a matched comparison. Use `make ci` from `v4/` for implementation.
Keep full journals private. Publish reproducible commands, a per-seed CSV, seasonal
plots, example timelines, cost tables and the adverse results under
`docs/acceptance/`. Link the review from [COMMUNITIES.md](COMMUNITIES.md)
and [ROADMAP.md](ROADMAP.md).

The preliminary audit and its prioritized repairs were the first checkpoint.
The first trade comparison changes only ordinary market authority.
The first playable checkpoint lets an affected resident see the
problem early, obtain or dispute real help, and return to see who paid for
it. Review the village evidence together before opening any kingdom work.
