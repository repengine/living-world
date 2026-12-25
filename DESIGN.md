# One Living World

This is the approved scope of The Living World. The [roadmap](ROADMAP.md) sequences
the work. The [capability register](docs/capabilities.md) records how much the
current build can demonstrate. A development checkpoint leaves the full scope intact.

## What living here should mean

A person can spend decades in a trade, enjoy a quiet routine, start a business,
resent an employer, pursue an unrelated interest, raise a family, enter politics,
compete for a position, invent something or change direction. Their circumstances,
experience, relationships, opportunities and decisions determine what happens.
No story or score requires a particular outcome.

One persistent, individually simulated world supports playerless history, authored
and generated settings, residents, newcomers and successors. The player can be
ordinary or extraordinary. The defining test is returning after winter and finding
people whose lives continued for reasons of their own.

For consequential activities follow the chain where applicable.

**Circumstance → perception → interpretation → desire → opportunity → decision →
agreement → scheduled activity → execution → consequence → memory → reconsideration**

A transition needs an identifiable cause, legitimate authority and observable
effects for the appropriate people. If a step can be omitted, the rule must still
hold when circumstances change. A worker must be able to lose access, a helper
to withdraw, a recipient to be absent, or a new fact to change someone's mind.

## One engine

Consolidation starts at `a95cab7`, which records the Python audit of `6b96fe9`.
The [engineering record](docs/acceptance/consolidation.md) identifies the original
source inventory and reviews. This design carries forward the requirements
of five design inputs, their experiments and the findings to retest.
Use fresh worlds. Old histories belong to their own revisions. There is no
permanent bridge between independently authoritative games.

| Source | Bring forward | Replace or retire |
| --- | --- | --- |
| First Playable | Creation, protagonist control, authored settings, Direction, seeded mechanics, prose, browser and history | Separate clock, generic endeavors, keyword consequences and exhausted pursuits |
| Society A | Autonomous populations, causal inspection, settings and comparisons | Independent runtime and generic adjudication |
| Region B | Personal schedules, evidence, messages, role permissions, negotiation and delayed action | Text-based fulfillment and case-specific rules |
| Living Society C | Production, freight, equipment, occupational experience, social memory and objectives | Attendance credit, repeated synthetic memories and disconnected objectives |
| Autonomous Life D | Activity definitions, jobs, appointments, leisure, learning, invention and local inference | Duplicate state and isolated execution |
| Communities E | Population, households, settlements, scarcity, accounts, freight, politics, generations, historical entry and recovery | Central personal labor assignment, fixed menus and unequal authority or costs |
| Research | Offline replay, private inspection, matched branches, metering and trial registers | Measures that conflate opportunity, attempt, execution and benefit |

Extract working components as ownership becomes clear. Keep one production entry
through `make play` and one research interface on the same core. Retire old paths
after transferring useful behavior and regressions. Keep the campaign experience
as the destination for play. Directory names are responsibilities, with no need
for empty packages or cosmetic rewrites.

| Layer under `src/living_world/` | Responsibilities |
| --- | --- |
| Domain | Identity, time, geography, physical state, people, knowledge, cognition, relationships, activities, agreements, production, economy, households, organizations, government, conflict, generations and mechanics |
| Simulation | Scheduling, opportunities, policy, deliberation, execution and consequences |
| Application | Campaigns, commands, interpretation, Direction, history and projections |
| Infrastructure | Persistence, inference, generation, presentation and metering |
| Settings | Greyhaven, Veyra, Far Lantern and generated definitions |
| Research | Controls, experiments, measurement and inspection |
| API and browser | Transport, accessible controls and authorized projections |

### Shared typed contracts

These describe information that must survive across callers. Reuse existing
types where they provide the guarantee. Names and model-facing references are
distinct from persistent, engine-owned identities.

