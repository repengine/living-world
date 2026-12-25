# One world, from decision to consequence

[Design](../DESIGN.md) defines the target. This map describes the consolidation
runtime. The [engineering record](acceptance/consolidation.md) preserves the
earlier execution review and the evidence behind later changes.
The [ownership table](ownership.md) lists the earlier runtimes. The paths
below refer to `src/living_world/`. Start with a command or personal choice,
then check what the actor attempted, what happened and who could know.

## Entry and history

- `make play` starts [browser.server](../src/living_world/browser/server.py).
  The [player interface](../src/living_world/browser/__init__.py) and
  [research CLI](../src/living_world/research/__main__.py) both use the
  [Ledger](../src/living_world/application/journal.py). The main browser lists
  stories published with a [library](../src/living_world/application/library.py)
  entry in the same transaction. A research session selects one line and its
  new children. Its private inspector runs separately.
- The [library](../src/living_world/application/library.py) selects the shared
  data directory for play, research and replay. An unset or empty
  `LIVING_WORLD_HOME` uses [the standalone default](../src/living_world/infrastructure/paths.py)
  under `~/.living-world`. Earlier society experiments default to its separate
  `lab/` directory. Nothing searches for or migrates previous D&D libraries.
- Each branch has a local revision sequence and an immutable parent revision.
  For a date inside a frame, reconstruct a verified prefix using just the
  recorded replies required. Publish entry and prefix atomically. Check the
  viewpoint at entry. Bookmarks are separate from world state.
- Commands address a line and expected revision. Pending work holds accepted
  replies bound to the operation and exact input. Guard retries and publication
  against stale or conflicting writes. The final receipt and checkpoint commit
  together. Recover elapsed work and costs. Reconstruct recorded decisions
  without a provider. Replaying a branch checks reproducibility.
- [Checkpoint reads](../src/living_world/application/frames.py) verify the
  state, rule version, clock and checksum binding command, replies and events
  before use. A series also checks continuity of the selected revisions.
  Replay additionally reconstructs commands and compares the actual replies
  used, events and serialized state. An individual read cannot establish
  continuity. The separate archived worker runs its own historical code.
- [Coast](../src/living_world/settings/coast.py) builds the initial world.
  [World](../src/living_world/domain/state.py) holds people, accounts, material
  state, knowledge, ties, commitments, time and work. The roll assigns permanent
  numbers at birth or arrival. Some lookups still use immutable account names.
  Keep persistent identities separate from names shown to people and models.
  Check conservation and referential integrity in the domain.

## Follow the actual routes

| Entry | Current path | Question for review |
| --- | --- | --- |
| Player and interpreted attempts | Ledger.run → [play](../src/living_world/simulation/play.py) prepare and step → command, parse and start | Which actions use a task, which resolve immediately, and who validated the participants and location? |
| Timed work and standing orders | [clock](../src/living_world/simulation/clock.py) begin or _start_order → [activities.bind](../src/living_world/simulation/activities.py) and [attendance.join](../src/living_world/simulation/attendance.py) → clock.advance and _execute → validation and delivery | Compare occupied time, effort, displaced work, reservations, interruption, resumption, release and failed execution for everyone affected. |
| Autonomous choices | clock._day → [ambitions](../src/living_world/simulation/ambitions.py) assess and [plans](../src/living_world/simulation/plans.py) review and implement | What can the actor actually discover, choose and schedule? Inspection, repayment, orders, theft, nominations, reports and filings now schedule tasks. A [staffing](../src/living_world/simulation/staffing.py) application needs an independent response. Membership, preference and performed skill are separate. |
| Household and institutional routines | clock._day → economy, [kin](../src/living_world/simulation/kin.py), social, appeals and politics | Trace delegated decisions, defaults, duties and work. [Instruction](../src/living_world/simulation/instruction.py) separates the learner’s request, mentor consent and joint practice. A direct or standing request binds the pupil to that specific offer. Entering during joint practice preserves the pupil’s choice to continue or withdraw. [Exchange](../src/living_world/simulation/exchange.py) schedules repayment before maturity. |
| Observation and interaction | play.nearby, [presence.together](../src/living_world/domain/presence.py), [ways](../src/living_world/simulation/ways.py), correspondence, [knowledge](../src/living_world/domain/knowledge.py) and reflection | The browser distinguishes a visible neighbor from an available listener. Speech reserves both speakers, records words at completion and distinguishes familiarity from earned trust. Posting binds a known address and reserves postage. Searching for a letter occupies the sorting desk. Verify later delivery and reconsideration separately. |
| Meals and deliveries | [Procurement](../src/living_world/simulation/procurement.py) quotes what can be held, bought, exchanged or collected in lieu of wages. [Households](../src/living_world/simulation/households.py) owns space and shares. [Dining](../src/living_world/simulation/dining.py) reserves and consumes servings. [Relief](../src/living_world/simulation/relief.py) checks a signed release at pickup. [Provision](../src/living_world/simulation/provision.py) closes the day from recorded intake. Individual purchases compete with other uses of time. [Meals](../src/living_world/simulation/meals.py) rechecks an offer of food for work. | What is actually at hand? Did someone collect it? What if payroll or guardianship changed? |
| Care and moving home | [Kin](../src/living_world/simulation/kin.py) handles invitations and changes of residence. [Housing](../src/living_world/simulation/housing.py) checks space and consent. [Parties](../src/living_world/simulation/parties.py) checks the travelers, authority and invitation again at admission. | Can everyone reach the door? Is the room still available? Can the host receive a dependent in person? |
| Confrontations | [Conflict](../src/living_world/simulation/conflict.py) occupies each side between exchanges. A levy shares the approach and crossing rules with a household. Its membership and authority come from the current muster. The clock processes arrivals before the alarm. | Can either party also work, negotiate across the pass or attack a departed opponent? Can a survivor actually return? |
| Trade and paid shifts | [Exchange](../src/living_world/simulation/exchange.py) quotes affordable amounts and verifies both sides of a barter. Signing or renewing payroll requires attendance at the appropriate desk. Contracts bind time, site and beneficiary. [Livelihoods](../src/living_world/simulation/livelihoods.py) rebuilds a proposed shift, records an explicit contribution or authorizes a wage. Hired work and food preparation also rederive the batch. The scheduler binds payroll only after reservation. [Payroll](../src/living_world/simulation/payroll.py) keeps each wage tied to the work that earned it through installments, redemption and inheritance. | Separate secured funds, credit with an arrears risk, bulk transport and ordinary household collection. |
| Recorded rights | [Coast](../src/living_world/settings/coast.py) supplies founding survey and concession terms. [Politics](../src/living_world/simulation/politics.py) checks readings and ownership at judgment. [Livelihoods](../src/living_world/simulation/livelihoods.py) prices eligible work. [Provision](../src/living_world/simulation/provision.py) records the earned share on performance. | Is the record current, does it concern these parties and did this worker actually earn the supplement? |
| Transport | [Freight](../src/living_world/simulation/freight.py) quotes accepted consignments against the route, buyer and dispatch day. The clock occupies the buyer or seller at the landing, then the carrier takes over until arrival or loss. | Are cargo and knowledge both delivered to the right place, even if the shop or recipient moves? |
| Equipment and construction | [Production](../src/living_world/simulation/production.py) quotes tool work and experiments, [water](../src/living_world/simulation/water.py) quotes waterworks and [livelihoods](../src/living_world/simulation/livelihoods.py) quotes paid repairs and new tenancy. | Can an ingredient, owner, plot or grant change while work is paused? |
| Petitions and replies | [Politics](../src/living_world/simulation/politics.py) checks the office, record, access and deadline. The clock finishes filed testimony before counting the ballot. [Appeals](../src/living_world/simulation/appeals.py) distinguishes local pleas, replies, explanations and delivery. | Did this person hear the request, have time and make their own statement? Was a failed delivery explained in time? |
| Public works | [Public works](../src/living_world/simulation/publicworks.py) takes a voted or discretionary offer through a private decision, reservations, timed work and payment. Water repairs use the same site, parts and time as private maintenance. [Activities](../src/living_world/simulation/activities.py) owns duration and the distinction between a declaration and work. | Test expired or withdrawn authority and check other construction and material purchases. |
| Possessions | [Custody](../src/living_world/simulation/custody.py) separates delivery at the same site from later retrieval. Inheritance, freight, rent and shared output use the same deposit records. The clock also tracks scheduled returns outside the region to the second. | What can a successor use now? Who carried the property, how much and where? |
| Joint production | [Projects](../src/living_world/simulation/projects.py) quotes a named parcel or allocates output via a shared store. [Social](../src/living_world/simulation/social.py) links deposits and lapse to the offer. Contributions bind the agreed site. Batch inputs can belong to distinct accounts. [Account claims](../src/living_world/domain/accounts.py) are shared by reservation, release, verification of holdings and the balance sheet. Absent partners have title to goods left there. Meetings occupy each willing attendee after acceptance. | Who can reach that store and when? Did each contribution require the other's simultaneous presence? |
| Production and methods | [Production](../src/living_world/simulation/production.py) verifies the learner, skill and source once per distinct experience. [Making](../src/living_world/simulation/making.py) and [method records](../src/living_world/domain/making.py) | Can an unfamiliar undertaking use the same access, resources, skills, risks and ownership as existing work? What changes for other people after delivery? |

