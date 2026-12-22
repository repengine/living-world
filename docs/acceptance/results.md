# V4 verification record

The current build is a playable development version on `v4/living-world`. Phases 0 through 19 have passed acceptance. Live Claude Code testing is TBD by request. Later features are available for testing. The [release scenarios](campaigns.md) still require live play.

## Reproducible evidence

Run `make setup` from v4, install Chromium as described in [development](../development.md), then run `make ci`. A clean run exercises the following paths.

| Area | Evidence |
|---|---|
| Installation | Locked Python and npm installation, project boundary checks, Ruff, strict mypy, TypeScript and production web build |
| Rules and state | Die bands and streams, daily versus month-long simulation, travel and custody, time interrupts, promises and evidence, conflict, contracts, landfall, death and independent succession |
| Browser | Chromium at 1280 × 880 in Veyra and 390 × 844 in Far Lantern. Preview, conversation, keyboard input, shift, journal, branch, mechanics, calendar and return |
| Recovery | Simulated transport interruption during a winter, a pause as a response arrives, a failed SQLite publication, stale writers, changed checksums, missing answers and retries from an already rolled result |
| Campaigns | 100 scripted turns apiece for apprenticeship, inquiry, conflict and a custom greenhouse world, plus 50 on the station. Every timeline replays offline. The custom run uses recorded Architect output |
| Long time | Advance a Veyra character ten years with local decisions. Check aging, completed institutional projects and day count |

## Live observations

The live experiments used disposable directories and the local Codex subscription. No personal timelines are tracked. These are short trials taken during development. The repeatable suite above runs against the current tree.

- Veyra, Codex at low effort, opening and two dialogue turns. The first attempt repeated a greeting. With the revised conversation context, Iria distinguished hearsay from knowledge when asked about the fleet and answered a follow-up. Replayed through revision 2.
- Far Lantern, Codex, paused and resumed a day with six residents and two institutions, then tried a free-form observation and replayed. An overstrict prose review exposed the need for a specific revision request. Rejection now allows one corrected draft before the visible events are used.
- Quick custom premise, Codex. Generated the Glass Chain, approved its preview, tried free-form play and replayed offline. The checked-in fixture contains generated setting material for automated tests.
- Guided custom setup, Chromium and Codex Architect at low effort. Entered a modern setting with a missing film reel, approved Summer in Alder Pass, entered the Rialto Projection Booth and replayed through revision 1. The public culture panel was added after this trial.
- A separate startup check served the application and API on loopback port 8643 with disposable storage.

## Remaining acceptance work

- Claude Code reported no authenticated account. Its protocol, authentication failure paths and retry behavior have automated coverage, and its live test remains deferred.
- The 450-turn runs use scripted commands. Long live prose campaigns and review of political agency remain open. The deterministic suite cannot judge the quality of a novel-length story.
- Residents and factions currently choose among bounded actions. Household changes, wars, contracts and personal projects have a limited set of outcomes. Expansion adds a connected site at a time. Generated data has structural and explicit disclosure checks. Subtle lore conflicts still require reading.
- Long operations persist individual model answers and resolved turns. Resumption reconstructs unfinished time advances from those answers. The game keeps a full compressed snapshot per revision. Large live saves and recovery across future schema changes require additional testing.
- Art consists of authored illustrations and browser-local attachments. Pacing mostly guides prose. The application has no built-in image generation.

## Recovery and return visit

Veyra, branch `winter`, seed 173, Codex gpt-6.2-sol at low effort for Narrator and Faction. Paused during the 90-day command after five saved answers. Three calls finished in flight. A fresh process resumed with eight saved responses and published one turn containing 49 responses at day 371. Offline replay verified all six revisions. This trial exposed a festival described as current five days after it occurred. Version 2 supplies elapsed dates.

The first encounter uses the saved-branch return scenario in `test_return_on_a_branch`. The player speaks, makes a promise, travels, bookmarks, advances one month and opens a separate branch at the bookmark. Iria recalls the exact promise. The two timelines replay independently after the obligation is honoured on one branch.