| Contract | Meaning |
| --- | --- |
| World | Authoritative people, places, assets, organizations, environment and time |
| Observation | Who perceived what, when, where and by which channel |
| Belief | Personal interpretation, uncertainty and contradictory evidence |
| Opportunity | A discoverable course of action with requirements the actor can know |
| Intention | Desired result, priorities, progress and conditions for review |
| ActionProposal | An attempt from the player, policy, authorized instruction or model |
| Agreement | Independently accepted terms, obligations, deadlines and counterparties |
| Activity | Scheduled stages, participants, inputs, reservations and retained progress |
| Resolution | Validated performance, costs, uncertainty and actual state changes |
| Experience | A particular person's encounter with an event |
| Memory | Retained interpretation of genuine experiences |
| Organization | Members, property, rights, offices, duties and procedures |
| DecisionRecord | Available evidence, options considered, choice, reason and implementation |
| Timeline | Immutable revisions, decisions, checkpoints and ancestry |

### One execution path

Interpret an intention against the actor's evidence. Establish possible methods,
physical requirements, permission and consent. Communicate and seek agreement as
needed. Schedule and reserve against the shared world. Advance everyone's time,
revalidate, resolve meaningful uncertainty once, apply actual changes and release
holds. Deliver observations, update experience and make changed opportunities
discoverable. All routes use these rules. A hired worker, independent carpenter
and player building a table use the same material and production operations.

Use one SQLite journal with immutable revisions, atomic publication and separate
pending operations. Prevent supersession. Fork and enter atomically. Validate that
a viewpoint exists, lives and is eligible. Preserve accepted model answers, draws,
elapsed work and costs across interruptions. Replay offline within a build.
Correct history by branching. Keep private records out of ordinary projections.

### What makes a capability general

Start with the circumstance, the people involved and the rule that should
govern their options. A shift can require permission to enter a workshop,
someone else's tools and a free hour for instruction. If the instructor loses
access, the same constraint must affect a scheduled lesson, an employee's
assignment and a spontaneous offer. Trace what each person knows, what they
can still do, who loses time and what can be renegotiated. A letter may cross
that boundary by a different route, with its own carrier and arrival time.

Demonstrate the rule in another context with different constraints, such as
a caregiver accompanying someone to an appointment. Changing a name or a
phrase tests recognition only. Vary one material condition and show why the
outcome changes. Vary an irrelevant condition and check the rule still holds.
Remove shortcuts that bypass the shared rule, including in automatic routines.
Allow setting data to supply genuinely different rights, resources and methods.

Fixtures can arrange starting conditions and isolate a mechanism. A test that
selects the job, partner or desired response for someone leaves discovery and
choice unproven. For behavioral evidence, observe people finding opportunities,
considering alternatives, acting or refusing, experiencing the consequences
and reconsidering without the test steering those choices. Report what the
player could learn and do in time. Preserve reasonable inaction and failure.

## Objectives and acceptance by phase

For Phases 4–19 the ranges below identify the original obligations in the
[roadmap](ROADMAP.md) and the minimum evidence for each capability in the
[register](docs/capabilities.md). For example, `4A.1–3` covers `4A.1` through
`4A.3`. Preserve these IDs when refining the work. Review the full phase,
connected demonstrations and study requirements before acceptance.
Later milestones revisit earlier capabilities as their dependencies arrive.

### 0 — Consolidation baseline

Map every existing capability, its callers, tests, ownership and disposition.
Track all 30 Python findings and the additional parallel review. Classify retained,
defective, partial, missing, superseded and unproven behavior. Preserve historical
checklists and reports. Every significant requirement needs a destination and a
verification scenario. Keep the branch and governance checks independent of older
engines.

### 1 — Trustworthy comparisons

Verify commands, participants, targets, ancestry, timing and pending operations.
Count each elapsed settlement once across split advances. Separate authorization,
purchase, dispatch, arrival, delivery, cancellation and expiry. Use residence at
handoff for assistance. Meter every submission and elapsed attempt through
interruption, retry and final publication. Apply the limit before and after the
last frame. Reconstruct sample rows independently and compare identical histories
across checkpoint boundaries. Separate deferral, decline, attempt, obstruction,
partial or complete performance and consequential effect. The historical 169 links
in 200 contested decisions measure linkage only. A blocked action can qualify.