## From an accepted proposal to delivery

Only the clock dispatches the due task to material, social, civic and
appeal handlers. The latter delivers requested water against the water
claim already held. A recipient's refusal can end a proposal before an
attempt. [The caller checks](../tests/test_ownership.py) restrict those
completion operations even when a caller aliases the import.

[Presence](../src/living_world/domain/presence.py) distinguishes
site contact from town residence. A person on foot is inaccessible at
both ends of a walk. An actor's site scopes witnesses, even when the
observer was named. [Geography](../src/living_world/simulation/geography.py)
resolves sites from the service, field, source, owner or equipment specified
by the method. Initial access, resumption and delivery use that boundary.
Tasks reserve participants, materials, coins, tools and records.
[Attendance](../src/living_world/simulation/attendance.py) implements
[roles](../src/living_world/domain/participation.py) with different entry
times on the same clock. A task stores its quoted handoff interval. Validation
checks the whole recipient window against that quote. [Handoffs](../src/living_world/simulation/handoffs.py)
apply the consequences of actual receipt to the people, daily access record
and care plan.

[Water](../src/living_world/simulation/water.py) ranks claimants and
quotes each load. Production reserves raw stock in place.
Field stages and water uses are explicit. A timed trip reserves source water
and receiving space via
[accounts](../src/living_world/domain/accounts.py). The clock resolves it
with ordinary validation, interruption, effort and receipts, then rotates
the communal queue by the last claimant actually served.

Homes and services have sites in the fresh coast setting. [Shelter](../src/living_world/simulation/shelter.py)
checks actual presence for overnight protection, repair and witnesses even
when a building changes condition out of sight.

## Finding a service and reaching it

[Layouts](../src/living_world/settings/layout.py) read [settlement data](../settings/greyhaven/locations.json) at founding. Services, fixed assets, land and residences
can occupy different sites in each town. The browser and research CLI use
the same constructor. No later rule selects on a layout label.
[Directions](../src/living_world/simulation/directions.py) separates last
known addresses, posted paths and observed closures from actual access.
[Journeys](../src/living_world/simulation/journeys.py) compares purposes,
travel costs and alternatives. A journey holds proposed stops. A person
who lacks an address can choose a separate journey to a known directory,
then consider the original purpose with the information learned there.
Estimates include labor and the carried fraction of an hour on foot. The clock
occupies a person for one leg or activity at a time. The water rounds
exercise travel to a remote source and delivery back to the household.

- **Seeking food or water.** After a shortage, [visits](../src/living_world/simulation/visits.py)
  can use a known route to plan a departure for a later collection. Reaching
  the queue creates no claim. At departure the actor can have different needs,
  availability or control. A deferred review can also resume after other work.
- **Collecting for someone else.** [Errands](../src/living_world/simulation/errands.py)
  separates the purchase or draw from the handover. Check the supplier,
  quantity, price or jar capacity at collection. The recipient may have left
  or refuse the offer by the time the carrier returns. A completed purchase
  alone establishes neither delivery nor intake.
- **Moving together.** [Parties](../src/living_world/simulation/parties.py)
  checks each traveler on a shared route. The [passage](../src/living_world/simulation/passage.py)
  may finish before the walk to the house. A change of host or invitation
  can prevent admission even after everyone crosses.
- **Working away from home.** [Carriage](../src/living_world/simulation/carriage.py)
  derives the stops from the method. The worker carries the principal’s
  goods in a load of finite capacity. Accounting creates temporary stores
  and retires them when empty. A worker can use a dated resource sighting
  when considering a later job.

Review early exits, cancellation and receipts across occupations.
Distinguish elapsed time from labor and from passive changes such as weather.

## Shared operations across entry points

The [quantity update](../src/living_world/domain/counts.py) is shared by
receipt numbers, item balances and event counters. It grants no authority
to transfer or create goods. [Account rules](../src/living_world/domain/accounts.py)
own ordinary transfers and holds. See [ownership](ownership.md) for storage
operations that can occur separately. The [browser](../web/src/main.tsx)
uses one list renderer for calendar and household entries. Each tab still
supplies its own view.

## Ownership during consolidation

Keep transports and research outside the rules. The application coordinates
history. Domain records express identity, authority and invariants. Simulation
rules decide what can happen. Infrastructure supplies storage and inference.
Settings supply facts, institutions, resources and methods. Earlier campaign
and `societies/` implementations remain sources of behavior and regression
cases during transfer. Keep them out of the shared core.

