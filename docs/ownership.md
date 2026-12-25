# Consolidation boundaries

The production player enters through `browser.server`. Community studies enter
through `research.__main__`. The same classification drives the import check
and the 90% consolidated coverage calculation. Mixed files count in full.

[The checker](../scripts/ownership.py) reads the table below as data.
`make check-agents` checks the listed modules, destination files and regression
paths, then inspects imports and protected operations. `make test` uses
`.venv/bin/python scripts/ownership.py --files` for the separate runtime floor.
That list excludes historical modules and scripts. Historical modules still
contribute to overall coverage. A passing check establishes neither scenario
transfer nor readiness to remove an earlier runtime.

## Earlier executable code

Each row names **direct** modules in one directory under `src/living_world`.
The check expands the list exactly, including initializers. A reference may
depend on shared code. Active code cannot import a reference. Keep the listed
regression running until the destination demonstrates the scenario and the
retirement condition in the engineering record. Update the row in the same
change as a transfer. Removing the last file requires reviewing the category,
its old entry point and its tests together.

| Directory | Modules | Destination | Scenario | Regression | Retirement condition |
| --- | --- | --- | --- | --- | --- |
| . | api campaign_clock campaign game generation institutions persistence projections providers pursuits society | application.journal | Enter an authored campaign and return in winter | tests/test_play.py | Demonstrate creation, player continuity, disclosure and recovery in the common browser |
| societies | __init__ __main__ archive engine inspector meter minds model reports | research | Inspect an unentered society after delegated decisions | tests/test_societies.py | Preserve decision provenance, private evidence and usage accounting |
| societies/region | __init__ __main__ engine events life report social state trial views | simulation.clock | Follow regional events across settlements | tests/test_region.py | Demonstrate local evidence, travel delay and consequential regional response |
| societies/living | __init__ __main__ economy engine minds people report trial world | simulation.economy | Trace a shortage through household choices | tests/test_living.py | Demonstrate competing claims, livelihoods and subsequent reconsideration |
| societies/life | __init__ __main__ activities assets benchmark browser contracts economy engine finance journal justice knowledge material material_types people play report routing social training trial world | simulation.activities | Interrupt work and resume a resident life | tests/test_life_engine.py | Demonstrate material continuity, obligations, consequences and replay |

First Playable owns `campaign` and `providers`. The former supplies a
player's skill to `mechanics.attempt`. Shared resolution and the engine's
checks stay in the consolidated coverage gate. The historical transports
stay in the full run. The local adapter, identity, simulation, application
and research store are all active. Tests assert this classification and
that no migration exceptions remain. A new root-level dependency must
pass the inventory check.

The earlier D27 trial command always reports that its subscription window
is closed. Moving a historical plan cannot grant permission. The offline
[trial controls](../tests/test_life_trial.py) still test accounting and recovery.

## Review competing implementations

The [duplication check](../scripts/duplication.py) uses the same source
classification and includes active study scripts and browser source. Check
[reviewed distinctions](duplication.toml) against their callers and tests
before changing either side. See [development](development.md) for the gates.

Follow the effect even when the name changes. Ordinary goods pass through
accounts. Only dispatch and spoilage can also take stock directly, and
only arrival can also credit a lot. The [checker](../scripts/ownership.py)
restricts those operations, spending, changes to account totals and writes
through simple local aliases, including an inventory lookup passed to
`increase`. A copied dictionary used for a forecast is separate. A live
dictionary obtained from the same owner is still protected.

## Consequential work

The [caller tests](../tests/test_ownership.py) protect the authorized
delivery path for economy, social, civic, appeal and water operations.
The obsolete unclocked counterparty path was removed. The reserved name
remains forbidden to prevent a new caller from reinstating that bypass.
These structural checks complement the [route tests](../tests/test_convergence.py)
for authenticated, elapsed action and the consequences of refusal.

For `11D`, [payroll](../src/living_world/simulation/payroll.py) owns wages and
settlement. Carriage, exchange and provision can record earned wages.
Only payroll collection and procurement can settle specific claims.
[Payroll tests](../tests/test_payroll.py) check installments, held shares
and inheritance against the original performance.

## Reading history

Only the journal publication method calls the frame encoder. History,
preview, lineage and matched comparisons read verified rows. Lineage
uses the same codec with a read-only connection. The audit observes the
replayed events. A series checks continuity within its range. Only a
replay compares transitions with stored states. The archived worker
keeps its isolated historical imports.

## Submission