### 2 — Shared world and history

Extract population, accounts, geography, assets and material state. Give people,
places, activities, incidents, agreements, accounts and goods stable identities.
Consolidate journal, replay, recovery, saves, entry and succession. Remove
experimental dependencies for traits, model access and storage. Advance a world
alone, enter its past through the browser on separate resident and newcomer
branches, interrupt both, reopen in reverse order and replay independently.

### 3 — Physical action

One scheduler binds duration, physical presence, individual contributions,
equipment, capacity, owned inputs, health, fatigue and interruptible stages.
Resolve simultaneous claims deterministically under applicable rights. Preserve
competition, progress, cancellation, failure and recovery. Compare equivalent
direct, standing, joint, employed and autonomous work. Interrupt immediately
before and after completion. Verify travel reversal, custody deadlines, initiative,
project credit and capped lethal damage. Use lightweight seeded checks with
explicit stakes, inputs, draws and delta when consequences are uncertain.

### 4 — Survival and access

Model drink, food, shelter, clothing, fatigue, exposure, illness, health and
injury separately. Distinguish possession, household access, entitlement and
discretionary help. Account for partial purchase and relief, cooking, processing,
fuel, seasons, spoilage, transport, actual intake, alternative helpers and hosts.
Give guardians timely evidence, competing duties and choices. Allow disagreement
and displaced labor. Trace a dependent's first missed meal from before the warning
through all practicable remedies, including assistance, reasonable refusal,
failed delivery and genuinely inaccessible help. Resolve access before tuning.

- `4A.1–3` Needs and exposure · S M I P
- `4B.1–4` Household access · S M I B P
- `4C.1–4` Provisioning · S M I B P
- `4D.1–5` Dependent care · S M I B P
- `4E.1–4` Helpers and shelter · S M I B P

### 5 — Knowledge and memory

Connect recent experience, specific episodes, learned personal knowledge and
autobiographical interpretation. Every source is an event, observation,
communication or attributed claim. Model distance, channels, delay, interception,
deception, contradictory accounts, forgotten detail, mistaken recall and
correction without losing provenance. Retrieve by people, place, situation,
obligation, concern and significance. Count underlying events once. An absent
account holder does not witness a sale by ownership alone. One shift followed by
ten days away yields one experience. A past betrayal can independently change a
later decision without a test selecting the topic.

Any derived memory must remain attributable to the person's own sources.
Retain contradictions, correct affected summaries and test what survives
repetition when the person next chooses.

- `5A.1–4` Observation and channels · S M I B P
- `5B.1–5` Claims and beliefs · S M I B L P
- `5C.1–6` Memory and retrieval · S M I B L P
- `5D.1–4` Identity and return · S M I B L P

### 6 — Personal development

Connect physical and emotional needs, temperament, learned dispositions, values,
attachments, aversions, expectations, concerns, satisfaction and disappointment.
Support concurrent intentions, routines and changing priorities over multiple
horizons. Discover opportunities through experience, including demand, a change
in an employer's circumstances and interests outside one's trade. Create, pursue,
defer, resume, abandon and complete intentions with evidence. Beliefs can be
wrong. Follow several people across seasons through setbacks, a freely chosen
change, a rejected alternative, persistence, abandonment and credible contentment.
Expose which options went unseen or were filtered before any choice.

Let a newly perceived opportunity compete for attention even when the
person already has several intentions. Distinguish discovery from commitment.

- `6A.1–3` Motives and expectations · S M I B L P
- `6B.1–6` Opportunity discovery · S M I B L P
- `6C.1–5` Continuing intentions · S M I B L P
- `6D.1–4` Contentment and choice · B L P
- `6E.1–4` Consequences and reconsideration · S M I B L P

### 7 — Open attempts