On branch `winter-v2` the same client and settings resumed eight saved answers from a second process. The fresh narration correctly located the festival five days earlier. The winter turn contained 49 accepted answers. Both databases replayed offline through revision 6. A second observer initially misidentified a job in another process as idle. Progress now also checks the cross-process lock.

## Daily decisions and discovery

- `test_beliefs_change_same_day_decision` fixes seed 6 and changes only Iria’s certainty about one report. She discusses it in one run and pays for a session at her yard in the other. Both runs consume identical random streams.
- `test_see_an_ambition_and_return_a_month_later` enters the Boat Yard during work on a cedar rib, leaves for a month, sees the completed skiff and asks Iria how she has been. Her recollection stays private until the conversation.
- `test_promise_and_false_accusation` recalls a letter, returns to an old promise, investigates the pilot accusation, obtains direct testimony and challenges the public account. A separate test tries to substitute quoted rumours for physical evidence.
- Both time-spanning scenarios replay from the accepted database. Both earlier winter databases also replay with the additional optional project fields.

## Work, loss and the player workspace

- Seed 0, Veyra. A lost duel produces an explicit impairment warning. Without treatment the injury becomes permanent. The treated branch recovers fully, learns lamp making from Neris and earns a wage in that trade. Both branches replay.
- Seed 1, Veyra. Thirty days of shifts, practice and rest at the Boat Yard lead to a failed shipment. The apprentice moves out of Anchor House, rents a room for eight shells, works a four-shell shift and replays the resulting 95 turns.
- The escape scenario moves a captive to Anchor House and speaks to Leto without touching the action stream. The browser tests inspect and repay a three-unit loan, then send mail and read the reply. Both tested viewport sizes pass.
- The first three extended Codex trials were rejected during reading. The apprentice, clerk and sailor prefixes replayed through 34, 32 and 29 turns. The prose delivered sealed mail early or omitted an injury warning. New campaigns preserve binding lines and exact dialogue. A regression test supplies those unsafe drafts directly.

## Creation, station and succession

The private creation review rejected the first highland village attempt for an identity conflict. No timeline was published. The correction tests apply a named biography change and resubmit the full draft, reject repeated findings and reject corrections to unknown residents. The evaluator never receives the canonical answer. A conflict category is all the player sees.

The Far Lantern scenario intercepts a message to Kit, scans the Air Plant and presents the maintenance finding. Eight hours pass without wages, one spare part leaves the Survey Office, and the original compressor fault disappears. The hearing cannot be repeated. The independent project path also repairs the station during an absence.

In the succession test, a lethal duel and an untreated critical injury end Ode’s life. Neris continues with her own memories. A private letter and a revealing bookmark label stay out of her view. An alternate branch treats the wound, receives a reply and recovers. Both timelines replay. The long simulation separately advances 3,650 days.

## Reliability and reading

- Replayed both winter trials with the stricter checker. Altering an opening, actor, clock, operation key, command or answer record causes rejection. The existing interruption and publication tests remain part of the suite.
- On a disposable 101-entry apprentice timeline, 31 local reads had a median of 2.56 ms for the full player view and 1.33 ms for the most recent 40 entries. This is a single-machine comparison. The regression test reassembles 86 entries without omission or overlap. A successor cannot page back into a previous protagonist’s transcript.
- Chromium tested 47 entries, preserved the reading position while going from 40 to 47, opened custom artwork, recovered from malformed gallery data, rejected an unreadable PNG and reopened and removed a saved image. Both viewport sizes passed once the browser test distinguished two branches at the same revision by setting.
- The second 100-turn sailor trial described another person taking the player’s wages and repeated earlier dialogue during travel. The next trials preserved those outcomes but reused descriptions, implied work during a wait or suggested leaving a washhouse. One observation mentioned unavailable temperature data. New campaigns use explicit waiting and project events, refuse those weather asides and carry a short record of recent imagery. Regression tests exercise those failures with deliberately bad drafts.
- Two highland drafts failed identity review. One ambiguity was in the brief itself, which excluded the protagonist’s name. Separating the player from the world request led to a validated draft of The Bellwater Road with 24 locations, 20 residents and four institutions. No failed draft became a campaign.
