# From a decision to work

This inventory follows the consolidated coast runtime at `314dc74`. The last
column identifies the rule to enforce. See [current ownership](architecture.md),
[capabilities](capabilities.md) and the [implementation record](acceptance/consolidation.md)
for delivery and exceptions. An initial review of the callers found more routes
than the three in the [control](acceptance/consolidation-review.md). Files below
are in `src/living_world/simulation` unless qualified.

## What uses a clock

A choice, intention, grant of authority, refusal, consent, standing instruction,
declaration of posture, withdrawal or belief revision can take effect at the
decision boundary. Receiving an involuntary effect needs no voluntary action.
Posting a levy to an account, transferring title under an established will,
paying accrued wages, applying a standing rule or recording a deadline also
needs no new worker. Check that the rule exists, covers this operation and
remains in force. Passive decay, weather, illness, aging and gestation happen
with world time. Reading a view of known history, pausing and saving take no
world time.

Carrying, inspecting, teaching, attending, bargaining, preparing and delivering
are activities. Elapsed time displaces other activities. Labor measures
sustained effort, so a short exchange of coins can occupy minutes without
using a full work hour. A journey, battle, shipment or posted message may
have its own intermediate deadlines. It must still exclude incompatible work
and have a real route. A promise to deliver and an authorization to spend
are decisions. Fulfilling the promise and collecting the delivery have their
own requirements. A recipient need not work while a parcel travels. A
student must be free throughout a lesson.

## Entry and resolution inventory

| Route | Where effects can start or bypass the clock at review | Physical and authority requirements |
| --- | --- | --- |
| Application, browser, research | `application/journal.Ledger.run`, entry, fork and replay → `play.prepare/step/command`. Research controls change environment via `clock.block`. | Branch, identity and revision precede any change. A control, query, watch or diagnostic cannot act for a person. Preserve accepted answers and in-flight stages on interruption. |
| Direct, interpreted and combined attempts | `play.parse/start`, `decisions.decide`, `making.parse`, `ways`, `play.command` speech, Direction and ordered work. Direct combat orders call delivery. | Parse only proposals. Confirm unfamiliar methods. Bind and recheck each stage separately after displacement. Keep speech local. No outcome, consent, tool or repeat authorization from prose. |
| Standing work | `clock._start_order/begin/_execute/deliver`, `activities.bind/stop/resume`, expiry, `kin.death`, `politics.hold`. Some operations inherit a one-minute default. Only batches charge interrupted effort. | An order grants permission once. Recheck rights and context at start, resume and completion. Reserve named participants, sites, tools, materials and payments. Retain elapsed cost, release holds once on interruption or failure. |
| Policy and local private judgment | `ambitions.assess/contact`, `plans.review/implement`, `reflection.review`, `livelihoods.choose`, `decisions`. Survey, debt, will, gift, petition, nomination, theft, report and imports can resolve directly. | A private choice or career interest is instant. Inspection needs the actual record. Reports and filings need communication. Separate a reported offense from adjudication. No appointment by personal preference. Follow up blocked or displaced plans. |
| Exchange, defaults and paid work | `clock.deliver`, `exchange.complete/repayment/defaults/contracts/finish/spot`, `provision.output`, `livelihoods`. Automatic repayment and market maintenance differ from direct work. | Check the exact creditor, amount, principal and contact. Hold offered property. Honor actual dates. Match batch, account, payer, wage, appointment and available payroll. A written obligation can expire during absence. |
| Skill and production | `instruction`, `making`, `production.plan/produce/mend/salvage/experiment`, `shelter.upkeep`, `water.project`. Review simultaneous instruction and maintenance after an interruption. | Separate a request, a willing teacher, attended instruction, practice and career choice. Reserve equipment and specific supplies for the quoted duration. No double use or feedback without participation. |
| Household and neighbors | `kin._dependent/_seek/_migrate/daily`, `dependents`, `meals`, `shelter`, `water.rounds/arrivals`, `provision.house/settle_meals`. Household work, moves, aid, automatic sales and daily consumption overlap. | Separate intake of already held food, posted entitlements and transfers requiring a donor or collector. Test displaced care, preparation, assistance, lodging, accompaniment and access at intake. No household reach by registration alone. |
| Requests, agreement and contact | `appeals.open_request/dispatch/act/settle`, `social._initiative/_outstanding/_response/_meet/_dispatch`, `projects`, `correspondence`. Initiative can give goods immediately. Acceptance can create completed recreation. | A response can be immediate to a present offer. Charge attendance, delivery, letter writing and interception. Test communication delays, expiry, exact contributions, refund and the owner's ability to collect. |
| Freight and institutions | `plans.market_review/water_review`, `freight.commission/draw_grain/orders/dispatch/receive`, `politics.daily/perform/hearing/_road`. A vote can directly pay and execute road repair. | Distinguish valid mandate, dispatch, transit, arrival and collection. A ballot can authorize work only. A willing worker must secure time and timber and actually perform it. Limit records, public decisions and delegated spending by current jurisdiction. |
| Movement, coercion and conflict | `clock.travel/_arrival/turn_back`, `ways`, `kin._depart/arrive/move`, `politics.begin/combat/incident/hold/release`. Army participants can overlap unrelated work. | Preserve origin, actual journey, return and permissions. Combat posture precedes timed exchanges. Combatants, detainees and travelers cannot simultaneously work elsewhere. Interruptions, harm and death must end impossible work. |
| Observation, development and studies | `domain/state.World.emit`, `domain/knowledge`, `domain/development`, `reflection`, `play.notebook`, `scripts/community_audit.py`. Town and site checks diverge. The study infers performance from event names. | Scope observations to channel and reach. Reconcile execution with physical receipts, changed accounts and recorded attempts. Distinguish completing an experiment from improving a method, learning and later benefit. |

