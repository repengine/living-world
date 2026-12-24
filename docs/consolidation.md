# Consolidation baseline and audit map

The [live register](capabilities.md) tracks current evidence. The [design](../DESIGN.md)
and [roadmap](../ROADMAP.md) supersede the work sequences in the [first release](../FIRST_PLAYABLE.md),
[A](../SOCIETIES.md), [B](../REALITY.md), [C](../LIVING_SOCIETY.md), [D](../AUTONOMOUS_LIFE.md),
[E](../COMMUNITIES.md) and its [adaptation study](../ADAPTATION.md).

The [module inventory](acceptance/consolidation-baseline.csv) is a snapshot
of all 148 Python files at a95cab7. Import relationships include local
imports and tests reachable through other modules. They identify places to
review, not proof a specific branch ran. Empty test cells deserve inspection.
"Extract" means move the usable E behavior under one owner. "Merge" means
bring campaign behavior to that same owner. "Reference" means keep the
A–D behavior described below when retiring those executables. Revise tools
for the common application, and retest meaningful scenarios through it.
Historical trials and their evidence remain at the recorded revisions.

The five design inputs are the original Living World (plan 8), Agentic
World (3 and 5), second pass (1 and 7), Living Society (4 and 6) and
Autonomous Life (2). The regional baseline comes from [E](../COMMUNITIES.md).
Repeated documents are identical. The first column below names the target
owner in the inventory. Status describes the baseline.

| Owner | Keep and integrate | Replace or expand | Evidence required |
|---|---|---|---|
| World | E people, households, settlements, assets, environment and accounts. A population controls and D capabilities | Partial. Remove hard-coded identities, occupations and universal setting assumptions | Trace a protagonist and a bystander through the same clock, work, authority and aging |
| History | E Ledger and B/C sparse reconstruction, campaign Store bookmarks, immutable branches, receipts and recovery | Defective. Prevent supersession, partial forks, stale writes and invalid entry | Fork separately as resident and visitor, reload interrupted winter offline |
| Application | Campaign prose, scene, notebook, history, gallery and Direction. E historical picker, watches, orders and control | Partial. Retire alternative player clocks, UIs and rule dispatch | Independent browser branches, voluntary choices, ignorance of private evidence, accessible mobile use |
| Execution | Seeded stakes, B delayed tasks and precedents, D activities, E clock | Defective. Replace A5–6 immediate facts, lexical duration and generic success with validated effects | Compare a direct, scheduled, interrupted and joint task. Cross a bridge or encounter a real obstruction |
| Knowledge | B2–7 private perception and messages, D records, C memory forms, E observations | Defective. Remove C5–7 repeated outcomes. Distinguish recollection, contradiction and reported history | Absent owner, intercepted letter, travel after work, rediscovery and delayed unprompted recall |
| Agency | B independent routine review, C10 concurrent objectives, D needs, E personal options | Partial. Replace exhausted pursuits and central labor selection. Detect opportunities beyond shortage | Quiet pursuits, alternatives considered and divergent careers without scripting decisions |
| Relationships | B requests and delegation, C contact, D appointments, E pledges and projects | Defective. Reopen B12 and C10–11. Add reciprocal performance, disagreement and real participation | Kit's extra shift, refused borrowing, conflicting terms, friendship and a remembered slight |
| Work | C material exchange, D instruction and experimentation, E inputs, labor and equipment | Partial. Reopen C2–4 capacity, work in progress, skill growth, teaching and ownership | One slip, one hull, several contributors and a known buyer. Compare an absent blacksmith |
| Households | E food, water, care, kinship, relief and succession. B seasonal work and lodging | Defective. Personal access, guardian response, migration and transmission of knowledge | First missed portion, alternative host, leaking inn, three generations of inheritance and loss |
| Trade | E ledger, quote, freight, C commissions, D finances | Partial. Separate demand from procurement, restore finite mandates, ownership, employment and insolvency | Follow one order from public notice to actual consumption and competing uses of labor |
| Authority | B authorized recruitment, D justice, E claims, public works, custody and conflict | Defective. Bind powers to people, incidents and terms. Remove office by self-appointment | Legitimate rejection, disputed succession, corruption trial, wound, surrender and disability |
| Intelligence | E loopback decisions, D local inference, A cost controls, campaign provider isolation | Partial. D19 and E4 remain open. No subscription simulation or automatic fallback | Blind preferences, changed evidence, new dialogue, interruption, measured local reliability |
| Creation | Campaign premise, interview, approval, frontier, secrets, Veyra and Far Lantern | Partial. Share the physical and social rules across authored and custom settings | Keep an ignored mystery true, honor restricted station access, continue an ordinary career |
| Research | A inspector, B/C/D reconstruction, E controls and intervention studies | Defective. Replace proxy measures. Exclude private records from play | Recompute counts from events, reproduce controls offline, record costs and negative results |
| Governance and regression | Historical release checks, architecture, tests and reports | Expand script and behavioral tests. Retire exact obsolete wire formats when behavior is covered | CI plus matched actions, player understanding, persistent consequences and independent histories |