The [reference inventory](ownership.md) identifies earlier modules, transfer
destinations and regression cases. The [ownership check](../scripts/ownership.py)
ties publication, clock operations, reservations, transfers and seeded outcomes
to concrete definitions and design obligations. Study scripts may inspect
history and run the clock. The production browser cannot depend on research.
The shared [domain](../src/living_world/domain/__init__.py) holds the base
records and checks. The First Playable [campaign](../src/living_world/campaign.py)
holds the earlier world and adapts its player to the same seeded attempt.
Its earlier [provider transports](../src/living_world/providers.py) belong to
the reference inventory. No active entry point may import either.

The [decision rules](../src/living_world/simulation/decisions.py) accept a
callable. The [model identity](../src/living_world/domain/inference.py) and
unavailability signal require no running process. The
[application](../src/living_world/application/answers.py) binds the pinned
local transport on a request, and validates replies and costs on replay
without constructing that transport. Isolated comparisons share a separate
[receipt store](../src/living_world/research/samples.py).

Personal reviews, work choices, care, reflection and other callers currently
decide separately when to request a reply. The application selects one pinned
model for judgment, speech, interpretation and recall. At `b78fbd8` that
model is Qwen3-4B-Instruct-2507 Q4_K_M with a 192-token output limit. See the [comparison protocol](local-intelligence.md)
for the proposed separation of attention, model selection and scheduling.
Model demand and capacity on consolidation remain unmeasured at this review.
The [game comparisons](decision-examples.md) identify situations to test.

## What a decision achieved

The [control adapter](../src/living_world/research/interventions.py) submits
imposed choices to ordinary scheduling and checks branch entry on disposable
copies. The [evidence reader](../src/living_world/research/evidence.py)
distinguishes the actor’s work, attendance at someone else’s activity and
other links. Keep private receipt identifiers out of play.

At `b78fbd8`, `Progress` follows linked journeys through their required stops.
A successful inquiry can leave the decision pending. A blocked delivery
preserves the work already done. A later wage or an optional walk home
cannot turn that blocked delivery into a success. [Performance tests](../tests/test_performance.py)
cover work and dependent care. Compare the [original misclassification](acceptance/consolidation.md)
with those controls before using other choices in a study. A completed
activity alone cannot establish benefit or good judgment.

Use one authoritative operation for equivalent attempts. A proposal can come
from a person, a policy, a model or a valid standing instruction. Preserve
the decision and its evidence separately from performance. Recheck authority,
consent, presence, time, resources and capacity against current circumstances.
Account for every participant and resolve uncertainty once. Publish actual
effects, observations and retained progress. Let subsequent choices depend on
what each person learned. Keep research attribution downstream of those facts.

When two paths disagree, locate the missing representation or shared rule.
Remove competing implementations as callers move. Demonstrate transfer beyond
the motivating example and record residual gaps in the [register](capabilities.md).

## Dependency review

Time units and timestamps live in the [calendar](../src/living_world/domain/calendar.py).
Water capacities live with resource records. State validation consumes
accounting and invariant checks. Neither needs the world module at runtime.
The clock dispatches each accepted delivery directly to its rule owner.
A policy that can propose activity takes a required [submission interface](../src/living_world/simulation/proposals.py).
The clock supplies `begin` at the call site. Peer routines forward it
unchanged. The protocol offers no access to binding, delivery or time.
[Source accounting](../src/living_world/simulation/sources.py) separates
withdrawals and rights from production and collection policies. Private
decision evidence does not import planning or water operations.
The [occupation rules](../src/living_world/simulation/occupation.py)
release participants and claims and charge spent time. [Timing](../src/living_world/simulation/timing.py)
owns the durations of simple actions. [Outcome rules](../src/living_world/simulation/outcomes.py)
attach the receipt, record cancellation and close the wider purpose.
A pass crossing starts through the clock, including for a party. The
passage owner closes a crossing only when due or after death. The
active graph now has a regression check against mutual dependencies.

A source report uses the same [unclaimed quantity](../src/living_world/domain/accounts.py)
as production. At a spring this is limited both by claims restricted to the
spring and by claims on the total supply. The intermediate balance before
adding reserve stores is private to that calculation.

## Activity ownership after the dependency review

The active imports form a directed acyclic graph. A [submission](../src/living_world/simulation/proposals.py)
can ask for an arrival review. The clock dispatches it to
[appointments](../src/living_world/simulation/appointments.py). The review can
result in a new attempt, a deferral or no work. [Mandates](../src/living_world/simulation/mandates.py)
supply hiring authority. [Shifts](../src/living_world/simulation/shifts.py)
quote terms. Only binding can accept them. [Cargo](../src/living_world/simulation/cargo.py)
records the product held away from its owner.
[Payroll](../src/living_world/simulation/payroll.py) settles the particular
performance, including partial claims, redemption and succession. Work,
delivery and receipt of wages can have three different dates.

[Preparations](../src/living_world/simulation/preparations.py) can put an
authorized purchase and separate handoffs ahead of departure. Group
members must still be able and willing to leave. [Residence](../src/living_world/simulation/residence.py)
rechecks the right to occupy a particular place. [Lodging](../src/living_world/simulation/lodging.py)
keeps the request and the delivered reply separate. Adoption or an offer
of shelter does not convey a person or move their possessions.

The [reply rule](../src/living_world/simulation/replies.py) binds the matter a person
is answering before an instruction waits or a journey starts. A founding
right with no retained event still has an identity. Recheck at binding,
resumption and completion. Delay cannot turn consent to one proposal into
consent to a new one. The [handoff rule](../src/living_world/simulation/handoffs.py)
records actual receipt and social response. [Access records](../src/living_world/simulation/access.py)
separate a person's visit to the stall, deliveries and later consumption.

## Attributing work to its participants

A [receipt](../src/living_world/simulation/outcomes.py) records the immediate
request behind attendance. The [reader](../src/living_world/research/evidence.py)
separates a declaration, a person's own work, actual participation in someone
else's activity and later linked effects. A previous association can explain
a second lesson. Only the new request can initiate its attendance.

[Prices](../src/living_world/simulation/prices.py) come from the board a
person can inspect here or the last one they saw. Each side can have different
evidence. A [tender](../src/living_world/domain/participation.py) lets a
buyer propose precise terms. Delivery still requires both people and goods.

[Equipment](../src/living_world/domain/resources.py) can have a fixed site,
be carried or await collection at an estate deposit. [Reach](../src/living_world/domain/presence.py)
and permission are separate. Patching another person's carried implement
requires their presence at handover. [Succession](../src/living_world/simulation/custody.py)
changes title while the property stays where it was. Collection uses the same
limited load as other property in the deposit.

### Practice and subsequent interest