Translate ordinary and unfamiliar language into combinations of movement,
carrying, acquisition, transfer, transformation, building, repair, observation,
investigation, experiment, communication, negotiation, teaching, organization,
delegation, cooperation, concealment, trespass, obstruction and resistance.
Allow harmless expression. Clarify ambiguous intent and new setting laws.
Local inference may propose a versioned, reusable, declarative method with
materials, equipment, skill, time, conditions, risks, properties and consequences.
Validate it against existing laws. No arbitrary executable code, invented access
or consent. Exercise unfamiliar activities beyond the initial vocabulary through
physical results, ownership, later reuse, interruption, failure and effects on
others. A named object needs properties relevant to what someone can do with it.

When a person sees no workable approach, allow investigation and a proposed
method grounded in their experience. An attempt can reveal a mistaken belief.

- `7A.1–3` Intent and clarification · S M I P
- `7B.1–6` Planning and composition · S M I P
- `7C.1–5` Method extensions · S M I P
- `7D.1–4` Execution and ownership · S M I P
- `7E.1–2` Transfer and discovery · M I B L P

### 8 — Agreements

Represent participants, beneficiaries, services, goods, quantity, quality,
place, time, deadline, dependencies, reciprocal payment or instruction,
cancellation, evidence, remedies and disputes. Include offers, counteroffers,
refusal, withdrawal, partial performance, renegotiation, breach and forgiveness.
Personal promises can require later acknowledgment or judgment. Compare wrong,
correct, interrupted and missed work, disputed quality, missed appointments and
reciprocal nonperformance through ordinary elapsed time.

- `8A.1–3` Terms and authority · S M I B P
- `8B.1–4` Negotiation and revision · S M I B L P
- `8C.1–6` Appointments and performance · S M I B L P
- `8D.1–4` Reciprocity and dispute · S M I B L P
- `8E.1–3` Personal obligations · S M I B L P

### 9 — Social life

Keep familiarity, trust, affection, respect, attraction, reliance, obligation,
rivalry, fear and resentment asymmetric and distinct. Interpret questions,
quotations, jokes, threats, lies, refusals and promises in context. Bind
consequential speech to a real decision. Support apologies, manipulation,
misunderstanding, reconciliation, guarded cooperation, friendship, courtship,
partnership, family, estrangement and grief. Let people initiate visits, letters,
meals, gifts and invitations. Compare friendly, indifferent and hostile histories
through later aid, disclosure, recommendations, hiring, cooperation, refusal and
testimony. Repetition or insults cannot guarantee goodwill. The player owns
voluntary feelings and allegiance.

- `9A.1–4` Asymmetric relationships · S M I B L P
- `9B.1–5` Meaning in conversation · S M I B P
- `9C.1–4` Voluntary contact · S M I B L P
- `9D.1–4` Family and change · S M I B L P
- `9E.1–3` Social consequences · S M I B L P

### 10 — Work and production

Use real undertakings, recipes and alternatives, transferable skills, workspaces,
tools, capacity, inputs, quality, waste and maintenance. Record who owns unfinished
goods, who contributed what, dependencies, delivery and title. Instruction needs
practice, feedback and demonstrated learning. Employment requires agreed work.
Trace a commissioned hull. Remove a smith and follow equipment failures, delays,
substitution, prices and commercial decisions. Compare a second available
specialist under the same demand.

- `10A.1–5` Undertakings and ownership · S M I B P
- `10B.1–6` Methods and capacity · S M I B P
- `10C.1–4` Contributions · S M I B P
- `10D.1–3` Teaching and skill · S M I B L P
- `10E.1–2` Interdependent supply · S M I B L P

### 11 — Livelihoods and enterprises

Let identifiable employers recognize a need, negotiate and bear costs. Workers
evaluate pay, treatment, relationships, satisfaction, ambition and alternatives.
Support household and independent work, wage and piece rates, commissions,
seasonal hiring, apprenticeship, subcontracting, partnerships, investment,
cooperatives, credit, repayment and insolvency. Bind purchases to valid spending
authority, reachable inputs, working tools and finite orders. Preserve freight
and accounts. Let observed demand, scarcity, purchasing power, contracts,
reputation and competition affect prices and production. Follow an enterprise
through procurement, hiring, production, delivery, payment and subsequent choices.

