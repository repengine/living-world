# The Living World — delivery plan

> **Historical reference.** This checklist describes an earlier build. Its active
> phase, operating instructions and budgets are superseded. Use [the design](DESIGN.md)
> and [current roadmap](ROADMAP.md) for consolidation and the open E4 requirements.

Each phase depends on its predecessor. A checked phase requires the test and play evidence below. Development may explore later features before their formal acceptance.

All 21 phases have passed the first playable release criteria. Live Claude Code testing remains TBD at the owner's request. See [verification results](docs/acceptance/results.md) for the exact live roles, scripted campaigns, observations and limitations, and [release trials](docs/acceptance/campaigns.md) to repeat the checks.

The later Communities experiment investigated [Communities under pressure](ADAPTATION.md).
The [engineering audit](docs/acceptance/community-engineering-audit.md)
traced missed choices to the underlying rules and revised availability,
work, trade and consent. The [adaptation results](docs/acceptance/adaptation.md)
and [matched play](docs/acceptance/adapt-play.md) keep E4 active.
The [December Python audit](docs/acceptance/v4-python-audit.md) records
open defects in the comparison tools, Communities and the main campaign,
with [offline examples](docs/acceptance/v4-python-probes.md) for regression tests.
Investigate regional food and water access, multi-generation collapses,
decision reliability and human understanding before expansion.
Follow [V4's development guide](AGENTS.md) for experiments and verification.

## Phase 0 — Initialization [Complete]

Preserve the previous game and isolate new work.

- [x] Commit, branch and establish separate tools.
- [x] Clean project status and independent install.
- [x] Inspect the independent V4 installation and branch.

## Phase 1 — Design [Complete]

Give contributors one current design.

- [x] Write the constitution, design handbook and phase plan.
- [x] Validate all handbook links and numbered phases.
- [x] Trace a conversation and a month away through the design.

## Phase 2 — Foundation [Complete]

Start a local game.

- [x] Configure Python, web, CI and server.
- [x] Install locked dependencies, lint and typecheck.
- [x] Open the application on port 8643.

## Phase 3 — Persistence [Complete]

Recover a life in progress.

- [x] Journal commands, checkpoint, fork and replay.
- [x] Compare restored records and reject stale writes.
- [x] Return to an earlier evening without losing tomorrow.

## Phase 4 — World [Complete]

Give objects and people a physical place.

- [x] Model people, places, custody and time.
- [x] Validate routes and ownership.
- [x] Leave a familiar room and come back.

## Phase 5 — Mechanics [Complete]

Make risky outcomes fair.

- [x] Bind stakes, roll and log.
- [x] Test all bands, streams and deterministic replay.
- [x] Open the log after a difficult attempt.

## Phase 6 — Providers [Complete]

Choose intelligence per role.

- [x] Implement isolated CLI calls and recovery.
- [x] Test unavailable, malformed and interrupted calls.
- [x] Pause an active Codex job, resume in a fresh process and replay.
- Live Claude Code testing is TBD.

## Phase 7 — First scene [Complete]

Make a playable encounter.

- [x] Connect commands, dialogue, prose and storage.
- [x] Browser test and live reading.
- [x] Talk, promise, leave, restore and return. Verified in a focused scenario.

## Phase 8 — Cognition [Complete]

Give people independent motives.

- [x] Model identity, disposition, memory and action.
- [x] Check distinct decisions from different beliefs.
- [x] Meet someone pursuing a private goal.

## Phase 9 — Simulation [Complete]

Let the world move.

- [x] Advance routines, appointments, agents and travel.
- [x] Compare stepped and uninterrupted time.
- [x] Leave for a month and inspect the changes.

## Phase 10 — Knowledge [Complete]

Make discovery and relationships matter.

- [x] Route reports, evidence, trust and recollections.
- [x] Test secrets, rumours and delayed letters.
- [x] Resolve an old promise and investigate a false claim.

## Phase 11 — Conflict [Complete]

Survive and grow.

- [x] Implement injury, treatment, training and defeat.
- [x] Test limits, mortality and progression.
- [x] Lose a duel and learn another trade.

## Phase 12 — Society [Complete]

Support everyday life.

- [x] Implement employment, institutions and property.
- [x] Verify supply use, rent relief and conservation of funds across a paid shift.
- [x] Rent a room and work during a crisis.

## Phase 13 — Veyra [Complete]

Sustain a city campaign.

- [x] Author and integrate households, secrets and districts.
- [x] Validate cast, graph and opportunities.
- [x] Play a month as an apprentice.

## Phase 14 — Narration [Complete]

Allow quiet moments and author control.

- [x] Separate voice, pacing, direction and planning.
- [x] Test boundaries and player agency.
- [x] Direct an escape, then have a short conversation. Verified in a focused scenario.

## Phase 15 — Workspace [Complete]

Explore without spoilers.

- [x] Build player panels and mobile controls.
- [x] Browser test keyboard, viewport and projections.
- [x] Find a person, inspect a debt and read a letter.

## Phase 16 — Creation [Complete]

Play a personal premise.

- [x] Generate, validate, approve and expand worlds.
- [x] Test resumability, contradictory shore requirements and explicit disclosure.
- [x] Review subtler contradictions across custom histories.
- [x] Start a custom campaign from both entry paths. Verified in a focused scenario.

## Phase 17 — Genres [Complete]

Travel beyond fantasy.

- [x] Author a station and configurable powers.
- [x] Run identical domain scenarios in both settings.
- [x] Solve a maintenance dispute aboard a station.

## Phase 18 — Long lives [Complete]

Keep playing after loss.

- [x] Implement family, age, inheritance and succession.
- [x] Exercise a decade and alternate protagonists.
- [x] Continue after a death with distinct memories. Verified in a focused scenario.

## Phase 19 — Reliability [Complete]

Return confidently after interruption.

- [x] Harden recovery, pacing, art and performance.
- [x] Inject provider and database faults.
- [x] Reconnect and finish a simulated winter with recorded decisions.
- [x] Interrupt winter, reconnect and finish it.

## Phase 20 — Release [Complete]

Verify the full experience.

- [x] Replay 450 scripted turns and advance a decade offline.
- [x] Group repeated work seen on consecutive days in the reading view. Preserve every dated entry in the Chronicle.
- [x] Run extended live campaigns and clean release checks.
- [x] Replay every recorded run and review prose.
- [x] Complete all cases in docs/acceptance/campaigns.md.

The separate [autonomous society experiment](SOCIETIES.md) has its own acceptance gates.

The [regional pass](REALITY.md) precedes continuing the [A-series](SOCIETIES.md). It addresses the agency, elapsed-time and causality failures of the first live trial.

The [living society pass](LIVING_SOCIETY.md) follows the B16 review. Economic interdependence,
personal memories and privately chosen contact address the identical outcomes of the B15
control and live day. Hold the longer campaigns through joint review.

The [first C-series day](docs/acceptance/living-day1.md) reached midnight. Preserve the history and hold further subscription work for joint review. The day exposed repeated conversations, few durable agreements and an interaction between manual work and scheduled shifts.

The [autonomous life pass](AUTONOMOUS_LIFE.md) follows the C20 cost and interaction review.
Use individual motives, material pressure and persistent evidence to sustain life away from the
player. Reserve private inference for new contributions and consequential choices.
The [player guide](docs/life.md) explains how individual offers become scheduled
meetings and why a long absence stops at new lethal danger. To audit model cost and
agency, verify local decisions against their recorded outputs and report each
play branch's own usage separately from its inherited history.

The first local trials exposed two separate problems. The order of the response
fields matters for reasoning about evidence and recognizing a direct invitation.
The measured decoder chooses that order before dispatch and never asks twice to
improve a valid choice. Rolling counteroffers let people postpone a meeting each
time they accepted it in words. Rule package 5 limits each proposal to one new
date and identifies the actual parties in every offer. Keep old packages replayable.

Cross-history comparisons ignore the positions of source events. Identical skills
and relationships can cite different event numbers when another resident speaks.
Compare actual ability, experience, rank, plans and social impressions separately
so differences measure what happened to people.
When comparing skill ranks, treat first exposure with zero rank the same as
an untrained domain. Keep that experience in the skill and practice reports.

The registered privacy challenge exposed five disclosures when a note described
its own confidentiality in prose. Give an explicitly entrusted phrase a source
and recipient, withhold it from speaking prompts and reject literal disclosure
before publication. Recheck that public and restricted versions remain distinct.
A focused follow-up cannot replace the original score.

The [local month and browser trials](docs/acceptance/life-month.md) exposed
repeated speech across days and confused sources of knowledge. Keep D19
active and the D27 allocation closed. The local runs establish throughput
and replay. A separate hybrid measurement is still required for cost acceptance.

[Communities](COMMUNITIES.md) is the independent fifth simulation pass. The previous
blockade stranded food behind missing tools and skills. Test whether people can
adapt, cooperate and transmit knowledge, and whether a player can change those
decisions in time. Keep the fourth-pass reasoning failures visible. A new branch
uses individual policies for ordinary agreements and private local inference for
difficult choices and new dialogue. No E-series subscription dispatch is authorized.

The [regional controls](docs/acceptance/community-controls.md) now include
finite water, weather damage and a drinking-water priority rule. Two failing
histories prompted a measured comparison of reserving water and enlarging
natural supply. Both can leave more missed meals. The [intervention trials](docs/acceptance/community-interaction.md)
follow twelve witnessed opportunities in the same generation history through
three branches each. Previewing an earlier date gives the player another
chance to enter while a claim is still open. E4 stays active because local
judgment and dialogue [still fail grounding checks](docs/acceptance/community-local.md).
No expansion to a kingdom or further subscription trial follows automatically.

The [50-year review](docs/acceptance/communities.md) covers the historical
decision audit, three generational traces, two browser campaigns and their
repeats. In the last decade of the local run, the coastal market ran out of
grain while holding enough money to purchase it. Give the merchant a
time-limited supply order, a petition requiring consent and an optional
private shortage review. Preserve the original history and compare taking
action early, acting later and letting the opportunity pass. The
[merchant comparison](docs/acceptance/community-grain.md) found that
reordering the alternatives changed four of five model decisions.

New local speech commands pin a protocol for recollections and outstanding
requests. Earlier pending and accepted turns retain their recorded protocol.
The [browser follow-up](docs/acceptance/community-browser.md) still found
unsupported assertions. Leave E4 active and keep later trials provisional.