[Instruction](../src/living_world/simulation/instruction.py) checks consent,
time and proficiency at the lesson. The clock records both shares of the
completed hour before either person considers continuing. Their mutual
preference can inform a later search. It grants no position or claim on
future labor. The [crossing](../src/living_world/simulation/passage.py)
checks portable equipment against the same pack as provisions. A fixed
implement stays at its site.

### Rest and foreseeable demands on time

The [clock](../src/living_world/simulation/clock.py) accounts for actual
intervals in the conditions that held before the next event. The
[recovery record](../src/living_world/domain/recovery.py) combines naps,
separates interrupted intervals and carries unmet sleep forward. The
[sleep policy](../src/living_world/simulation/recovery.py) considers illness,
exertion, personal shortages, known engagements and orders.

[Attendance](../src/living_world/simulation/attendance.py) records a
private estimate for a co-present awake recipient. It can come from the
planned arrival of a carrier or a later handoff within a local task. Only
actual attendance occupies the recipient. An estimate seen in the notebook
is no guarantee the carrier will arrive. It cannot grant consent. People
asleep do not witness other people's local exchanges.


### Time after a choice

[Itineraries](../src/living_world/simulation/itineraries.py) estimate known
routes from a person's own directions. Later stops inherit the preceding
location, elapsed time, walking and effort. [Daily choices](../src/living_world/simulation/agenda.py)
compare the combinations of provisions, drinking water and shelter they
can still reach today. A worker can knowingly take an attractive offer
that conflicts with an errand. A remote stock level, successful purchase
or a free place in line cannot be inferred from the estimate.

[Recovery](../src/living_world/simulation/recovery.py) records exposure
as conditions are experienced. [Shelter](../src/living_world/simulation/shelter.py)
uses that record at the boundary before new weather affects the next day.
A stored drink takes the same time and reservation under a standing
instruction and a direct command. [Water](../src/living_world/simulation/water.py)
can reopen a missed appointment after care ends, even with an empty spring.
Only completed meals count at ordinary sittings. The clock schedules
the last feasible purchase, relief pickup and meal from their durations.
[Attendance](../src/living_world/simulation/attendance.py) includes known
promises and orders when planning sleep, collection and eating. A stop during
a [crossing](../src/living_world/simulation/passage.py) reserves a packed
portion or personal drink on the same clock. The traveler remains occupied.
A reversal returns unfinished supplies. People who need feeding must wait
for assistance at a stop where they can meet someone.


[Personal intake](../src/living_world/simulation/intake.py) reports recorded
consumption, yesterday's result and outstanding impairment. The clock
can stop a long wait privately before the final meal or water opportunity.
An estimate includes using the supplies after collecting them. An actor
only sees local availability and known routes. A suggestion cannot authorize
an order. The [presence rules](../src/living_world/domain/presence.py)
also own physical capacity to start work and distinguish an audible
approach from having time to engage.


### Household authority and provision

[Households](../src/living_world/simulation/households.py) separates
membership from reach. Forecasts allow for returning residents. Actual
claims require presence, permission and unreserved goods. A meal share,
a discretionary withdrawal and authority to spend a common purse are
different rights. A paused or delayed transfer cannot switch addresses.
A tenant can leave coins for a standing weekly charge. A pooled tenancy
draws from its named common fund. The charge never follows the tenant
to another address. [Custody](../src/living_world/simulation/custody.py)
holds rent at the premises until collection. The tenant still owes any
unpaid amount. Moving, collecting a deposit and holding office are
separate changes.

[Contributions](../src/living_world/simulation/contributions.py) compares
keeping personal supplies with available transfers and other plans.
A known due date can justify the trip. Only arrival allows inspection
of the purse. Pending deposits can motivate a later review without being
credited early. Collection and storage occupy the person executing them.
The comparison uses an offline policy and a weekly opportunity. It does
not establish general household governance.


### Dependent meals and observations

[Access](../src/living_world/simulation/access.py) distinguishes a legal
duty, being in reach and learning of a shortage. A report snapshots what
a present carer could establish. The notebook keeps its date. The clock
reopens a missed check when conflicting work or rest ends. A return trip
can discover that some or all of the food is already there. A superseded
purpose keeps the purchase, the expense and the elapsed work in history.

[Support](../src/living_world/simulation/support.py) compares a prospective
helper's obligations, relationships, spare supplies and needs. A patient
attends for the whole activity. A person under two or at health 15 or
below needs help to eat under the present rules. This boundary is a
simulation assumption. [Dining](../src/living_world/simulation/dining.py)
uses the diner's stores, accessible table share and any portions the helper
offers, in that order. It checks both people, the agreed duration and the
same serving after interruption. The player's standing authority to accept
a meal does not authorize nursing or voluntary work for someone else.

### Waiting for help and settling the day

Choosing to bring water, drawing it, having it in a jar and serving it
are distinct. The carrier considers their own competing commitments and
either returns to a meeting or serves people at the source. Named
recipients must have the final minute free. Someone who heard the offer
can seek another helper at the expected time. A lost opportunity or refusal
does not count as a drink. A direct order to carry supplies leaves them for
later. Intake and the carrier enter the daily exposure record together.

When the clock reaches midnight it completes due activities before closing
the day. A later return cannot supply a missing result for a period of absence.
The last report can remain visible to a carer after its authority expires.
A separate issue remains for the evidence used in scheduling a scarce draw
and for private requests which outlive the need that prompted them.

A report of water rationing belongs to the observer, site and day.
The person can allow time for an expected queue. Collection still uses
the actual source on arrival. A routine request for help can lapse on
intake. Only the person and helpers informed of that change can use it
as evidence. A request for goods in its own right survives a meal.

Work estimates use the employer responsible for each offer. Private and
paid practice can both matter to a learner. An aim to produce for oneself
still requires the right output. Settlement distinguishes town pay,
pensions and the market's unpaid bills.

A private request can lead to a collection trip. The witness estimates
the walk, pickup, return and handoff from personal evidence. This sets
the time to meet and reconsider. It grants no right to goods or another
person's time. The local visit can expose a shortage. If the recipient
hears an arrival estimate and waits in vain they can reconsider. Late
water in hand gives the recipient a separate opportunity to drink.

### Reaching help together

A known price can outlast the day's observation that a stall was empty.
A visitor can check the shelf again. A housemate cannot inspect it by
reading the visitor's map. A preview uses the same visible signs as
deliberation without committing an observation on the player's behalf.

A guardian can ask a dependent to accompany them to a local destination.
Refusal is possible. Each traveler needs available time, health and
access for each leg. A local agreement gives no right to change residence,
cross the region or authorize someone else's next activity.
A final visit for relief records what each traveler can see.
Collecting an allocation and consuming a meal occupy separate intervals.
An expected delivery names what the recipient will receive. A person
packing in exchange for food is offering food to the dependent.

A dispatch can use several routes at once. All orders in the visit
compete for one local surplus. A signed road bid also limits the quantity
the distant buyer will take. The same limits apply on resumption and
departure. Pending cargo and the sight of a bid cannot feed a resident.