- `11A.1–4` Demand and initiative · S M I B L P
- `11B.1–8` Employment and choice · S M I B L P
- `11C.1–5` Markets and procurement · S M I B L P
- `11D.1–4` Ownership and finance · S M I B L P
- `11E.1–4` Enterprise continuity · S M I B L P

### 12 — Recreation, culture and learning

Give time and costs to rest, companionship, games, competitions, storytelling,
performance, hobbies, collecting, worship, festivals, customs, art, exploration,
study and experimentation. Let interests provide pleasure, identity, friendship,
knowledge and artifacts. Support learning through practice, observation, mistakes,
instruction, imperfect transmission and independent discovery. Trace one hobby
into another part of life and another that remains satisfying without revenue.
Demonstrate improvement, lost knowledge and rediscovery from artifacts or records.

- `12A.1–5` Leisure and interests · S M I B L P
- `12B.1–4` Culture and gatherings · S M I B L P
- `12C.1–3` Artistic work · S M I B P
- `12D.1–4` Learning and invention · S M I B L P
- `12E.1–4` Transmission and loss · S M I B L P

### 13 — Associations and authority

Use a common model for households, businesses, workshops, clubs, religious
groups, guilds, associations, councils, factions and public bodies. Require
identifiable members, rules, property, rights, duties, standing authors and
procedures. Distinguish delegated authority from a fresh decision. Require real
vacancies, recruitment and approval. Handle proposals, opposition, quorum,
votes, removal, bargaining, migration, organizing, dissent and reform.
Tie investigations to distinct incidents and testimony. Preserve records across
lifetimes. Show disputed appointment, failed proposal, successful public work,
diversion of funds, contested investigation and legitimate succession. No
self-appointment or unauthorized spending by absent officials.

- `13A.1–4` Membership and property · S M I B L P
- `13B.1–4` Delegation and appointments · S M I B P
- `13C.1–4` Collective decisions · S M I B P
- `13D.1–6` Dissent and accountability · S M I B L P
- `13E.1–3` Institutional continuity · S M I B L P

### 14 — Conflict and recovery

Connect positioning, equipment, assistance, fatigue, injury and uncertainty to
intimidation, negotiation, surrender, escape and fighting. Track wounds,
treatment, disability and professional consequences. Support accusations,
investigation, arrest, trial, confinement and release. Organized violence needs
leaders, participants, supplies and logistics. Demonstrate a wounded worker
changing trade, a persistent false accusation with conflicting accounts, a lost
duel with lasting costs and a conflict resolved peacefully.

- `14A.1–4` Conflict and alternatives · S M I B P
- `14B.1–4` Physical encounters · S M I B P
- `14C.1–4` Injury and recovery · S M I B L P
- `14D.1–5` Justice and custody · S M I B L P
- `14E.1–4` Organized force · S M I B L P

### 15 — Generations

Connect childhood, upbringing, education, independence, aging, adoption,
guardianship, marriage, separation and household restructuring. Wills, debts,
customs, property and disputes shape inheritance. Keep ownership, management,
employment, skills and office distinct. Organizations may survive, fail, divide
or change purpose. Give successors personal knowledge, relationships, motives
and obligations. Trace continuity and loss across at least three generations,
including traditions, records, family history and practical knowledge.

- `15A.1–4` Upbringing and independence · S M I B L P
- `15B.1–4` Household change · S M I B L P
- `15C.1–4` Estates and claims · S M I B L P
- `15D.1–5` Business and institutional succession · S M I B L P
- `15E.1–4` Personal continuity · S M I B L P

### 16 — Local intelligence

Choose attention from evidence available **before** the outcome. Use routine
competence for habits and standing authority, personal policy for familiar
choices, local deliberation for novelty or conflicting motives, and extended
deliberation for significant decisions, complex exchanges and consequential
offscreen changes. Increase retrieval and consideration during direct interaction
without granting knowledge, cheaper actions or consent. Isolate contexts, bound
retries, bind receipts to exact inputs and configure models independently by role.
Measure changed-evidence reasoning, option order, independent refusal, missed
opportunities, privacy, dialogue, recovery and offline replay.