Study each new caller by the operation it actually performs. A new initiating
route needs the same neighboring case as the existing ones. A test that calls
a resolver directly can check its arithmetic but cannot establish elapsed
execution or independent action.

## Operation time

The generic minute default is gone. The [activity owner](../src/living_world/simulation/activities.py)
classifies declarations, individually timed operations and variable quotes.
A reply, posture or change to a standing rule is immediate. The next combat
exchange, invitation, joint visit, delivery or construction has its own due
time. Permission requires the right actor even when it requires no time.

The crossing provides a comparison of supplied and voluntary work. A vote
authorizes a quote at the posted timber price plus the offered pay. The
worker separately considers the offer. Reserved funds remain accounted for
until released or spent. A withdrawn trade mandate prevents completion.
Self-supplied work needs the same site, timber, time and effort.

A challenge first has to reach its target. An immediate stance within an
existing confrontation changes participation or the next exchange. The
[conflict resolver](../src/living_world/simulation/conflict.py) holds each
participant until a withdrawal or an actual exchange. A march uses ordinary
travel. The destination recruits defenders at arrival. A change of posture
cannot reach across the road. Withdrawal frees time, but survivors still
need a passable return route.

Spoken exchanges hold both participants for the brief interval that was
formerly charged after the reply. The scheduler publishes the words and asks
for a reply only if both are still there. Hearing words is evidence of
contact. A separate, understood act is needed to establish a promise,
reliability or aid. Storing the words does not establish their truth.

The community water queue decides order of access. Each carrier has a timed
claim. Water that has been promised stays at its source until completion.
The unreserved supply limits other draws, including production. An outgoing
drink stays in its jar and cannot also be consumed. Room for deliveries is
limited. Every actual trip costs one hour whether it serves one drinker or
three. The order rotates after the last actual share. A handoff of held
supplies, including answering a request for a filled jar, takes one minute
and no labor hour. The deadline for a request can be later than delivery.

An adult providing a meal can hand over held portions, buy outstanding
portions, redeem earned pay, seek help or work for real food. A local request
takes five minutes. A purchase or collecting earned pay takes an hour. The
quantity and purse are fixed when reserved. Working for food binds a batch
and its actual labor. The stall must still be authorized at completion.
Food received is distinct from food eaten. The daily record keeps both.

An evening order uses the current stall and the same quoted stock,
money, time and effort as a direct purchase. Repeated reviews before close
allow a late collection if there is still an hour free. A household
contribution reserves space until put away. A withdrawal still occupies
that space until collected. Pledged membership can permit a transfer of
credit. Shopping takes a person's time. Automatic player provision
covers personal food purchases and taking a share at the table. It does
not pledge relatives' funds or convert goods or debt.

Daily intake sums earlier meals and portions now eaten. A share at the
household table can be eaten at home. Public relief allocates ready food
to people attending the stall. Neither operation creates a portable
supply for the following day. The intake study observes each actual
settlement, including the traveler path.

A public office can authorize work on a damaged common asset. The weekly
review can retain its funds. An offer does not force anybody to take the
job. The worker must be free and have local access both to supplies and
to the job. The public contract binds the station, supplier, authorization,
wages, material cost and expiry. Repairing waterworks uses the ordinary
project plan and updates its condition and maintainers.