### From an offer to usable supplies

A duty to review trade survives a conflicting short task. The review
checks the serving delegate and current mandate. Someone off site can
seek the market first. Offers use its books, the last trading period's
local withdrawals and posted limits. Sales have to leave a reserve for
local use while waiting for another shipment. This policy assumes the
recent rate continues. It cannot predict lost production or a new buyer.
Town work away from the market reports inputs used on return. A change
of custody alone is not consumption.

The visit to the landing is a proposal. A carrier takes market property
out of circulation at the counter. Loading binds actual accessible
goods, payment and space for the departure day. Recheck the local
reserve, buyer, office and route before departure. Empty carts and
unsold goods still need returning. The buyer's landing is fixed at
dispatch. A delivery elsewhere than the shop comes under local custody.
Reports reach a witness or follow the post. Promised, shipped and
uncollected quantities matter to the next order. Only goods at the
shop can be sold there. An order for the player to trade authorizes
the trip and handling described on the market notice.


### Stock age and payment histories

Markets know public route closures. A charter to trade still permits
local business during a shipping interruption. If every wholesale
connection is closed there is no ordinary trade visit. An outstanding
specific instruction still has its own checks.

[The setting](../settings/greyhaven/preservation.json) describes
storage losses and the last usable day. Withdrawals use the oldest
available goods first. Each hold keeps its own dated portions through
revalidation. A later delivery cannot replace spoiled inputs. A pause
releases the goods and resuming needs a new reservation. Midnight
interrupts work with expired inputs before completion. Unused stock
retains its dates through return, payment in kind, inheritance and
custody changes. In transit a consignment reconciles losses at its
expected arrival and on subsequent days of delay. Until then its
manifest describes what left. Production creates new dated output only
on successful work. This is an estimate of deterioration in the chosen
setting. It has no continuous temperature model.

To attribute later settlement to earlier performance, a research trace
replays the selected ancestry from its founding events. Each parent
stops at the precise fork. Branch replay alone still checks only its
own frames and agreement with the parent checkpoint.


### Processing and usable output

A stocktake is a conditional physical estimate. It uses the current
hiring mandate and potential workers at the counter. It includes
water collection, walking, effort, the return of borrowed equipment,
delivery, purchase and time to eat. A stale map can disqualify a
proposed route from the report without telling anyone of a closure.
The schedule is conservative. It does not optimize every possible
sequence, promise participation or predict all future interruptions.
The existing supply review still draws on the physical estimate. It
must instead use evidence available to the manager.

[Equipment](../settings/greyhaven/equipment.json) identifies the type
of tool a method can use. A job title is an opening circumstance.
The owner can use other tools, including property actually collected
from an estate. Some operations also require reusable goods. The
[opening register](../settings/greyhaven/implements.json) supplies a
pan to each founder of working age and twelve to each market. The
market lends from its stock for its own jobs. Otherwise the worker
brings the implement. Equipment is held with supplies and occupies
space in both directions. Returning it neither creates output nor
counts as consuming a material. Interruption releases a direct hold.
Property already entrusted to a carrier still has to come back.

A market's daily receipts record the net amount delivered into stock after
rent, seed and returned equipment. Contributions in the field are still
in transit until handed back. A merchant uses these receipts and sales
at the counter. The research kitchen schedule confers no knowledge about
the availability of other workers. A council chair who has seen the spring
today can use the last observation, which may have become stale.

The market charter supports four-day terms. A public circular carries a
dated copy to another market with a day of travel and a further day's
delay at each closed crossing. Reading the desk requires presence. The
buyer can supersede an offer without updating copies already on the road.
An agent bringing a shipment to the landing must still have both current
signatures, the stock, capacity and authority to charge the particular
buyer. A private shipment is an attempted sale against the purchasing
mandate at the landing. Ordinary notice delivery entails no shipment.

A loading reservation reduces what the carrier can accept. The signed
request still shows what the buyer posted. A merchant can count their
own loading, a witnessed departure, a dispatch recorded at the counter,
a delivered statement or a pickup report. The work board uses the desk
alone. A shipment becomes overdue only after a reported arrival time.
A delayed dispatch report cannot reopen a receipt for the same shipment.
A pickup can cover several
trips, and each return increases market stock only by the amount unloaded.
The register retains settled entries through the possible lifetime of a
posting and closing statement. Unanswered dispatches can remain stale.

Market staff can change one line of two signed postings. A counteroffer
identifies the goods, limit, unit price, toll and deadline. The other desk
can authorize less or decline. Both signatures still need to hold on
departure. The source register closes the order against departures and
sends a dated statement, including zero released. Bookkeeping does not
take a worker's shift. An unanswered letter is not a refusal. A late
statement can prompt a fresh decision to seek a replacement. That visit
still requires someone to reach the books, set aside funds, find space
and load the goods. A commercial mandate covers its ordinary purchases.
A reply alone cannot start unrelated business.

An input counts as a possible substitute when the same material
conversion used in production could meet a local shortage that existing
stock cannot. Officers use their own water evidence. A possible batch
predicts neither a worker's decision nor the actual yield. The regular
outside catalogue, price rule, local reserves and courier route remain
bounded. The settlement statement reports dispatch only.

The browser shows the observer's own completed operations at the
current instant within the last journal page even if a new errand has
started. Five suggestions appear initially. Additional suggestions use
a disclosure control. Free text remains available.


### Beds, roofs and posted terms

Households hold title, pantry rights and tenancy separately from sleeping
places. Residents have precedence after damage. A dry cover protects the
same beds as the roof. Current guests, named invitations and physical
handoffs compete for the remaining places. A floor under a dry roof
prevents exposure even when crowded sleep is disturbed. A reservation
alone gives no protection away from its site.

The setting supplies the first owners' offers and public signs. The
directory can advertise a price. Only the door reveals space. An owner
may change or withdraw an offer where it is posted. The guest and host
meet for the ordinary handoff interval. The guest holds the fee, the
house holds the last bed and interruption releases both. Completion
confers use for a day. A new notice cannot change that agreement.
Expiry divides the clock even during sleep. Inspection and warnings
use the observer's circumstances. Sleepers compare the hours they can
still rest with the walk, price, risk and expected cover. Arrival
can teach them that a host has left, changed terms or lost a bed.
A new review excludes this failed approach during the search.
No reservation is made from afar.

An errand can have successive stops. The application submits the first
task through the scheduler. The journey binds the remaining purpose,
including the original building or beneficiary. Each stop requires
another admission and reservation. The resident compares actual offers
on arrival at the market. A paid purchase stands if a later walk or
repair fails. Standing research interventions follow the same physical
path. They do not demonstrate personal deliberation.

Merchants retain local issues for a normal trading cycle plus transit.
Before releasing a surplus they protect the greater of the last such
interval's withdrawals and the recent rate over the same future span.
An internal delivery changes distribution. Only imports, exports and
local production change total supply before loss and consumption.