Separate response urgency, the value of further consideration and the
local resources used. Measure the unchanged consolidation route first.
Preserve individual reasoning during quiet life and crises regardless of
player proximity. Compare discovery, retrieval, policy and model effects
separately. Keep asynchronous execution subordinate to world order and
reject stale work. See the [local comparison protocol](docs/local-intelligence.md).

- `16A.1–9` Attention and consideration · S M I B P
- `16B.1–6` Context and privacy · S M I P
- `16C.1–8` Job integrity and costs · S M I
- `16D.1–6` Choice quality · S M I B
- `16E.1–4` Conversation and refusal · S M I B P

### 17 — Player experience

Restore quick premise and guided creation with resumable hidden generation of
geography, people, organizations, material systems, secrets and relationships,
then spoiler-safe review and approval. Support resident, newcomer and successor
entry, free-text Action, Dialogue, Inquiry, Time and Direction, interruptible
waits, watches, appointments and standing instructions. Show known people,
possessions, work, commitments and knowledge in a personal notebook. Keep
chronological history and mechanics records distinct. Ground prose-first scenes
in the actual world. Compatible Direction can explicitly author developments.
Changes to history require branching. Guidance can affect pacing and emphasis.
Keep the private inspector separate. On accessible desktop and mobile, play
different lives including ordinary work, relationships, investigation, politics
and deliberate avoidance of the principal controversy.

- `17A.1–5` Creation and approval · S M I P
- `17B.1–4` Entry and control · S M I P
- `17C.1–6` Free expression and Direction · S M I B P
- `17D.1–4` Time and intervention · S M I B P
- `17E.1–6` Scenes and private knowledge · S M I P
- `17F.1–7` Lives and winter return · S M I B L P

### 18 — Settings

Greyhaven and Alderwick exercise interdependent labor, enterprise, trade,
scarcity, households and generations. Veyra exercises political households,
military controversy, religion, investigation, employment and personal life.
Far Lantern exercises orbital infrastructure, technical work, life support,
corporate authority and restricted access. Define calendars, geography, laws,
institutions, technology, materials and methods in settings. Special technology
and supernatural abilities need prerequisites, costs, limits, effects and
countermeasures. Use identical validators for authored and generated worlds.
Expand frontiers without contradicting established connections or facts.
Demonstrate the same underlying principles in all three settings and a newly
generated world without setting-specific branches in common rules.

- `18A.1–5` Setting definitions · S M I P
- `18B.1–4` Methods and powers · S M I B P
- `18C.1–4` Generated worlds and frontiers · S M I P
- `18D.1–5` Reference societies · S M I B P

### 19 — Continuity and scale

Establish depth in households and workshops, then a thirty-person settlement
and the sixty-person connected region. Only after evidence permits expansion,
progress to a functioning hundred-person town, interdependent towns, larger
regions and eventually kingdoms. Optimize with scheduling, indexed retrieval,
stable routines, independent batches and reconstructable checkpoints. Retain
individual identities, ownership, knowledge, commitments and opportunities
at every scale.

Check whether apparent speed comes from omitted opportunities. Reconcile
per-person coverage and costs under concurrent load. Validate forecasts
against measured quiet and crisis histories before extending the horizon.

- `19A.1–6` Fidelity and performance · S M I B L
- `19B.1–6` Development histories · S M I B L
- `19C.1–5` Participation · S M I B L P
- `19D.1–3` Confirmation · S M I B L
- `19E.1–3` Losses and remedies · S M I B L P
- `19F.1–3` Expansion · S M I B L P

## Mandatory connected demonstrations

### The boatmaker and the tailor

Demand makes a production constraint visible to a boatmaker. Can they recognize
it, consider training, hiring, subcontracting or declining, and reach a tailor
whose skills might transfer to sails? How does the tailor learn of this? Each
evaluates the arrangement. Negotiate wages, expectations, working conditions
and responsibilities. Learn the unfamiliar work, trace each contribution to
a particular boat and follow the commercial outcome. Let successive experiences
alter satisfaction, confidence, trust, ambitions and later decisions. Retirement,
financial trouble or death raises separate questions of management and ownership.

