# V4 verification record

The current build is a playable development version on `v4/living-world`. Phases 0 through 7 have passed acceptance. Live Claude Code testing is TBD by request. Later features are available for testing. The [release scenarios](campaigns.md) still require live play.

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