### Requests for a place to live

The prospective guest has a personal address book. Founding residents
know the initial public addresses. Subsequent signs have to be read.
Writing uses the town the sender has learned. Only delivery binds a
house. A local request takes the applicant's preparation time. The
host need only be free for the decision. An addressed request goes to
the post for the same hour and prepays both legs at the ordinary
per-leg fee. The carrier calls on a nightly circuit after allowing
time for the journey. Each leg checks its own addressee and destination.
A reply in transit cannot authorize a move or inform the sender.

The household can compare personal standing, remembered setbacks and
the expected benefits and costs of leaving. A paid request does not
reserve any other person's time. After acceptance each traveler has
to qualify separately. A host still present can confirm a change.
Otherwise the party carries the invitation until expiry or the actual
entrance. Failure releases only the affected arrangements. The
applicant can try another host if the need persists.


A private appeal can reach another trusted listener through a second
conversation. Recognition of a refusal, an explanation, an unfilled
dispatch or a missed return can prompt review. The requester cannot
observe the remote failure of an errand. An expected delivery is a
dated expectation held by a witness. Only a performed handoff reduces
the original amount. A later meal is a separate event.


### Resuming and reviewing an unmet request

A task has one owner even when someone else is eating, receiving
a parcel or attending a lesson. A paused task retains its remaining
seconds but loses its reservation. Rejoining the table requires
the same ingredients and a fresh claim on the household supply.

The quantity a person asked for, the shortage they perceive now and
the amount already supplied can differ. Before disclosing a request
to another listener, the requester checks personal supply or the
last care report and considers any volunteer still in reach. A missing
volunteer and a missed handoff can prompt another approach. Seeing
someone still there before their deadline gives no reason on its own
to treat their promise as broken. Expiry records an unfulfilled request.
Only actual intake establishes that a person ate or drank.


### Using the survival record

The [separate review at 8b29361](acceptance/consolidation.md)
follows an unmet need across the daily boundary. A personal warning depends
on what the person can already see and what remains possible. The closing
exposure records intake and harm even when later help succeeds. A previous
report can explain a carer's concern. It cannot establish what a child ate
in the meantime.

Read the offer of a shift separately from the choice to take it. Incoming
cargo can affect a posted shift before anyone has unloaded usable stock.
A worker can react to finding no offer without ever having seen the order.
The same distinction matters for a household preparing to receive goods
or waiting for help. The next review concerns which facts were personally
observable and which need a communication channel.


### Who can know of an event

An [observer](../src/living_world/domain/presence.py) must be awake and
physically present. A sleeping resident still occupies a bed. The fact
of missing food overnight can prompt a deferred review. The review must
wait until the resident can see a directory and must leave enough time
to reach the service.

[Perception](../src/living_world/domain/perception.py) records the actual
parties, the recipients of a full account and the people who received a
limited sight or sound separately. A [line of sight or hearing](../settings/greyhaven/locations.json)
need not follow a footpath. The speaker chooses volume for their own
statement. Someone who hears words through an opaque partition cannot
identify the voice by sight. Seeing a handoff gives no entitlement to
its terms. A journal page, wait, watch and recollection use the version
available at the time. Later movement cannot change whom the observer
met or retrospectively reveal a private answer.

[Public notices](../src/living_world/simulation/notices.py) have a
location. A filing can be learned on a later visit. The office index
can then identify a record, whose inspection still takes time and checks
custody. Public standing orders lapse at the office where the terms are
posted. A document carried by an individual requires access to the
holder. A book held in an archive also requires access to its office.

[Family news](../src/living_world/simulation/biography.py) uses the
published occurrence to distinguish witnesses from relatives awaiting
notice. Bereavement, recognition of a child and competing claims must
use the recipient's own evidence. Passage of title can precede knowledge
of the distribution. Personal knowledge of an estate is retained with
the event that supplied the terms.

[Route search](../src/living_world/simulation/routes.py) accepts the
traveler's known ways or the carrier's public network. [Postage](../src/living_world/simulation/postage.py)
checks the time available for collection, the crossing and the final approach.
A sealed circular can reach any serving town. A personal letter goes to
the town on its envelope. Changing registered residence files an address
change with the current and former desks. Only a received form can redirect
an addressed bag. Every forwarding leg has its own departure and evidence.
The deadline and seal stay with the letter. A reply, return or lodging answer
has its own transport time. No trip gives the sender a live location.

[Letter writing](../src/living_world/simulation/letterwriting.py)
considers the recipient's correspondence and the cost of getting to a desk.
An intended reply still needs a journey, an available service and a paid
hour of work. A second letter received during writing remains unanswered.
An actual invitation, posting or experiment can be a personal attempt.
Progress requires separate evidence of a meeting, answer or skill change.
A visible transfer between participants can leave a sighting without
revealing the contents of a parcel, a debt or a private agreement. An
account entry alone does not place a donor beside a beneficiary.


### Statements and judgments

A concealed act has one outcome. Each observer compares the same attempt
with their own ability to recognize it. A glimpse can leave a loss with
no named culprit. The person can reconsider recent contacts using what
they saw and where. A later report of the same activity, affected person,
place and minute can contradict that explanation. The comparison cannot
consult an undisclosed identity. It can conflate similar incidents.

Keep a statement, its source, onward route, each listener's confidence
and any withdrawal together. The listener assesses a voice once even
when two people repeat it. Direct experience contributes separately to
regard. The speaker can reconsider, decline to speak or spend time
warning someone. Another disclosure is needed to correct that listener.
Private inference and hearsay alone cannot authorize an arrest.

A person who reads a posting or receives news about a distribution has
a different receipt from a witness. A research comparison requires the
reader's own audience and a link to the underlying event. Different
receipts do not multiply the number of cases.


### Why someone believes an account

People can assert, invent, repeat, dispute or withdraw a report and
admit a fabrication. Intention stays with the speaker until disclosed.
A listener can hear the same words either way. Withdrawing a claim
reduces reliance. Admitting deceit can also give the listener reason
to distrust the speaker. Neither changes the events described.

A letter carries the account as written. Its reader makes a judgment
upon receipt. A correction can overtake the original or never arrive.
A witness can weigh silence, an immediate conversation and the expense
and time of posting to someone farther away. Assessments are rebuilt
from the listener's sources, retaining dissent and the effect of
withdrawals. A prospective helper can lose preference to someone else.
The report supplies no stolen goods, debt discharge or authority.

When help arrives, a recipient can compare using supplies on hand with
purchasing them. A quoted purchase needs accessible stock, payment and
time for trade. The same method holds and consumes inputs for whoever
chose it. The person who gave a part has no control over its later use.

An experience records the view available to its owner. Keep the
original occurrence, time, channel, place, skill and wording when a
person interprets it differently. Shared recall needs both people in
the actual encounter. Private notes preserve the act of writing.
World setup supplies personal background separately.


### Personal experience and changes of mind

