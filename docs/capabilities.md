# Capability register

Use [the design](../DESIGN.md) for scope and [the roadmap](../ROADMAP.md)
for acceptance order. This register tracks current evidence by capability.
The [baseline](consolidation.md) remains a historical inventory. The
[engineering record](acceptance/consolidation.md) identifies builds and conditions.
The [cross-system review](acceptance/consolidation-review.md) explains the reopened
claims. Code pointers identify where to start reading.

## Reading the evidence

| Code | Level | What would establish it |
| --- | --- | --- |
| S | Structural | Relevant records, authority, ownership and interfaces exist. |
| M | Mechanical | Exercising the operation produces the correct costs and state changes. |
| I | Integrated | Another subsystem actually receives and responds to those changes. |
| B | Behavioral | An individual can discover and choose a course of action independently. |
| L | Longitudinal | The consequence persists and affects later reasoning or action. |
| P | Player-facing | A player can perceive, understand and participate through ordinary play. Identify automation and human assessment separately. |

Required levels apply to the entire claim. Shown levels apply **only to the
scope named in the evidence cell**. They are independent dimensions, never
a percentage. A dash under Shown means no accepted evidence for that claim.
A dash under Open work means its acceptance conditions are satisfied. A
counterexample keeps a claim open even when all its levels have examples.

Keep one or more rows per phase. Split rows where behavior has different
owners or evidence. Update this table when behavior changes. Cite a real
test, browser exercise or recorded review for each demonstrated scope.
Before accepting a phase, close all its gaps and record the revision,
counterexample, transfer case, checks and limitations in the engineering
record. See [delivery checks](development.md) for the review format.

## Current claims

