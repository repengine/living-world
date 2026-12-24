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

In Phases 4–19 the code before each name identifies one design capability.
Collect evidence across all its roadmap items. Record a narrower demonstration
with its limits, keeping the row open for the remaining work. One history can
support several rows if it actually demonstrates each claim.

## Current claims

| Phase | Capability and owner | Required | Shown | Evidence and limits | Open work |
| --- | --- | --- | --- | --- | --- |
| 0 | Source and requirement mapping · governance | S | S | [Inventory](acceptance/consolidation-baseline.csv) at a95cab7 and [audit dispositions](consolidation.md) cover the baseline. | — |
| 1 | Matched histories and event counts · research | S M I | S M I | [Measurement tests](../tests/test_measurement.py) verify command matching, split days, residence and transfers in the registered studies. Matched comparisons are needed to establish benefit. | — |
| 1 | Cost and recovery accounting · journal | S M I | S M I | [Budget cases](../tests/test_measurement.py) cover failed, resumed and overrun work with offline controls. | — |
| 2 | Identity, shared entry, recovery and replay · application | S M I P | S M I P | [Library tests](../tests/test_library.py) and [browser restart](../web/library.mjs) cover the common coast history, independent lives and stubbed interruption. | — |
| 3 | Ownership and route agreement · runtime and studies | S M I | S M I | [Route comparisons](../tests/test_convergence.py) cover pending and refused transfers, travel, departure, population and handoff time without expected failures. [Boundary checks](../tests/test_ownership.py) verify the [reference inventory](ownership.md), owner definitions, callers and selected writes. [Transport tests](../tests/test_answers.py) use a stand-in and preserve the request, seed and identity. [Campaign tests](../tests/test_play.py) compare the older adapter with the common draws. | Keep strict compliance green. Review the remaining cycles and overlapping records. |
| 3 | Common activity lifecycle · simulation | S M I P | S M I | [Unbound attempts](../tests/test_convergence.py) cannot complete gifts, shifts or trades. [Changing the handoff interval](../tests/test_convergence.py) changes quotes, recipient occupancy and validation together. [Interrupted requests](../tests/test_participation.py) preserve actual time spent. [Timed work](../tests/test_physical.py) exercises direct, joint and ordered gathering. [Route comparisons](../tests/test_execution.py) repeat survey, debt and teaching with resident and ordered controls and restart before delivery. [Visits](../tests/test_development.py) distinguish invitation, reply and shared time. Speech reserves both participants through the reply. [Filings](../tests/test_filings.py) separate a statement from a judgment and a concession from work under it. Cases include time pressure, stale evidence and interruption. [Voted repairs](../tests/test_communities_authority.py) and [public upkeep](../tests/test_access.py) bind wages, supplies and a worker for crossings, wells and cisterns. [Possession and absence](../tests/test_custody.py) include part loads, death during collection, early return and a closed route. [Collection checks](../tests/test_access.py) compare visible pantry shares with actual holds and distinguish an hour at the stall from a share of a meal on site. The [freight comparisons](../tests/test_freight.py) cover multiple payers, precise travel time, cancellation and replay of a pending order. | The [signing checks](../tests/test_filings.py) include a lapsed authorization and a moved service. [Correspondence](../tests/test_knowledge.py) binds the written address, postage and access to the sorting desk. The [suspension comparisons](../tests/test_undertakings.py) include title loss, a change of site, two owners of ingredients, the last hour of labor and a death before eating. The [shift controls](../tests/test_livelihoods.py) exercise altered batches, suspended wages and six direct or delayed production histories. [Resource controls](../tests/test_reserves.py) cover unmined ore, drinks, the cistern, irrigation, suspension and an overnight change of season. [Lesson controls](../tests/test_instruction.py) compare roles, withdrawal during practice and a refused standing request. Compare [sale, barter, payroll, tools and sites](../tests/test_execution.py) with redistributed workplaces. The [participation comparisons](../tests/test_participation.py) cover identical goods offered as gifts, aid and parental support, active and passive attendance, a missed delivery, taking control during handover, death and competing recipients. Verify delivery between sites as part of the movement review. [Care and travel](../tests/test_communities_authority.py) include group interruption. [Dependent deliveries](../tests/test_dependents.py) bind private portions, bought food and a real packing shift. [Water claims](../tests/test_communities_survival.py) cover partial rounds, occupied supply and exhaustion. |
| 3 | Movement, custody and physical risk · simulation | S M I P | S M I P | [Physical checks](../tests/test_physical.py) cover time, initiative, warnings and capped damage. [Routes](../tests/test_ways.py) cover expiry and reversal of permission. [Place checks](../tests/test_geography.py) move fixed equipment, raw sources and a workplace and compare contact while walking. [Conflict controls](../tests/test_execution.py) compare interrupted construction, recovery and a levy turned back in transit. [Competing reviews](../tests/test_communities_power.py) allow combat to resolve before deferred choices. Automated journeys verify separation and reunion, movements, interrupted work, a supplied trial and replay. [Independent journeys](../tests/test_journeys.py) cover personal paths, fetching and shopping. [Carriage](../tests/test_carriage.py) follows unentered workers, direct and ordered trips, a competing claim on transport, unreachable goods, cancellation and inheritance. A visit to a depleted site changes the choices considered the next day. | Extend reach and occupation across the remaining services and repeat the [browser journeys](../web/communities.mjs) after those changes. |
| 3 | Decision through consequence · research and journal | M I | M I | [Activity receipts](../tests/test_execution.py) match completed survey, repayment and attempted improvement to distinct outcomes. [Measurements](../tests/test_measurement.py) separate a signature, dispatch and later delivery. The [frame comparisons](../tests/test_frames.py) distinguish an intact final state from a damaged source and a missing intermediate revision. [Shortage checks](../tests/test_access.py) compare prior consumption, the actual requirement and a market never reached. Five matched branches distinguish a transfer that changes intake from one that leaves intake unchanged. | [Research controls](../tests/test_measurement.py) verify a three-hour purchase and repair, an occupied signer and delayed loss of a delivery opportunity. Verify that a completed approach cannot count as the purpose of a journey. Review the scope of each receipt and the distinct roles of pupils, teachers and signers against the published history. |
| 4 | `4A` Needs and exposure · survival | S M I P | S M I | [Survival](../tests/test_communities_survival.py) separates missed intake and harm. | Verify recovery and warnings under overlapping shortages. |
| 4 | `4B` Household access · households | S M I B P | S M I | [Access](../tests/test_access.py) and [holds](../tests/test_reserves.py) cover shares and reserved meals. | Compare entitlement, refusal and contested use after a move. |
| 4 | `4C` Provisioning · production | S M I B P | S M I | [Freight](../tests/test_freight.py) and [shopping](../tests/test_access.py) track orders and collection. | Trace production, delay, spoilage and intake through a failed harvest. |
| 4 | `4D` Dependent care · households | S M I B P | S M I B | [Care](../tests/test_dependents.py) covers purpose, guardian choices, actual portions and displaced work. | Recheck all feasible alternatives under the common clock and in play. |
| 4 | `4E` Helpers and shelter · households | S M I B P | S M I | [Access](../tests/test_access.py) and [inn repairs](../tests/test_ways.py) cover capacity and damage. | Verify changing hosts, refusal and timely intervention. Carry income questions into 11 and loss review into 19. |
| 5 | `5A` Observation and channels · knowledge | S M I B P | S M I | [Knowledge](../tests/test_knowledge.py) and [reunion](../tests/test_execution.py) cover selected channels and separation. | Reconcile perception, reach and delayed delivery across interactions. |
| 5 | `5B` Claims and beliefs · knowledge | S M I B L P | S M I | [Conflicting accounts](../tests/test_knowledge.py) retain sources. | Trace uncertainty, deception and correction into independent action. |
| 5 | `5C` Memory and retrieval · knowledge | S M I B L P | S M I B L | [Recall](../tests/test_knowledge.py) links a remembered broken promise to later review. | Demonstrate all four forms and retrieval across changed situations. |
| 5 | `5D` Identity and return · people | S M I B L P | — | Awaiting a return visit grounded in personal interpretation. | Check forgotten detail, error, correction and a change of plan through play. |
| 6 | `6A` Motives and expectations · development | S M I B L P | S M I | [Personal histories](../tests/test_development.py) show experience changing priorities. | Distinguish learned expectations, need, attachment and durable preference. |
| 6 | `6B` Opportunity discovery · cognition | S M I B L P | S M I | [Recruitment](../tests/test_staffing.py) compares two applicants with different experience. | Show discovery beyond assigned careers and predetermined choices. |
| 6 | `6C` Continuing intentions · development | S M I B L P | S M I B L | [Learning cohort](../tests/test_development.py) follows day-28 aims through seasonal checks. | Explain persistence, revision and abandonment under changed evidence. |
| 6 | `6D` Contentment and choice · deliberation | B L P | — | [Earlier review](acceptance/consolidation-review.md) separated default quiet from preference. | Compare voluntary continuity, inability, ignorance and a deliberate change. |
| 6 | `6E` Consequences and reconsideration · development | S M I B L P | S M I | [Pay and practice](../tests/test_development.py) connect recorded outcomes to subsequent choices. | Trace competing commitments and remembered reasons through ordinary play. |
| 7 | `7A` Intent and clarification · interpretation | S M I P | S M | [Method tests](../tests/test_making.py) use bounded processes and a local stub. | Verify ambiguity, context and expressive actions in ordinary language. |
| 7 | `7B` Planning and composition · simulation | S M I P | S M I | [Movement and repair](../tests/test_ways.py) cover selected combinations. | Compose unfamiliar physical and social attempts from capabilities. |
| 7 | `7C` Method extensions · interpretation | S M I P | S M | [Method records](../tests/test_making.py) exercise reuse within existing processes. | Validate novel definitions, safe rejection, versioning and reuse. |
| 7 | `7D` Execution and ownership · simulation | S M I P | S M I | [Objects](../tests/test_making.py) transfer custody and protect stores. | Check permissions, changed access and persistent effects outside the fixtures. |
| 7 | `7E` Transfer and discovery · opportunities | M I B L P | — | Independent downstream discovery remains open. | Demonstrate another actor recognizing a use and choosing a response. |
| 8 | `8A` Terms and authority · agreements | S M I B P | S M | [Pledges](../tests/test_communities_social.py) cover specific offers. | Generalize terms and independent consent across people and organizations. |
| 8 | `8B` Negotiation and revision · agreements | S M I B L P | — | Awaiting negotiation across changed terms. | Trace counteroffers, withdrawal and separately accepted revisions. |
| 8 | `8C` Appointments and performance · execution | S M I B L P | S M I | [Undertakings](../tests/test_undertakings.py) cover crops, pooled output, collection and partial transfer. Some use direct fixtures. | Bind deadlines, evidence and dependencies to actual work. |
| 8 | `8D` Reciprocity and dispute · agreements | S M I B L P | S M | [Instruction](../tests/test_instruction.py) checks attended teaching and withdrawal. | Demonstrate assessment, reciprocal performance, breach and dispute. |
| 8 | `8E` Personal obligations · relationships | S M I B L P | S M I | [Recall](../tests/test_knowledge.py) covers a broken promise. | Establish independent follow-up on an old obligation, including uncertain promises. |
| 9 | `9A` Asymmetric relationships · relationships | S M I B L P | S M | [Social tests](../tests/test_communities_social.py) cover some [distinct bonds](../src/living_world/domain/ties.py). | Trace independent assessments and conflicting feelings over time. |
| 9 | `9B` Meaning in conversation · interpretation | S M I B P | S M I | [Speech](../tests/test_execution.py) separates contact from gains in trust. | Verify contextual meaning, refusal and binding to the correct decision. |
| 9 | `9C` Voluntary contact · social life | S M I B L P | S M I | [Visits](../tests/test_development.py) distinguish invitation, reply and attendance. | Demonstrate self-initiated contact with competing obligations. |
| 9 | `9D` Family and change · relationships | S M I B L P | S M | [Family](../tests/test_communities_kin.py) exercises selected transitions. | Demonstrate formation, estrangement, grief and independent responses. |
| 9 | `9E` Social consequences · decisions | S M I B L P | S M I | [Shared history](../tests/test_communities_social.py) affects selected assistance. | Compare later conduct in matched friendly, neutral and hostile histories. |
| 10 | `10A` Undertakings and ownership · production | S M I B P | S M I | [Joint stores](../tests/test_undertakings.py) track actual deposits and returns. | Establish ownership of unfinished work, commission terms and delivery. |
| 10 | `10B` Methods and capacity · production | S M I B P | S M I | [Batches](../tests/test_livelihoods.py) and [natural stock](../tests/test_reserves.py) exercise inputs and competition in [production](../src/living_world/simulation/production.py). | Trace substitution, tool failure and quality across undertakings. |
| 10 | `10C` Contributions · execution | S M I B P | S M | [Contributions](../tests/test_undertakings.py) cover specific shared tasks. | Attribute dependent stages, wasted labor and legitimate shares. |
| 10 | `10D` Teaching and skill · people | S M I B L P | S M I | [Lessons](../tests/test_instruction.py) cover requests, elapsed practice and withdrawal. | Demonstrate feedback, transferable proficiency and later independent work. |
| 10 | `10E` Interdependent supply · economy | S M I B L P | — | Awaiting matched specialist histories. | Trace downstream material and business effects with and without substitutes. |
| 11 | `11A` Demand and initiative · enterprise | S M I B L P | — | Awaiting independent recognition of a business opportunity. | Trace observed demand into a decision to expand, adapt or decline. |
| 11 | `11B` Employment and choice · livelihoods | S M I B L P | S M I | [Shifts](../tests/test_livelihoods.py) and [applications](../tests/test_staffing.py) cover worker choices, appointments and payroll. | Replace central assignment and demonstrate bargaining, treatment and exit. |
| 11 | `11C` Markets and procurement · trade | S M I B L P | S M I | [Freight](../tests/test_freight.py) covers competition, cancellation and transit. | Trace prices, supply, authority, demand and actual receipt. |
| 11 | `11D` Ownership and finance · economy | S M I B L P | S M | [Repayment](../tests/test_execution.py) covers individual credit. | Demonstrate investment, cooperative shares, liability and insolvency. |
| 11 | `11E` Enterprise continuity · enterprise | S M I B L P | — | [Boatmaker requirements](../DESIGN.md) define the full contrasts. | Follow delivery, choices, failure, succession and transfer to another business. |
| 12 | `12A` Leisure and interests · personal development | S M I B L P | — | Earlier [experiments](consolidation.md) are historical. | Trace a sustained interest and its opportunity costs. |
| 12 | `12B` Culture and gatherings · social life | S M I B L P | — | Awaiting shared participation. | Follow participation, absence and later social choices. |
| 12 | `12C` Artistic work · production | S M I B P | — | Awaiting creation and reception. | Verify access to a work and independent appreciation. |
| 12 | `12D` Learning and invention · knowledge | S M I B L P | — | Awaiting transfer to unfamiliar work. | Contrast observation, instruction, failed experiments and discovery. |
| 12 | `12E` Transmission and loss · knowledge | S M I B L P | — | Awaiting a history of a craft. | Show actual loss, partial transmission and rediscovery. |
| 13 | `13A` Membership and property · organizations | S M I B L P | S M | [Concessions](../tests/test_filings.py) exercise selected property rights on different parcels. | Apply the same model to groups with different membership and ownership. |
| 13 | `13B` Delegation and appointments · authority | S M I B P | S M | [Recruitment](../tests/test_staffing.py) checks funding, vacancy and a separate signature under current terms. | Verify disputed appointments, revoked authority and an absent official. |
| 13 | `13C` Collective decisions · government | S M I B P | S M | [Authority](../tests/test_communities_authority.py) covers selected mandates and votes. | Exercise objection, failed proposals and authorized work. |
| 13 | `13D` Dissent and accountability · government | S M I B L P | — | Awaiting a contested history. | Trace diversion, organizing, investigation and reform. |
| 13 | `13E` Institutional continuity · organizations | S M I B L P | — | Awaiting a transfer of office. | Verify succession, records and surviving duties. |
| 14 | `14A` Conflict and alternatives · conflict | S M I B P | — | Awaiting a history with real alternatives. | Compare negotiation, escape, intimidation and voluntary surrender. |
| 14 | `14B` Physical encounters · mechanics | S M I B P | S M | [Confrontations](../tests/test_physical.py) exercise individual physical limits. | Trace equipment, aid, stakes and the aftermath of a duel. |
| 14 | `14C` Injury and recovery · physical | S M I B L P | — | Awaiting sustained impairment and care. | Demonstrate changes to work, treatment and recovery. |
| 14 | `14D` Justice and custody · government | S M I B L P | S M | [Custody](../tests/test_physical.py) covers specific timing boundaries. | Follow a false accusation through conflicting accounts, legal process and release. |
| 14 | `14E` Organized force · conflict | S M I B L P | — | Awaiting an organized action. | Test leadership, supply disruption and consequences for others. |
| 15 | `15A` Upbringing and independence · generations | S M I B L P | — | Awaiting a developmental history. | Trace care, learning, independence and aging. |
| 15 | `15B` Household change · kinship | S M I B L P | S M | [Kinship](../tests/test_communities_kin.py) covers selected family changes. | Trace separation, migration and dependent care. |
| 15 | `15C` Estates and claims · inheritance | S M I B L P | S M | [Estates](../tests/test_communities_kin.py) cover specific transfers. | Verify disputed claims, debts and actual control of property. |
| 15 | `15D` Business and institutional succession · organizations | S M I B L P | — | Awaiting independent succession decisions. | Compare continuity, division, changed purpose and loss. |
| 15 | `15E` Personal continuity · generations | S M I B L P | — | Awaiting a three-generation comparison. | Verify successor perspective and uneven transmission. |
| 16 | `16A` Attention and consideration · deliberation | S M I B P | — | Awaiting decisions selected before outcomes. | Trace escalation, missed opportunities and direct versus offscreen reasoning. |
| 16 | `16B` Context and privacy · inference | S M I P | — | Awaiting isolated role comparisons. | Test evidence boundaries and player interaction with real local contexts. |
| 16 | `16C` Job integrity and costs · inference | S M I | S M | [Recovery](../tests/test_library.py) uses stubs. | Verify real retries, failures, costs, resumption and offline replay by role. |
| 16 | `16D` Choice quality · research | S M I B | — | Historical scores apply to earlier builds. | Run the frozen evidence and order comparisons, including invalid first replies. |
| 16 | `16E` Conversation and refusal · deliberation | S M I B P | — | Awaiting local dialogue review. | Verify two-exchange consistency, independent disagreement and privacy. |
| 17 | `17A` Creation and approval · campaigns | S M I P | — | Earlier campaign procedures are [references](consolidation.md). | Connect resumable generation, review and approval to the shared world. |
| 17 | `17B` Entry and control · application | S M I P | S M I P | [Library automation](../web/library.mjs) covers selected entry and restart paths. | Exercise resident, newcomer and successor perspectives across real commitments. |
| 17 | `17C` Free expression and Direction · commands | S M I B P | — | Awaiting unified interpretation in play. | Exercise all five modes, authority and branch boundaries through ordinary language. |
| 17 | `17D` Time and intervention · simulation and browser | S M I B P | S M I P | [Scripted journeys](../web/communities.mjs) exercise selected controls. | Verify warnings, interruption and delegation while a response remains feasible. |
| 17 | `17E` Scenes and private knowledge · projections | S M I P | — | Awaiting ordinary player review. | Verify grounded prose, accessible controls, notebook and private boundaries. |
| 17 | `17F` Lives and winter return · campaigns | S M I B L P | — | Awaiting lived comparisons. | Establish divergent careers, independent history and a return conversation. Distinguish human assessment. |
| 18 | `18A` Setting definitions · settings | S M I P | S | [Coast](../src/living_world/settings/coast.py) supplies one reference region. | Move remaining assumptions into data and validate cross-setting constraints. |
| 18 | `18B` Methods and powers · simulation | S M I B P | — | Awaiting cross-setting execution. | Demonstrate real costs, limits and countermeasures. |
| 18 | `18C` Generated worlds and frontiers · generation | S M I P | — | Awaiting validated generation. | Verify review, resumption, consistent expansion and rejection of contradictions. |
| 18 | `18D` Reference societies · settings | S M I B P | — | Awaiting four comparable histories. | Demonstrate equivalent underlying rules in all three authored settings and a new generated world. |
| 19 | `19A` Fidelity and performance · simulation | S M I B L | — | Earlier [panels](acceptance/adaptation.md) remain historical. | Establish continuity, resource bounds and exact recovery at the supported scale. |
| 19 | `19B` Development histories · research | S M I B L | — | Awaiting validated mechanisms and measures. | Complete the staged comparisons, distributions and individual reconstructions. |
| 19 | `19C` Participation · research and browser | S M I B L P | — | Awaiting prospective intervention selection. | Compare genuine openings and two sustained journeys with separate human assessment. |
| 19 | `19D` Confirmation · research | S M I B L | — | Proposed seeds await [register verification](acceptance/adaptation.md). | Freeze the build and protocol, preserve independence and account for every result. |
| 19 | `19E` Losses and remedies · research | S M I B L P | — | E4 remains open. | Investigate every qualifying loss, feasible intervention, failure and displaced cost. |
| 19 | `19F` Expansion · simulation | S M I B L P | — | Awaiting a scale decision. | Resolve blockers before larger populations and recheck individual agency at each scale. |