A person has ten recent experiences, twenty recent milestones and at
most six episodes per acquaintance. Preserve a first meeting, recent
contact, an unresolved concern and a range of significant events.
Practice groups actual shifts by skill, occupation at the time, town
and workplace. Each setting keeps its first and latest example, hours
and count. A move or a new occupation cannot rename earlier practice.
A repeated consultation of any one event cannot add a shift.

Expectations use the person's dated appraisals. A consistent day can
reinforce once. Opposite experiences on the same day offset one another.
Retain the first example of each sign and compare the most recent twelve
days with evidence. Every three net indications reinforce the expectation.
The current feeling can fade separately. A private work comparison records
the effects of both on each eligible alternative and the supporting events.

Retrieve by current site, work, encounters, concerns, emotional significance
and known commitments before consulting an optional topic. Show different
experiences before repetitions. Distinguish experiencing an event, keeping
a dated copy and recording a claim in one's own words. A copy requires a
personal source no more than a day old at both start and completion.
Someone with spare time can choose to make one after correspondence.
The writer retains forty entries. Only the writer can consult the notebook.

An appeal may have a different requester and beneficiary. Keep the audience
of the initial request and of each new exchange. Missing a request need
not mean missing a later one. Only someone who heard a promise can resent
its breach. Only the requester, still authorized and able to reach the
volunteer, can act on an explanation they heard to extend the deadline.
Actual intake, supply and knowledge of the result remain separate.


### Remembering an encounter

The event and its personal interpretation keep their original dates.
Reconstruction supplies the date someone can actually recall. Personal
memory and significance extend the period of precision. A later meeting
of the same people on another day, in the same place and activity,
can supply a mistaken date. For handovers the kind and direction of
transfer must match. Absence of a similar episode leaves a gap.

A long separation or a question can prompt someone to mention a shared
experience. Save the spoken account and any competing source privately.
A writer may choose to spend a minute checking a contemporary record
of that particular event. Bind the statement, the writer and the entry,
then recheck on resumption and completion. Free notes carry no such proof.
An owner who checked an entry may then weigh whether to tell the other person.
That takes a separate opportunity. An addressed remark occupies the speaker
alone. An exchange requires time from both people. Both use the same physical
reach, word duration and hearing rules. No message supplies a player's reply.

A trusted acquaintance asking about work may hear about a new kind of work
personally performed since a shared encounter, and about an active intention
to improve at it. Practice and an intention do not confer a job title.


### Perceiving a possible livelihood

A posting, a person's reading of its terms, their ability to qualify
and their willingness to apply are distinct. An advertised opportunity
has a place, an authority, terms and a lifetime. A discovery is a dated
copy. Closing an office elsewhere does not update the reader's belief.
The player can see a requirement they lack. Only qualified applications
are suggested. A person may also learn of a possible teacher from a
household trade, an answer, a lesson or work they can see. A request
can be declined even when the person was right about the skill.

Keep a private comparison for choices about ambitions, shifts and
personal plans. Retain individual sources and reasons for screening,
the scored alternatives and, for a model, which choices it saw.
Separate no alternative from an actual preference. The limit on
concurrent pursuits applies after comparison. A trusted example,
learning enough for a known post or acquiring a missing sample can
prompt a new review as soon as the person is free. Keep its source
across a save and check it against the person's own evidence.

Payroll membership restricts shifts for that employer. Reserving a
service to an office requires separate authority. A paid shift binds
the appointment under which it began. Private work has its own terms.
An appointment can inform a preference. The occupation changes only
after the corresponding work is actually done.


### Reviewing a changing opportunity

A change of terms, waking or arriving can prompt an inspection at
the relevant desk. Compare with the observer’s dated copy. Only a
personally significant change justifies reconsidering a choice. An
occupied person can retain the reason until free. A trip to inspect an
old offer binds only that trip. Arrival requires a new assessment.
Waiting for someone has a comparable limit. Notice their availability
in person, with no access to their future schedule.

A filing stays at the office where it was submitted. The person with
authority has to receive it while present and awake. Meeting the
applicant elsewhere cannot reveal their papers. An earlier reader
can remember what was filed without knowing of a later withdrawal.
Answers and withdrawals use the same office as the filing.

### Continuing a purpose

The private history of an intention preserves its original motive,
stage changes, dates, source events and reasons. Keep the first and
twelve most recent changes in the working record. A deferred purpose
has lost priority. A suspended one has met an obstacle. A later review
can resume either. Repeated failed inquiries lengthen the wait between
visits, with a one-week limit on that delay. A chance to approach
the person directly can cut the wait short. A refusal still stands.

A letter can answer a specific delivery. The sender’s original posting,
the first delivery, the reply and its receipt stay distinct through
forwarding and recovery. An independently written letter remains a
new overture even if the words match an expected reply. To answer,
use `reply to NAME, your words` at the sorting desk. An exchange
of letters can satisfy a wish for contact. No claim about goodwill
or the truth of the words follows from delivery.


### Keeping a promise after leaving

The live appeal determines what can be delivered. Each listener
retains the terms actually heard and dated changes. The listener’s
calendar, notebook, deliberation and standing reply use that copy.
A donation elsewhere cannot update them. An in-person inquiry can
reveal a smaller balance or close the matter without identifying
someone else who helped. Someone who is asleep cannot give the update.

The carrier can commit personal funds or draw water while away.
Check those local terms on collection. Check consent, care duties,
the original agreement and the remaining amount at the handoff.
A changed need can leave the carrier with purchases and spent time.
There is no advance permission for another request or an unsolicited
transfer. An ordinary offer of water needs the same assent as food.

Each volunteer can reconsider attending at the last agreed place,
using personal directions, time, risks, current supplies and the
evidence for the promise. The trip shares ordinary journey planning.
On arrival an encounter, another person's availability and an actual
transfer remain separate conditions. An unseen move supplies no
forwarding address.

### Evidence for a shared undertaking

An agreement and a participant’s knowledge have different lifetimes.
The offer, pledge, contract or work order controls execution. A party’s
dated copy of the terms controls recall, reminders and the notebook.
Only a witnessed response or performance can update that account.
An absent participant may still expect work that has finished. Finding
a deposit on return establishes what can now be collected. Collection
requires its own activity. A private setback can explain a person’s
own difficulty without blaming the absent partner.

A person considering work can use familiar methods, remembered examples
and reported supply. The observed product of a shift can matter to
someone who needs it or has heard a request. Seeing a product grants
neither the skill nor a claim on it. The estimate of private work and
the later decision to try it use the same material rules. Only an
actual inspection can settle an uncertain source.

A delivery may require drawing water, buying goods or doing a shift
on one’s own account. The planned item and quantity for the recipient
are separate from the scale of production. An announcement can
influence how each party uses the interval. Work, walking and the time
to return can displace a meeting. A failed collection can prompt a new
decision to visit the remembered place. Only contact there permits a
correction, a fresh review of need or a timed explanation. The estimate
can remain with a sleeping or absent recipient until the meeting passes.