A learning attempt needs an observed event for that learner and skill.
Repeating the receipt does not repeat the experience. A lesson identifies
the student. A work or trial receipt identifies the person doing it.
A distinct finishing technique can supply a second learning experience
within one timed job. A useful failed experiment can teach something
without producing a successful object.

A standing mandate grants permission. Dispatching a lot occupies the
person arranging it at the landing. One handling hour covers a load up
to the size of a road carriage. Several lots on one visit share that
capacity. Holds cover supplies, the buyer's money, tolls, finite outside
bids and the day of departure. Recheck the signed terms, role, route,
available labor and exact destination before payment. Unfinished lots
are distinct from cargo for which the carrier has actually departed.
Delivery takes the full route duration from departure, even at night.
Later revocation does not recall a paid lot.

A plea for help or a public motion takes five minutes to make. A person
can answer yes or no to a received request immediately. Explaining an
obstacle requires a quarter hour with an actual obstacle and a reachable
requester. Extending the deadline changes the standing terms as soon as
the requester agrees. A private obstacle alone establishes no excuse.
A separate statement of testimony occupies two minutes at the council.
At the deadline the presiding witness can count statements already made.
Interrupted testimony has to fit the remaining window for that same motion.
The weekly levy follows the last authorized rate. Revising it is a choice
by the available office holder. Theft risks discovery only at the point
of taking, after the target and goods are within reach.

The holder need not spend a second interval receiving a delivery made
in person. At another site, title can pass immediately while use of a
parcel waits for a collection. A one-minute pickup takes one purse and
up to twelve units, the same load used for travel. A new receipt during
collection stays behind. Death and interruption free the load. If the
owner dies, a successor needs access in their own right.

Leaving for a fixed period schedules an arrival to the second from the
end of preparation. Returning early requires the last hour of the
passage or the time still left, whichever is shorter. The outside route
must be open for arrival. During absence the world makes no assertion
about personal experience beyond this region.

Where a position has restricted access, an application takes five
minutes at the hiring office. The official answers in two minutes.
The applicant can withdraw, leave, or change their circumstances.
The official's mandate, applicant's qualifications, funding, vacancy
and exact offer must still hold when the appointment is delivered.
A personal preference does not confer a post. A post does not perform
a shift. Production checks membership while offering and carrying out
the work. An occupation change through this path follows performance.

The right to an earning supplement is distinct from performance. The
first matching paid shift during a concession period can include its
share. Payroll requotes the batch before acceptance, binds the earning
period and honors the accepted terms. Payment or arrears requires a real
work receipt. A title changes neither a person's occupation nor their
level of experience. A survey ruling needs the current record, the
original parties or their successors and a still-disputed parcel.

## Reading the receipt

The [reader](../src/living_world/research/evidence.py) checks the actual
attempt number, the deciding actor, the participants and the precise
results from execution. The ordinary audit samples contested personal
and official reviews. Use `--mode all-choices` to include other recorded
decisions such as work and instruction. An individual may participate
in an activity led by someone else. A linked event in a later operation
is reported separately. A direct link, including to an obstacle or a
stale proposal, proves no benefit.

The [branch comparison](../scripts/community_branches.py) checks the
same initial state and registered occasion. It compares observations at
equal world times against routine care. It reports visible events
separately from differences. When observed, actual intake is dated
per person. Missing observations do not count as zero or survival.


Immediate changes to the terms of a public office or posted market offer
require access to that office. A signature can authorize future work while
its author is away. Expiry without a signer leaves a gap in new offers.
Writing for dispatch occupies an hour at the post with one coin reserved
and an address chosen from the sender's knowledge. Resuming the same letter
does not update it to a more recent address. Searching at the sorting desk
takes an hour of effort even if there is no letter to intercept.


A preferred occupation suggests a default for an unqualified work command.
A due private appointment has priority. Workers can specify the account.
[Livelihoods](../src/living_world/simulation/livelihoods.py) validates an
offered batch against a fresh physical quote before taking supplies. The
market may authorize a voluntary contribution. Revoking that permission
prevents resumption. A previously accepted paid shift retains its wage and
precludes a second payroll commitment during suspension. A worker without
a funded payer may earn an enforceable arrears claim.


Freight room is a public aggregate at the landing. The posted maximum
for a personal order uses expected departure after an hour of handling.
A household's stock is a separate question from the portions a member
can withdraw. The inquiry and the physical withdrawal use the same
protected reserve. Both reports exclude commitments already held.


[Scripted controls](../src/living_world/research/interventions.py) describe
what a research operator wants to try. They can select a method and actor,
never a successful outcome. Reserve new work through the game clock. Check
both arms of a registered choice on discarded entry states without running
time forward. No answer or receipt on a discarded copy goes into history.
A screened action can still become impossible before the proposed attempt
or fail after starting. Keep each case in the comparison with that status.