Only the clock supplies `submit=begin` to a policy. A receiving rule must
declare a required keyword-only `submit: Submit` and may pass that same
callable to another rule. It cannot supply a fallback. The checker rejects
other keyword values, optional or positional substitutes, direct reassignment
and newly unauthorized references to the clock entry point. Ordinary player
entry and isolated interventions still use that entry point directly.
The scan checks syntax and known aliases. Review indirect references,
constructed arguments and effects separately. The withdrawal writer moved
with its definition to `simulation.sources.withdraw`.

## Group movement and outcomes

`simulation.clock.begin` is the only permitted caller of `clock.travel`.
[Parties](../src/living_world/simulation/parties.py) verifies membership
and authority for a household or muster. [Housing](../src/living_world/simulation/housing.py)
checks space and the host’s terms. Only `clock._arrival` and `kin.death` can
call `passage.close`. A crossing and admission are separate outcomes.
[Group tests](../tests/test_parties.py) exercise a detour, an interrupted
approach and changed authority.

The scheduler writes the activity receipts and the simulation records
journey outcomes. [Research](../src/living_world/research/evidence.py)
reads those records. It cannot settle an activity. [Performance tests](../tests/test_performance.py)
check which decision owns each stage and whether a required delivery occurred.

## Dependency and instruction checks

The [ownership tests](../tests/test_ownership.py) require an acyclic active
import graph, including function-local imports. The scanner now follows
list mutation as well as updates to dictionaries. Personal orders and
civic hearings have separate writers. Only the command handler can ask
the clock to queue a personal instruction. The authoritative check of a
reply lives in [replies](../src/living_world/simulation/replies.py).
The checker also constrains payment, commission, occupancy, hiring,
office transfer and handoff calls. These checks cannot prove a record
means what its author intended. Recheck terms, participation and time
through actual attempts.

Practice credit belongs to the lesson. Only [instruction](../src/living_world/simulation/instruction.py)
considers a new mentoring preference after the clock records attendance.
The [attribution checks](../tests/test_attribution.py) challenge premature
credit and double counting. The ownership scan has zero known exceptions at
`c74a341`. A clean import graph cannot establish willingness or performance.

Only the advancing clock can account for [sleep](../src/living_world/simulation/recovery.py).
Only the daily boundary can charge a shortfall to the next day's labor.
The rule for finishing a rest has the same delivery boundary as other
activities. The [controls](../tests/test_recovery.py) check the additional
interruption receipt and reject inconsistent active and paused intervals.


The [household rules](../src/living_world/simulation/households.py)
own access to shared goods and the named funds for rent. [Custody](../src/living_world/simulation/custody.py)
records where property awaits collection. [Preparations](../src/living_world/simulation/preparations.py)
proposes actually collecting it. Travel, freight, errands and retrieval
use the same capacity in [resources](../src/living_world/domain/resources.py).
A proposed [contribution](../src/living_world/simulation/contributions.py)
goes through the ordinary scheduler. The daily boundary can settle only
the lease against an existing deposit.

### Meal authority and timing

The chair can issue a limited [mandate](../src/living_world/simulation/mandates.py)
at the council to a deputy who is there. This delegates discretion. A release
requires a decision at the stalls by an available official. The merchant
can post a separate daily offer before leaving. The applicant occupies
time collecting the reserved food. [Relief](../src/living_world/simulation/relief.py)
checks the identity, term and remaining authority again before payment.
[Dining](../src/living_world/simulation/dining.py) binds each serving and
rechecks the diner's right at the table. The caller checks restrict both
effects, procurement and settlement. The exposure study observes only
daily intake values after the clock has advanced.


[Support](../src/living_world/simulation/support.py) assesses whether a
potential carer can participate and would offer the time. [Attendance](../src/living_world/simulation/attendance.py)
binds a patient for the whole service. [Access](../src/living_world/simulation/access.py)
retains the observer's last meal report separately from the day's result.
The same intake owners apply during a journey and when a carer helps.

[Drinking](../src/living_world/simulation/drinking.py) organizes requests
and possible trips. [Water](../src/living_world/simulation/water.py)
validates and carries out a booked collection or service. Only
[sources](../src/living_world/simulation/sources.py) accounts for
a drink. Only a completed activity can spend the reserved measure.
The ownership checks guard these calls and the two different effects.
Access selects the relevant day for all statements about a care plan.

[Needs](../src/living_world/simulation/needs.py) records satisfaction
of a contingent request on actual intake through dining or water.
[Appeals](../src/living_world/simulation/appeals.py) owns its terms,
witnesses and settlement. Receipt of goods alone cannot settle a need.