Use controlled contrasts to establish satisfying long employment, failed
negotiation, resentment and resignation, independent clothing production, a
competing business, partnership, workshop purchase or inheritance, failure despite
competent staff and peaceful continuation under a new owner. Never require any
particular ending from an uncontrolled history. Transfer the rules to another
enterprise with different materials, roles and constraints.

### Additional cases

Each case tests connections between systems. Phase numbers identify where to
build and revisit them. The check should survive changed names and circumstances.

| Case | Phases | What must be observable |
| --- | --- | --- |
| Kit's apprenticeship | 3, 6, 8, 10 | Kit performs the extra shift at the agreed place for the right beneficiary. Unrelated roof repair fails. Ewan separately judges performance and chooses whether to provide actual instruction. |
| Absent blacksmith | 10–11 | Follow disrupted supply through repair, substitution, prices and revised business decisions. |
| Commissioned hull | 8, 10–11 | One slip, accessible inputs, authorized contributors, an actual hull, transfer to the intended owner and payment. |
| Leaking inn | 3–4, 7, 11 | Damage changes accommodation, repair choices, guests and income. |
| Dependent child | 4 | Someone learns of need, weighs competing obligations and provides or fails to deliver real relief. |
| Unavailable official | 4, 13 | Legitimate delegation or an unmet public responsibility. |
| Failed harvest | 4, 8, 11 | People identify, negotiate and execute alternatives before it is too late. |
| Reluctant neighbor | 5–6, 9 | Shared experiences and present commitments alter willingness to help. |
| Invented toy | 7, 10–11 | Whittle and give a persistent object. Other interest can lead to better tools and trade. |
| Forgotten debt | 5–6, 8 | An old obligation affects an independently reached later decision. |
| Hostile conversation | 9 | Compare with neutral and friendly contact without automatic positive gains. |
| Intercepted letter | 5, 9 | Different access to a message produces different knowledge and decisions. |
| Mistaken accusation | 5, 13–14 | Persistent truth coexists with conflicting beliefs, testimony and correction. |
| Injured professional | 10, 14 | Lasting physical limits affect work and adaptation. |
| Quiet life | 6, 12 | Meaningful routine, recreation and satisfaction with real alternatives and no forced drama. |
| Lost craft | 12, 15 | Knowledge can vanish or be rediscovered through a surviving source. |
| Interrupted winter | 2–3, 19 | Exact recovery of time, costs, decisions, ongoing work and consequences. |
| Successor | 2, 15, 17 | A different person's perspective after the protagonist's death. |
| Ignored mystery | 17–18 | Political and personal developments continue independently. |
| Returning traveler | 5–6, 9, 17 | Discover specific changes in people, livelihood, reputation and place. |

### The winter return

Meet someone, become involved in their life and work together or commit to
something meaningful. Develop a particular relationship. Leave for a season,
pursue unrelated activities elsewhere and return. The conversation must arise
from what actually happened and what each participant learned during the absence.
They may have prospered, failed, moved, married, changed work, become resentful,
remained content or died. Compare different player conduct and an uninvolved
history. Explain the observed differences and what happened independently.
Test who could find out and act through ordinary play, without the inspector.

## Validation and the open E4 gate

The [development guide](docs/development.md) scales checks to the question.
Record structural, mechanical, integrated, behavioral, longitudinal and
player-facing evidence separately. Require the levels in the register for each
claim. A causal connection does not establish benefit. Evidence of performance
must satisfy the actual terms. Preserve failure and uncertainty in the record.

Reserve the following studies for the relevant milestones and confirmation.
Hold expensive work while foundational mechanics, measurement, remedies,
privacy or replay could invalidate it.