| Phase | Capability and owner | Required | Shown | Evidence and limits | Open work |
| --- | --- | --- | --- | --- | --- |
| 0 | Source and requirement mapping · governance | S | S | [Inventory](acceptance/consolidation-baseline.csv) at a95cab7 and [audit dispositions](consolidation.md) cover the baseline. | — |
| 1 | Matched histories and event counts · research | S M I | S M I | [Measurement tests](../tests/test_measurement.py) verify command matching, split days, residence and transfers in the registered studies. Matched comparisons are needed to establish benefit. | — |
| 1 | Cost and recovery accounting · journal | S M I | S M I | [Budget cases](../tests/test_measurement.py) cover failed, resumed and overrun work with offline controls. | — |
| 2 | Identity, shared entry, recovery and replay · application | S M I P | S M I P | [Library tests](../tests/test_library.py) and [browser restart](../web/library.mjs) cover the common coast history, independent lives and stubbed interruption. | — |
| 3 | Common activity lifecycle · simulation | S M I P | S M I | [Timed work](../tests/test_physical.py) exercises direct, joint and ordered gathering. [Route comparisons](../tests/test_execution.py) repeat survey, debt and teaching with resident and ordered controls and restart before delivery. [Visits](../tests/test_development.py) distinguish invitation, reply and shared time. Speech reserves both participants through the reply. [Filings](../tests/test_filings.py) separate a statement from a judgment and a concession from work under it. Cases include time pressure, stale evidence and interruption. [Voted repairs](../tests/test_communities_authority.py) and [public upkeep](../tests/test_access.py) bind wages, supplies and a worker for crossings, wells and cisterns. [Possession and absence](../tests/test_custody.py) include part loads, death during collection, early return and a closed route. [Collection checks](../tests/test_access.py) compare visible pantry shares with actual holds and distinguish an hour at the stall from a share of a meal on site. The [freight comparisons](../tests/test_freight.py) cover multiple payers, precise travel time, cancellation and replay of a pending order. | The [signing checks](../tests/test_filings.py) include a lapsed authorization and a moved service. [Correspondence](../tests/test_knowledge.py) binds the written address, postage and access to the sorting desk. The [shift controls](../tests/test_livelihoods.py) exercise altered batches, suspended wages and six direct or delayed production histories. [Resource controls](../tests/test_reserves.py) cover unmined ore, drinks, the cistern, irrigation, suspension and an overnight change of season. Recheck [sale, barter, payroll, tools and sites](../tests/test_execution.py) across the remaining interfaces. [Care and travel](../tests/test_communities_authority.py) include group interruption. [Dependent deliveries](../tests/test_dependents.py) bind private portions, bought food and a real packing shift. [Water claims](../tests/test_communities_survival.py) cover partial rounds, occupied supply and exhaustion. |
| 3 | Movement, custody and physical risk · simulation | S M I P | S M I P | [Physical checks](../tests/test_physical.py) cover time, initiative, warnings and capped damage. [Routes](../tests/test_ways.py) cover expiry and reversal of permission. [Conflict controls](../tests/test_execution.py) compare interrupted construction, recovery and a levy turned back in transit. Automated journeys verify separation and reunion, movements, interrupted work, a supplied trial and replay. | Extend reach and occupation across the remaining services and repeat the [browser journeys](../web/communities.mjs) after those changes. |
| 3 | Decision through consequence · research and journal | M I | M I | [Activity receipts](../tests/test_execution.py) match completed survey, repayment and attempted improvement to distinct outcomes. [Measurements](../tests/test_measurement.py) separate a signature, dispatch and later delivery. Five matched branches distinguish a transfer that changes intake from one that leaves intake unchanged. | [Research controls](../tests/test_measurement.py) verify a three-hour purchase and repair, an occupied signer and delayed loss of a delivery opportunity. Review the scope of each receipt and the distinct roles of pupils, teachers and signers against the published history. |
| 4 | Survival, care and relief · households | S M I B P | S M I B | [Care](../tests/test_dependents.py) and [access](../tests/test_access.py) distinguish purchase, delivery, consumption, unavailable carers, displaced work and injury. | Recheck opportunities through the new timing rules and verify remedies in play. Carry unresolved incomes into 11 and losses into 19. |
| 5 | Perception, messages and belief · knowledge | S M I B P | S M I | [Knowledge checks](../tests/test_knowledge.py) exercise delayed notices, intercepted mail and disputed accounts. [Reunion](../tests/test_execution.py) requires shared location for speech and handoff. | Reconcile location, witnesses, projection and action. Show decisions diverging because different people learned different things. |
| 5 | Recall and personal history · knowledge | S M I B L P | S M I B L | [Branch comparison](../tests/test_knowledge.py) links broken promises to later private review and requests for explanation. | Test autobiographical interpretation, forgetting, mistaken recall, correction and a return visit. |
| 6 | Continuing aims · development | S M I B L P | S M I B L | [Two applicants](../tests/test_staffing.py) with different experience make different work choices after appointment. [Personal histories](../tests/test_development.py) follow the entire day-28 cohort of learning aims through seasonal checkpoints, including receipts for experiments as well as shifts. This establishes persistence and recorded outcomes. | Derive broader opportunities from discoverable capabilities. Separate voluntary change from assignment. |
| 6 | Contentment and reconsideration · development | B L P | — | [Review](acceptance/consolidation-review.md) distinguishes the default quiet outcome from a preference. | Test choosing continuity with a real alternative, missing an option, inability to act and freely changing course. |
| 7 | Interpreting unfamiliar intent · application and simulation | S M I P | S M | [Method tests](../tests/test_making.py) use bounded processes and a stubbed local proposal. | Validate novel compositions, new reusable definitions, ambiguity and transfer to other purposes and actors. |
| 7 | Making, access and consequences · simulation | S M I P | S M I | [Objects](../tests/test_making.py) transfer custody and protect stores. [Repairs](../tests/test_ways.py) reopen lodging. | Generalize physical properties, permissions and consequences beyond named places and products. Verify through play. |
| 8 | Reciprocal obligations · agreements | S M I B L P | S M | [Pledges](../tests/test_communities_social.py) and [undertakings](../tests/test_undertakings.py) exercise specific crops, pooled output, location-bound collection and partial handoffs. They include direct fixtures. | Trace independent acceptance, wrong work, partial delivery, dispute, interruption and actual reciprocal instruction. |
| 9 | Conversation and relationships · social life | S M I B L P | S M | [Social records](../src/living_world/domain/ties.py) and [social tests](../tests/test_communities_social.py) cover a subset of ties and offers. | Compare friendly, hostile and indifferent histories through later decisions. |
| 10 | Undertakings and skill · production | S M I B P | S M | [Production](../src/living_world/simulation/production.py) and [shift checks](../tests/test_livelihoods.py) cover batches and paid work. | Verify instruction, attribution, delivery, the hull and the specialist comparison. |
| 11 | Enterprise and labor · trade | S M I B L P | S M I | [Livelihoods](../tests/test_livelihoods.py) cover some worker choices, payroll and employer costs. | Trace demand through contract, delivery and decisions. Exercise the boatmaker contrasts and transfer to other trades. |
| 12 | Recreation, culture and invention · personal development | S M I B L P | — | Earlier experiments are [references](consolidation.md). | Show varied noncommercial lives, learning, loss, rediscovery and an interest changing later choices. |
| 13 | Organizations and delegated power · authority | S M I B L P | S M | [Authority tests](../tests/test_communities_authority.py) exercise selected mandates and votes. [Recruitment](../tests/test_staffing.py) requires funding, a vacancy and a separate signature under current terms. | The [title controls](../tests/test_filings.py) transfer restitution and concessions to a second parcel and occupation. Generalize rights outside the starting offices. Trace legitimate succession, testimony, dissent and reform. |
| 14 | Conflict, law and recovery · physical and civic rules | S M I B L P | S M | [Physical tests](../tests/test_physical.py) cover individual confrontations and custody boundaries. | Establish logistics, professional adaptation, contested accusations and nonviolent remedies. |
| 15 | Generational continuity · kinship | S M I B L P | S M | [Kinship cases](../tests/test_communities_kin.py) exercise specific family and estate changes. | Follow three generations of independent lives through continuity and loss. |
| 16 | Private attention and judgment · inference | S M I B P | S M | [Recovery](../tests/test_library.py) uses stubs. Policy and historical scores cannot certify new models. | Test attention, missed decisions, real local reasoning, order changes, dialogue and privacy under the design protocol. |
| 17 | Living in a campaign · application and browser | S M I B L P | S M I P | [Automated entry](../web/library.mjs) and [scripted journeys](../web/communities.mjs) cover selected controls. | Bring creation, prose, Direction and distinct careers to this world. Demonstrate the winter return and assess human play separately. |
| 18 | Setting independence · settings | S M I B P | S | [Coast](../src/living_world/settings/coast.py) provides one reference region. | Validate all authored settings and a new generated world through the same rules. |
| 19 | Continuity, E4 and expansion · research | S M I B L P | — | [Earlier panels](acceptance/adaptation.md) remain historical. | Keep E4 open. Complete the design studies, loss and remedy reviews, local reliability, human play, privacy and replay checks before any scale decision. |