### A receipt, use of the goods and personal evidence

The perishable inventory identifies units by expiry and receipt. An
ordinary reservation takes the earliest expiry first. Collection on
another person’s behalf can bind the handover to a particular receipt.
Another purchase of the same age cannot discharge it. A transfer for
which a new receipt is issued retires that part of the old balance.
Consumption, spoilage, return of a reservation and freight use the
same balances. The internal movement history records the inputs to a
transfer or meal without disclosing a previous holder’s other business.

People at the market hear their own terms. An absent officer’s signature
can authorize a shift but cannot appear as the worker’s memory of it.
A person estimating the yield of a remote source uses the report for the
location they know. Discovering a change on arrival and checking the
status of an outstanding project can each lead to a fresh decision.
Neither is a prerequisite for quoting production from an earlier report.

### What changed someone’s mind

The giver and recipient can both remember a transfer. To count as
reconciliation, help must have been received from the person concerned
and recorded in the recipient’s firsthand account. The worker carrying
the goods can differ from the donor. An account from a third person
can affect reputation without implying a personal favor.

A person who cannot act yet retains separate reasons to review
ambitions and activities. A known method, evidence of demand and
access to its inputs can arrive in different orders. Alternatives
record the aim, method, an action if a practical start is clear,
and reasons for exclusion. The three active interests limit pursuit
after comparison. A preference can outlast the opening that prompted it.

Workers can anticipate pay or the proceeds of their own work. The
comparison fixes the wanted return and its basis in personal experience.
A forecast accompanies the activity and any shipment. It is matched
against the actual work and its own receipt. Redeeming or settling a
different debt cannot repair that history. Recent feelings can fade
independently of a learned disposition.

Quiet time alone carries no evidence of satisfaction. The current
measure requires rewarding choices on distinct days with other feasible
work, plus a later preference for continuity over a practical alternative.
It currently recognizes an experiment with a sample on hand and work
the resident can start for their own account. Someone can have other
good reasons to stay without supplying that evidence.

The market posts unmet demand. People at the market decide whether
they can spare time for additional work, which methods they know and
what would be displaced. They can decline. A paid, independent or
voluntary shift uses the same route estimate and start. Materials in
transit stay in the load until deposited. Access still depends on the
mandate when claiming supplies and when doing voluntary work.

### Liabilities and material evidence

Opening debts are known. The legal balance can change before a
debtor learns of it. A charge made in someone’s absence leaves
a private statement at the office. A visit can supply the evidence
before the postal round reaches the debtor. Payments reduce both the
actual and perceived obligations. A late statement adds its own change
once. An inheritance can change either party. Decision inputs, prompts
and the personal book use the last balance known to the resident. The
amount and identity of the claim still bind actual payment.

Trade across the regional boundary is recorded separately in each
direction. An internal delivery redistributes supplies. For each stream
and item, the amount dispatched equals the amounts received, lost in
transit and still aboard. Goods reserved for a pending dispatch are
still in the seller’s possession. Total deliveries across the region
include deliveries to outside buyers and cannot measure imports.

### Acting on earlier observations

A market board, a sighting of a public work and a receipt at the trading
desk have specific readers and dates. Leaving with the information
cannot undo it. A successor can read a docket on site. That gives no
updates to an absent predecessor. A public carrying limit can inform a
trip. Private reservations reduce the actual load at the landing.
The same distinction applies to estimating a shortage and authorizing
payment. Dated reports inform options and personal inquiries.

A possible remedy can involve several stops. Before ranking, compare
the known route, expected work and current commitments. Keep the
observation and the decision with the journey. Recheck each leg and
each service separately. A completed purchase still costs time and
money if the repair is unnecessary on arrival.

A pursuit records what counted, when and for whom. Held coins still
belong to the saver. A transfer out can reduce retained earnings.
An unrelated gift cannot restore them. A debtor can feel relieved
before an older charge is known. Keep that assessment private and
distinct from proof. Later advice can correct an earlier conclusion
or describe a new obligation. Retain formative and recent outcomes,
unresolved assessments and the outcomes still affecting eligibility.

Someone can interpret rejection without accusing the other person of
harm. New contact or help can prompt reflection on a prior experience.
Reflection cannot restore permission to approach. A person describing
work to a visitor can draw on their own review and results. Preserve
the distinction between what the speaker remembers, what they share
and what the listener can do.

### Seeking another participant and revisiting a choice

A sighting can identify where someone was without demonstrating what
they know. A report about a document can suggest where to ask without
granting inspection or revealing a private transfer. A personal approach
is an estimate. Arrival can disprove it. A subsequent encounter can
reopen the question. The person who takes a journey can become an
attendee while a different person leads the work. The request alone
does not finish the journey.

Loan dates prompt a private comparison of known obligations and the
trip and handover each would require. The legal deadline is independent
of the reminder. An outstanding intention can also supply its own date
and grounds for reconsideration. These reasons wait for the person to
become available. None of them selects the next action.

A private comparison can retain the time and materials at risk. Prior
work, expectations of pay and reactions to a family loss enter through
the person's own dated assessments. The exposure changes the value of
an attempt, leaving the physical check, duration and possible loss of a
sample to execution. A private judgment never binds a player.

### What a resident knows about orders

An order can change water allocation or authorize a purchase before
someone across town learns about it. Witnesses retain the event and its
stated duration. A visit or departure lets a resident check the market,
landing or source. Away from the posting, a resident can report a dated
observation. The listener retains the reply as testimony. Reading a preview
cannot add a witness. Missing a cancellation can discourage a petition.
Missing a new order can cost a trip and a filing before the clerk confirms
that the order already exists. A separate purchase or relief request
remains possible.

### Proposing one paid shift

A market forecast includes work in progress. A public call for labor or
a personal approval can support a paid shift. A spending limit by itself
cannot. At the market a worker can file an offer for an unposted job.
The signer can read it later and answer when both are present. The
proposal expires after one day. Only the identified employer can accept
the stated terms and only the worker can start work.

Approval holds the agreed amount against the signed limit for one day.
The worker can still choose other work, withdraw or let the approval
lapse. The production path reserves materials on starting the job.
A later change in stock leaves a valid agreement intact. The shift carries
the approval into its attempt and wage history. An unpaid balance follows
the ordinary claims process. The employer's estimate of useful output
uses expected supplies, other promises, losses and observed withdrawals.
An estimate cannot create goods or an earned wage.

At the market, use `propose paid fish` for a five-minute filing.
Check **Notebook → Staffing** for the employer, hours, pay and deadline.
Use `withdraw shift` at the desk to withdraw. A signer can use
`approve shift Ruan` or `decline shift Ruan` with the worker present.
Allow two minutes for the answer. To take an approved shift, use
`work paid fish` where the job and desk share a site, or
`travel for work paid fish` to collect supplies and travel.