Production quotes hold natural supplies at their source until extraction.
The remaining spring is distinct from water available in all sources.
A batch cannot take the water reserved by a collection or an irrigation
job. A claim on the spring cannot be met by a cistern. Rain can remove
the need to irrigate. Drier weather cannot silently increase the draw.
A field job binds its stage as well as its plot. A wholly unavailable
shift or nonexistent agreement has no duration, inputs or displacement.
The failed attempt still appears in the journal.

A request to study is an immediate declaration. A willing teacher starts
the same joint hour as a teaching offer. The pupil's approval applies to
that request at that time. It cannot authorize another teacher or skill.
An order passes through the same reply and scheduling rules. Taking control
during practice preserves the appointment and permits either party to leave.

Checking a resumed or completed shift includes the original tool and plot.
Losing the ability to resume leaves the remaining time unspent and the
workspace free. A contact or delivery requires the recipient again. A
joint meal reserves each ingredient at its own source and follows the
same recipe as private cooking. A cancelled agreement releases active
claims before returning deposits. Someone attending another person's
activity can leave. Only the person organizing it can pause and resume it.

## Consent and daily provisions

Supervision checks the family duty before occupying either person.
Nursing requires need and consent. An instruction about daily meals and
water cannot authorize nursing. A paper request or a delivery must still
fit before its deadline. Ending an agreement interrupts the work and
releases claims at once. An incomplete shift costs effort through the
interruption. It cannot cost the abandoned remainder as well.

Daily settlement accounts for provisions already consumed and authorized
intake at hand. A deliberate meal or drink reserves the portions, personal
jar or supply in the household cistern. An absent resident cannot shelter
under, witness damage to or repair a roof by registered address. The
unattended structure can still suffer weather damage.

## Occupation follows the role

A work partner, a passive participant and a person receiving goods have
different obligations. The scheduler binds a role to the appointment and
records elapsed time for each participant. A joint worker contributes
effort, a patient spends only the time and a recipient attends the last
minute of a local collection. This minute also covers the whole of a
simple handoff. The same interval is required for a handmade item,
provisions, performance of a pledge, help, a gift or a debt payment.
The quote preserves this interval through pauses. Validation reads it
from the bound activity, including when a water carrier already holds
the full quantity. Collection time stays separate.

The recipient of a spontaneous gift can decline. An established right,
an answered request and a household provision instruction have different
sources of consent. Each still requires room in the recipient's schedule.
A person can finish or withdraw after taking control. A death ends only the roles that require the deceased. When a delivery to one person
cannot proceed, release the unspent claims. On a multi-person round a
missed recipient leaves other handoffs intact. Payment for a purchase made
on a recipient's behalf falls due on handover. This describes local
collection. Delivery from a distant store requires distinct carriage.

## Physical addresses

A place in a territory has a name and an address on the path network.
A water source can share a service address. A portable implement follows
its holder. A fixed one has its own site. A production method can require
a particular facility regardless of the worker's employer or trade.
Where several addresses are required at once, material must first be
brought together. The physical checks cannot acquire materials or arrange
a trip. Town membership alone does not establish observation. An active
walker sees neither endpoint. After a failed crossing the walker returns
to the departure site.

## Intending to travel

The departure decision uses observations, including a directory where
one is present. A listed service reveals a destination. It does not
reveal the current balance, the occupants or a distant temporary closure.
The least costly known route takes account of duration, ability, risk and
the expiry of a pass. A willingness decision compares the purpose and the
whole trip with staying. Missing information, lack of access and choosing
to stay have distinct records. A revised sign or a setback can change the
route. A failed risky crossing cannot be retried for a better draw in
the same journey.

Direct and ordered commands and personal journeys all make each crossing
on the ordinary clock. Whole hours on foot count against working time,
including fractions accumulated across walks and pauses. An address does
not reserve goods in advance. A remote collection for other people first
fills a jar. Handover of the water already held occupies the recipient
at the destination. Losing contact or closing the return route leaves
the water with its carrier. Entering an autonomous journey leaves the
next voluntary step to the player.

An intention to seek work or provisions ends in a new decision at the
market. The price and hiring authority may have changed. A refusal or an
empty market can still cost the time spent getting there. An occupied
resident can defer a missed collection until the competing activity is
due. Finishing the appointment, including a combat exchange, wakes another review, subject to actual
availability, authority, time left and current need.

## Work at several locations