- **Deterministic development.** Start with isolated people, households and
  undertakings. Progress through 1, 7 and 30 days, 33-day freight comparisons,
  a season, 1 and 5 years, twenty matched 50-year development histories and
  five century histories. Include quiet conditions, drought, harvest failure,
  closed routes, a missing specialist, refusal, poverty amid plenty and
  simultaneous shortages. Isolate mechanisms and interactions. Compare retained
  reference histories at their matching revisions. Check both towns and costs
  displaced onto neighbors. Report unmet portions and drinks with denominators
  by household, age, wealth, town, time present and days at risk.
- **Local reasoning.** Freeze 200 fresh objective pairs with two evidence
  states and both presentation orders. Score all 800 first responses including
  invalid answers. Require at least 98% valid first responses, 90% of pairs
  correct in both states at fixed order and 95% order agreement. Report all-four
  success, decision families, harms and blind preference review separately.
  Exercise 40 two-exchange conversations including refusals, changed authority,
  orders, private debt, false reports and old promises. Check grounding, privacy
  and appropriate uncertainty. Audit 200 consequential choices and a separate
  200 private choices if available. Disclose overlap, shortfalls, repeated
  actors, redundant reasoning and decisions never considered.
- **Player participation.** Register at least twelve real opportunities before
  looking at outcomes. Compare unentered, uninvolved, timely, alternative and
  delayed branches immediately, at 7, 30 and 90 days, next season and one year.
  Verify the intervention actually occurred. Trace responses, benefit, harm and
  failure. Record when death ends follow-up. Complete two substantially different 100-turn
  browser journeys as newcomer and resident. Reconstruct at least twenty lives
  and three independent generational histories. Record human understanding,
  actionability and play assessment separately from browser automation.
- **Costs.** Private simulation, decisions, interpretation and research use
  local inference only. No paid or subscription trial or fallback is authorized.
  Separate generation or presentation requires explicit authorization. Stage
  local pilots. Count first, retried, failed, interrupted and reused answers,
  waits, tokens, elapsed and inference time, RAM, GPU and disk use by role.
  Benchmark one day, thirty days, one year and five years. Forecast by population
  and quiet/crisis rate before any 50-year local history. Checkpoint and stop
  on an unsafe forecast, integrity failure or twelve-hour limit. Verify offline
  replay. Never switch a failed local arm to policy.
- **Confirmation.** Freeze builds, protocols, measures, thresholds and twenty
  genuinely unused 50-year seeds. Check the archived experiment register
  (`docs/acceptance/adaptation.md` in the [archive index](docs/acceptance/consolidation.md))
  and subsequent use before reserving the proposed 81301–81320. Earlier 81101–81120 and 81201–81220
  have been used. Publish every row, failures and missing evidence. New tuning
  after confirmation requires a fresh holdout.
- **Loss review.** Investigate every settlement extinction even after resettlement,
  every rolling 30-day window with at least 20 deprivation deaths and every
  loss of at least 25% of a town's population over 30 days. Distinguish departures
  and travel from deaths. Reconstruct feasible combinations of help from the first
  warning, what people could learn, who could act, authority, time, logistics,
  constraints and actual reasons. Branch at the last viable point, vary an earlier
  and too-late response, and follow survival through replenishment. Report matched
  distributions, worst cases, chronic deprivation and uncertainty. Failed search
  cannot establish impossibility. Keep E4 open and expansion blocked by unexplained
  or preventable losses, unreliable consequential decisions, inaccessible player
  remedies, privacy failures or broken replay.

## Delivery checkpoints

| Phases | Evidence sought |
| --- | --- |
| 0–3 | Trustworthy measurement, shared runtime, physical execution and recovery |
| 4–6 | Survival, knowledge, memory and continuing motivation |
| 7–9 | Open activity, commitments, relationships and conversation |
| 10–12 | Interdependent production, enterprises, learning and recreation |
| 13–15 | Organizations, conflict, authority, generations and succession |
| 16–18 | Measured local judgment, immersive play, authored and generated worlds |
| 19 | Behavioral, longitudinal and player evidence sufficient to assess expansion |

Follow [AGENTS.md](AGENTS.md) for source review, implementation, separate
post-change review, testing, historical preservation and delivery. Passing one
checkpoint does not waive any later requirement.