[Assistance](../src/living_world/simulation/assistance.py) compares
present means and the prospect of obtaining supplies. It shares
[errands](../src/living_world/simulation/errands.py) with carer decisions.
[Delivery orders](../src/living_world/simulation/delivery_orders.py)
bind an explicit answer to the original request. A gift alone conveys
no such intention. Suggestions and research openings use the same
local estimate. A posted response still needs execution.

[Parties](../src/living_world/simulation/parties.py) binds local
accompaniment to the consenting travelers, responsible adult and
destination. [Journeys](../src/living_world/simulation/journeys.py)
and [ways](../src/living_world/simulation/ways.py) apply the ordinary
route and occupancy checks. [Relief](../src/living_world/simulation/relief.py)
owns the decision to seek the table and the later allocation.
[Freight](../src/living_world/simulation/freight.py) owns the combined
quantity a market can offer across different routes. Its `assess` reads
personal reports and accessible books for decisions. Its `expected`
counts actual cargo, commitments and custody for execution.
[Shipment records](../src/living_world/domain/shipments.py) keep dated
reports separate from the regional balance. The [tender register](../src/living_world/simulation/tenders.py)
files closing statements by dispatch. A later copy cannot add more cargo.

[Commerce](../src/living_world/simulation/commerce.py) brings the
merchant back to the books and proposes the loading trip. [Shipping](../src/living_world/simulation/shipping.py)
binds and checks the consignment, its actual store and payment before
release. [Arrivals](../src/living_world/simulation/arrivals.py) handles
the subsequent crossing, spoilage, receipt and notice. [Transport](../src/living_world/simulation/transport.py)
owns capacity and entrusted loads shared by jobs, sales and collection.
[Accounts](../src/living_world/domain/accounts.py) records actual local
issues. Freight uses that history to estimate future demand.


[Lots](../src/living_world/domain/lots.py) owns the stock dates and
dated withdrawals used by accounts and freight. [Preservation](../src/living_world/simulation/preservation.py)
settles storage losses and interrupts work that has lost its inputs.
[Frames](../src/living_world/application/frames.py) supplies the same
bounded ancestry to the history reader and event trace. [Journal](../src/living_world/application/journal.py)
reconstructs the chosen prefix for the [decision audit](../scripts/community_audit.py).


[Kitchen](../src/living_world/simulation/kitchen.py) estimates a
sequence of batches for the survival record using the same material
plans, equipment, cart capacities and journeys as execution.
[Equipment](../src/living_world/simulation/equipment.py) selects
tools and identifies reusable implements. The batch accounts for
their title in addition to the supplies consumed. The physical
[link](../src/living_world/simulation/ways.py) constrains both
walks and the audit of a proposed itinerary.

[Directions](../src/living_world/simulation/directions.py) records local
observations on arrival and during a visit. [Accounts](../src/living_world/domain/accounts.py)
records net production at the point of receipt. [Tenders](../src/living_world/simulation/tenders.py)
owns the signed register, delivery of dated copies and the active term.
[Shipping](../src/living_world/simulation/shipping.py) binds accepted
consignments to the signatures and consumes the remaining offer on dispatch.


[Recipes](../src/living_world/simulation/recipes.py) computes conversions
for production and the merchant's assessment. [Bargaining](../src/living_world/simulation/bargaining.py)
owns personal judgments at the desk. [Bargains](../src/living_world/simulation/bargains.py)
validates proposals, answers and the remaining authority on a line.
Tenders returns the dispatch account on the same courier service.
[Commerce](../src/living_world/simulation/commerce.py) schedules reviews
and visits. A price declaration does not release goods.


[Accommodation](../src/living_world/simulation/accommodation.py) owns
places, competing claims and dry cover. [Stays](../src/living_world/simulation/stays.py)
owns a limited right to sleep under posted terms. An invitation to
join the household remains with lodging and housing. Directions owns
the observer's copy of a notice. Reservations, participation and
elapsed exposure use the shared scheduler and recovery rules.


[Maintenance](../src/living_world/simulation/maintenance.py) owns
residents' responses to damage. Shelter owns the actual use of supplies.
[Refuge](../src/living_world/simulation/refuge.py) weighs staying or
seeking another place before sleep. Both use journeys and appointments
to review conditions after walking. A stop can fail without invalidating
a purchase or work already completed at an earlier stop.


[Postage](../src/living_world/simulation/postage.py) owns personal
addresses, desk access, charges and physical delivery checks.
Correspondence owns ordinary letters. Lodging owns the return forms
and invitations. [Relocation](../src/living_world/simulation/relocation.py)
compares potential hosts. Migration owns the review of continuing need.
Housing owns capacity and release. Parties validates the travelers
and the final approach to the offered building.