## Audit obligations

Numbers refer to [reproducible findings](acceptance/v4-python-audit.md).
Each belongs to the earliest phase that can address it. Preserve the
[original probes](acceptance/v4-python-probes.md) with the original revision.
The [engineering record](acceptance/consolidation.md) tracks work and limits.

| Phase | Findings | Additional parallel review obligations |
|---|---|---|
| 1 | 01, 02, 03, 04, 05 | A blocked attempt can be a direct causal child. Distinguish action from outcome |
| 2 | 23, 29, 30 | Exact replay can preserve an incorrect result |
| 3 | 14, 16, 17, 18, 20, 25, 26 | Reserve time throughout cooperation. No custody by display label |
| 4 | 06, 07, 08, 15 | Independent work decisions need timely evidence of hardship |
| 5 | 12 | One experience per event. Reconstruct what a specific person knew |
| 6 | — | Goal stage needs evidence. Contentment, reconsideration and multiple interests must coexist |
| 7 | 27 | Validate unfamiliar uses, methods and real property changes |
| 8 | 24, 28 | Attendance, unrelated work and an acknowledgment alone cannot perform a contract |
| 9 | 19, 21 | No automatic political influence through repeated insults |
| 10 | 22 | Capacity, completed materials, payer, beneficiary, contributor and product must agree |
| 11 | 09, 10 | Personal exchange, competing businesses and authorization precede labor |
| 12 | — | Retain leisure, skill transfer, invention, loss and rediscovery |
| 13 | 11, 13 | Require actual recruitment, authority and incident-specific hearings |

C16–19 need new behavioral evidence. C17's passive decisions demonstrate
technical endurance. The earlier C18 player test started a new world and
permitted unchanged outcomes. B15 and C20–21 remain historical trials and
spending reviews. D27 stays closed. Neither the original release nor any
prior model history qualifies a new build for expansion.

## The boatmaker, the tailor and the winter away

Follow demand, a constrained workshop and a tailor who might learn sailmaking.
Who knows of the order, whom do they approach, what do they offer, what work
does it displace and what reaches the customer? Compare satisfied employment,
a rejected offer, dissatisfaction, another trade, competition, partnership
and a failed enterprise. Trace ownership separately from management through a
buyout or a childless owner's death. An actual disposition, law or agreement
must justify succession. Keep these as controlled opportunities, never as
required story beats.

Compare timely help, other help, absence and a missed chance. Meet the same
people after a winter and a year. The conversation should depend on genuine
shared experiences and what reached them since. Include a quiet control.
A distinctive line, a new event number or a higher trust counter alone is
insufficient. Measure implementation, execution, cross-system consequences,
individual initiative, persistence and player understanding separately.