An offer at the market can name a method and price. A worker cannot take
the contents of a remote store or secure a future harvest by choosing the
job. Each actual transfer, walk and productive activity is a separate step
on the ordinary clock. A worker choosing among possible shifts considers
the known routes, other demands on time and any dated evidence about a
source. Signs are read when making single walks as well as longer journeys.

An issued order binds a particular load to its worker. The market keeps
title until a real transformation or transfer. The worker takes a jar to a
separate source if needed. A failed start leaves real supplies to return.
Withdrawing terms prevents acceptance of a new shift. An accepted paid
shift can still earn its wage. Work and delivery have separate receipts.
The market cannot sell goods still on the road. A carrier's death separates
the wage claim from property left at the site. Check both balances and
actual possession after every interruption.

The worker can be wrong about recovery between visits. The estimate uses
normal growth since the last observation. Neither distant claims nor hidden
weather-dependent growth update that observation. A person seeking food
or a job can still lack directions, transport, permission or enough time.

## Completion authority

A due task carries the original attempt. The clock releases reservations,
rechecks terms and passes that same task to the resolver under its cause.
A second entry through an economy or social command handler cannot perform
the operation. A response to an appeal uses the reserved quantity, source
and recipient. Giving, offering aid and carrying water still differ in
their physical requirements. A direct transfer of dry goods needs the
handoff alone. A collection from a spring first takes real hauling time.

[Scripted mechanical checks](../tests/operations.py) now submit their
requests to the scheduler and look for that specific receipt. Time spent
asking a question, making a proposal or inspecting accounts may displace
another appointment. Only a distinct decision such as consenting to an
offer is immediate. A speaker intending to retract a report has to know
the same outstanding claim throughout the exchange.

## Pass travel and refusal

A crossing holds one task per traveler. Its start, origin, intended
destination, company and attempt travel together. Reversal binds the
return time to elapsed outward travel and preserves the intended
destination. Only an actual arrival at the destination records performance.
Losing a traveler and retracing a closed road both interrupt the crossing.
People walking between local sites remain in the settlement population.
Travelers crossing the pass are in neither settlement.

A declined request before work starts has two parties and a cause. It
spends no participant time and creates no performance record. Research
records it separately from an unavailable option and from interruption
after an attempt starts. A study screening a proposed trip can establish
permission to begin. It cannot infer success or continued access.

A due activity requires a positive quantity and the recorded actor.
Availability is checked at binding and resumption, then after removing
the activity from the schedule at the instant of delivery. Material,
civic, social and request handlers have disjoint responsibilities. A
handler cannot fall through to a different settlement operation.

## Required stops

The direction of travel and the purpose of travel can differ. One
journey may reach the stall, collect supplies, carry out a method and
deliver it. The first visit can reveal that the work is unavailable.
The journal preserves each activity's own receipt and records a result
for the required stops. Time from intention to disposition includes
pauses. The optional walk home cannot undo completed work. A new
decision at the destination, such as whether to accept an offer, starts
from what is actually there.

The [pass rule](../src/living_world/simulation/passage.py) checks a meal,
load, personal availability, open road and actual entrance. An approach
does not consume the meal. A direct command or a standing instruction can
walk to the crossing, then attempt departure. A party must clear those
checks for every member before anyone leaves. A successful pass crossing
brings a person to the receiving settlement's road entrance. A family
still needs physical access to the promised bed and the host's consent.

### Physical layouts

The library offers a central square and separate districts. The research
command supports `--layout districts`. Neither bypasses a journey. For
example, an arrival by sea can see a sign indicating a way to the market.
A sign at a road junction can indicate a directory, without revealing
the contents of that directory. Residents can spend time walking to
read it and then decide what to do next. Past knowledge can be stale.
A fresh walk or search uses the remaining labor, time, permissions and
information at that point. It cannot borrow tomorrow's hours. An
unaffordable return home after a delivery can leave the carrier at the
market. Some household and official routines still assume proximity.

### Submitting activity

The clock calls a policy with its own start operation. For example, a
teacher can submit practice in response to a pupil's request and a traveler
can submit the next step after arrival. Both face the same checks as a
new command. No scheduling callback goes into a checkpoint or a prompt.

Opening a claim and ending it have different dependencies. The end of a
task needs its accepted terms, elapsed time, disposition and the resources
and people to release. No further deliberation is necessary to cancel.
Only an arrival due now or an actual death can retire the passage record.

If a field holds the last two units of spring water and a kitchen claims a
unit from the whole system with one available in storage, there are zero
free spring measures. Releasing the kitchen claim frees a pooled measure
and leaves the field's two units reserved.