[Outreach](../src/living_world/simulation/outreach.py) owns selection
of another listener and the conditions for extending an existing
appeal. Replies resolve the reference. Attendance records a heard
return time. Appointments schedules reconsideration and assistance
asks each new listener for their own response.


[Task](../src/living_world/domain/state.py) identifies its own
interruption and remaining interval. Timing quotes initial durations
for fixed operations. Dining checks the recipient's share, including
on a carer's resumption. Needs measures supplies in hand. Outreach
decides whether another private request is justified. Appeals retains
the terms until performance, lapse or expiry.


[Presence](../src/living_world/domain/presence.py) distinguishes
occupancy and access from the ability to witness. [Perception](../src/living_world/domain/perception.py)
owns the audience, participants and restricted observations at emission.
The event projects the same observation to the journal, the player's
recent history and personal memory. Only [current events](../src/living_world/domain/state.py)
can supply new practice or direct performance credit. [Notices](../src/living_world/simulation/notices.py)
owns the visibility of filings and office records. [Biography](../src/living_world/simulation/biography.py)
applies family news after observation or delivery. Kin handles material
succession and checks whether a claimant can act. A later notice does
not settle a second estate.

[Postal service](../src/living_world/simulation/postage.py) owns charges,
approaches and the address register. [Correspondence](../src/living_world/simulation/correspondence.py)
makes deliveries and keeps receipts. [Personal letter writing](../src/living_world/simulation/letterwriting.py)
uses the same journey and scheduling owners as other visits.
[Personal development](../src/living_world/domain/development.py)
records attempts from the actual events. Selecting an experiment in
the planner or leaving for a desk can no longer count as an attempt
at the underlying personal aim.


[Claims](../src/living_world/domain/claims.py) owns personal sources and
their effect on confidence and regard. [Concealment](../src/living_world/simulation/concealment.py)
uses the shared check for each observer of the same act.
[Attribution](../src/living_world/simulation/attribution.py) considers
who might have been involved. [Disclosure](../src/living_world/simulation/disclosures.py)
decides whether to tell someone. [Testimony](../src/living_world/simulation/testimony.py)
transmits the account or its correction. A suspicion cannot replace
the direct evidence required for custody.


[Statements](../src/living_world/simulation/statements.py) parses spoken and
written declarations. [Judgments](../src/living_world/domain/judgments.py)
reconstructs a listener's current account and its sources from claims.
[Knowledge](../src/living_world/domain/knowledge.py) binds interpretation to
perception. [Tool care](../src/living_world/simulation/toolcare.py) owns the
equipment quotation, comparison and consumption for a repair.


[Experience](../src/living_world/domain/experience.py) owns dated episodes,
practice and notebook entries. [Recollection](../src/living_world/domain/recollection.py)
selects among them. [Impressions](../src/living_world/domain/impressions.py)
preserves the reasons behind learned expectations.
[Notebook](../src/living_world/simulation/notebook.py) owns the decision
and the writing. [Request news](../src/living_world/simulation/request_news.py)
distinguishes whose business a request concerns from who heard the answer.
[Workshop](../src/living_world/simulation/workshop.py) binds and completes
equipment work, salvage and trials. It uses production for skill development
and delegates repair to tool care. Production never imports the workshop.


[Conversation](../src/living_world/simulation/conversation.py) owns both
addressed speech and exchanges. It rechecks reach and substantiates a
claimed correction. Recollection owns the distinction between a dated
source and an uncertain reconstruction. Notebook owns the choice to
consult and the resulting private revision. Conversation owns the
subsequent choice to tell someone and the physical act of speech.


[Staffing](../src/living_world/simulation/staffing.py) owns vacancy
terms, qualification and the appointing decision. [Discovery](../src/living_world/simulation/discovery.py)
owns a reader's attention and assessment. [Instruction](../src/living_world/simulation/instruction.py)
finds possible teachers from evidence. [Reconsideration](../src/living_world/simulation/reconsideration.py)
passes a reason to ordinary planning after simultaneous work settles.
[Work options](../src/living_world/simulation/work_options.py) keeps
the result of asking production and scheduling what a shift requires.
These are separate from [mandates](../src/living_world/simulation/mandates.py),
which checks the authority under which the work can proceed.


[The hiring desk](../src/living_world/simulation/hiring_desk.py) owns
the place, recipient and current reach of a filing. [Employment](../src/living_world/domain/employment.py)
retains the terms and receipt. [Intentions](../src/living_world/domain/intentions.py)
owns dated changes of purpose. [Development](../src/living_world/domain/development.py)
applies experience and verifies performance. [Ambitions](../src/living_world/simulation/ambitions.py)
compares possible aims and schedules review. [Correspondence](../src/living_world/simulation/correspondence.py)
binds answers and deliveries to the envelope held in the personal
[record](../src/living_world/domain/experience.py).


### Requests away from the meeting place

`domain.requests` separates the current appeal from each listener’s
dated statements. `simulation.request_news` updates those accounts at
a hearing and arranges a later review. `simulation.appointments`
returns to the ordinary journey and activity owners at that review.
`simulation.errands` binds purchases at the source. It defers checks
that need the other person to contact. `simulation.clock.deadlines`
lists scheduled boundaries including outstanding reviews.

`domain.agreements` owns personal copies of terms and evidence of
performance. `simulation.custody` owns discovery and collection of
shares left at a site. `simulation.methods` finds possible uses for
personally known methods. `simulation.production` quotes and executes
the underlying work. `simulation.errands` binds a delivery to an
acquisition receipt. `simulation.attendance` issues and withdraws
estimates at contact. `simulation.agenda` weighs time conflicts.
`simulation.appointments` routes a return to the appropriate personal
review without supplying a decision for either person.

### Supplies and receipts

`domain.rations` owns daily requirements. `domain.accounts` handles
the transfers. `domain.lots` reconciles dated units in stores, on hold
and in transit. `simulation.surveys` records the supplies visible here
and estimates supply elsewhere from personal evidence.
`simulation.directions` applies the discovery rules on arrival.
`simulation.work_options` presents the shift terms and
`domain.deliberation` checks the observer of each cited reason.

### Evidence of benefit and choice

`simulation.relationships` checks the direction of help.
`domain.claims` records the recipient’s account used at the next
`simulation.reflection` review. `simulation.priorities` evaluates
preparation and the appeal of longer-term goals before
`simulation.ambitions` adopts or defers any of them.
`simulation.workshop` quotes the same experimental batch for the
planner, the available activities and the actual attempt.

`domain.expectations` checks forecasts and assessments against the
relevant receipts. `simulation.prospects` makes a work forecast and
interprets personal output. `simulation.payroll` interprets cash and
discharge of arrears separately. `simulation.work_options` checks
the routes and starts the chosen shift. `simulation.voluntary`
assesses further work on the same terms without awarding a wage.
`simulation.shifts` records the contribution at deposit. The movement
and the deposit can occur separately.

`domain.credit` reconciles known balances with outstanding notices.
`simulation.loans` posts rent, loan, inheritance and payment entries.
`simulation.correspondence` handles the route and delivery, while
`simulation.directions` allows a local inspection on arrival.
`domain.shipments` separates incoming, outgoing and internal freight.
`simulation.shipping` records dispatch. `simulation.arrivals`
records receipt and spoilage. Aggregate traffic is derived.

`simulation.approaches` compares known trips and work before selection.
`simulation.remedies` builds proposals from personal price and supply
reports. `simulation.freight` reconciles the reports a merchant has
read. `simulation.shipping` checks capacity at the landing.

`domain.attainment` evaluates evidence for a personal aim.
`domain.accounts` tracks retained earnings when funds leave the
person's possession. `domain.development` keeps assessments and
completed pursuits. `simulation.reflection` handles reconsideration
of an interpersonal concern. `simulation.self_report` supplies
permitted accounts of work to `simulation.conversation`.

`domain.knowledge` retains a sighting. `simulation.approaches` compares
the routes to someone or something with the time the person expects
to have. `simulation.journeys` tracks the whole trip, including work
led by the other participant. `simulation.payments` supplies reminders
and personally known repayment options. `simulation.valuation` records
the contribution of an expectation to the comparison.
`simulation.reconsideration` raises a pending review for a step that
has become due. `domain.deliberation` retains the reasons until use.

### Order evidence and single-shift offers

[Knowledge](../src/living_world/domain/knowledge.py) retains the observer's
dated order evidence. [Notices](../src/living_world/simulation/notices.py)
owns local access and the status someone can use elsewhere.
[Remedies](../src/living_world/simulation/remedies.py) uses that person's
evidence. The council checks actual orders when processing a petition.

[Demand](../src/living_world/simulation/demand.py) owns the forecast and
calls for work. [Shift requests](../src/living_world/simulation/shift_requests.py)
handles the private filing, employer's comparison, answer and lapse.
[Employment](../src/living_world/domain/employment.py) preserves the
proposed terms and the two parties' receipts. [Livelihoods](../src/living_world/simulation/livelihoods.py)
compares the worker's alternatives again after approval.
[Shifts](../src/living_world/simulation/shifts.py) binds the actual work
and consumes a matching approval once. [Payroll](../src/living_world/simulation/payroll.py)
accounts for the earned wage and outstanding balance.
