# Working on V4

Work from `v4/` on the V4 consolidation line. V4 installs and runs independently
of the older engines, their saves and personal development tools.

## One plan

- This guide governs engineering. [DESIGN.md](DESIGN.md) defines the game, full
  scope and acceptance requirements. [ROADMAP.md](ROADMAP.md) is the only work
  sequence. Keep the first unfinished phase active. Later work can proceed where
  useful, but acceptance is sequential. A short checklist cannot narrow the design.
- In Phases 4–19 review the design ranges, numbered work, insufficient
  evidence and every corresponding register row together. Preserve requirement
  IDs and minimum evidence. Add new findings without deleting original scope.
  One correction or history can cover several requirements. Trace each claimed
  effect and leave unverified work open.
- Read [architecture](docs/architecture.md) for current ownership and known
  bypasses, [capabilities](docs/capabilities.md) for required and demonstrated
  behavior, and [development](docs/development.md) for checks. Verify against
  current code. Correct drift at the source.
- First Playable, A–E, Adaptation, prior system notes and trial reports are
  historical references. Their phase numbers, checklists, branches, budgets,
  commands and audit sequences do not direct consolidation. The preliminary
  audit is done. Outstanding E4 obligations live in the design and register.
  Keep expansion and costly confirmation on hold until their prerequisites hold.

## Build the capability

- The test of this game is a life that continues in the player's absence.
  Trace consequential activity from circumstances and perceived evidence through
  interpretation, motives, opportunity, choice, agreement where needed, scheduled
  execution, consequences, memory and reconsideration. Identify whose authority
  permits each step, who can observe it and what changes next.
- Start each phase with a focused source review. Follow callers, early returns,
  state changes and downstream consumers. Reproduce the failure and identify the
  general rule at stake. Check sibling operations for the same limitation.
  Replace inadequate representations, remove bypasses and consolidate duplicate
  rules at their owner. Separate correction, new capability and tuning.
- Player attempts, standing instructions, personal policies and local proposals
  share validation, time, reservations, access, consent, uncertainty, execution
  and consequences. Different results need a cause in the world. Check again
  when work starts, resumes and completes. No shortcut through direct mutation
  from a decision, model, command parser, renderer or research script.
- Put setting facts in data. Named acceptance cases are examples. Avoid special
  rules for a fixture, name, seed, occupation, phrasing, test metric or desired
  ending. Demonstrate transfer to a materially different situation outside the
  example, plus a nearby case where the result should differ. A growing menu of
  aliases, jobs or desired outcomes cannot establish general functionality.
- Review the diff and neighboring paths separately. Check legitimate refusals,
  failure, interrupted work, downstream decisions, projections and replay.
  Challenge the test itself. If it would pass with the underlying behavior
  absent, change the test and revisit the implementation.

## People, authority and history

- The world runs without a player. Individuals remain authoritative at every
  scale. People use their own evidence, needs, values, capacities, experience and
  commitments. Trace offices, decisions and standing instructions to people.
  Preserve the possibility of mistakes, cooperation, conflict and quiet lives.
- Distinguish observation, belief, attributed claim and established fact. Track
  channels and delays. Project separately per observer. Keep hidden truth,
  storage identities, private evidence and diagnostics out of inappropriate
  prompts and views. Isolate the research inspector.
- The engine owns time, physical consequences, rights, resources and uncertainty.
  Respect routine competence. Warn of foreseeable lethal risks. Resolve meaningful
  uncertainty once and preserve inputs, expression, seed, draws and state delta.
  A model can propose methods or consistent fictional detail. It cannot authorize
  others, invent goods, decide outcomes or choose a player's response.
- Enter as a resident, newcomer or eligible successor on a separate branch.
  Preserve control of words, emotions, loyalties and voluntary choices. Separate
  attempts from explicit Direction. Changes to history require a branch. Time
  advances only in the world. Make situations visible while action is possible.
- Keep immutable checkpoints, monotonic revisions, atomic publication and
  append-only branches within a build. Persist pending work separately. Recover
  costs, time, accepted answers and outcomes exactly once across retries and
  reloads. Replay offline. Use fresh worlds for changed rules. Experimental saves
  need no migration, parallel implementation or compatibility switch.

## Evidence and cost

- Before attributing an outcome, establish what a person actually knew, could
  consider, chose, could execute and reconsidered in that run. Distinguish a
  missing option, a skipped review, unavailability, deferral, refusal, attempt,
  performance and effect. Lack of an alternative cannot demonstrate contentment.
  A causal link, replay or high coverage cannot establish benefit or judgment.
- Use the shortest test that answers the question. Begin with focused cases,
  then exercise interactions and relevant player routes. Compare early, different,
  late and uninvolved histories where opportunity matters. Test what persists.
  Increase duration or population only for a stated unanswered question. Pause
  affected studies on invalid evidence. Reduce surprises to small cases, repair
  their cause and repeat affected checks. Avoid rerunning unrelated panels.
- Record revision, rules, seeds, conditions, failures, evidence level and residual
  limitations in the [engineering record](docs/acceptance/consolidation.md).
  Preserve prior work and reports at their original revisions. Reopen the earliest
  affected phase when evidence overturns a claim. Keep independent later work.
- Local inference only for private simulation, interpretation and research.
  Separate offline policy, stubs, real local inference, automated browser and
  human evidence. Isolate, meter and resume jobs. No paid or subscription trials
  or fallback. Prior budgets are closed. Optional creation or presentation needs
  separate explicit authorization. Benchmark before long local runs. Retain the
  twelve-hour ceiling for a 50-year trial.

## Delivery

- One owner per capability. Depend inward from transport to application and
  domain. Keep shared records in `src/living_world/domain/`, rules in
  `simulation/`, history in `application/`, and experiments out of those layers.
- Before adding a rule, locate the existing owner and trace every proposed
  route to its effects. Compare independently written implementations even
  when the scanner is silent. Run `make duplication` during development and
  `make verify-commit` before committing. Resolve copies at the shared owner.
  Only record genuinely distinct responsibilities with a specific regression
  test under the [review procedure](docs/development.md). Never suppress a
  finding or refresh a fingerprint just to pass.
- Use typed Python 3.12+, strict mypy, Ruff, strict TypeScript and accessible
  controls. Run `make ci` here for implementation changes. Keep checks offline
  with at least 90% coverage overall and in the consolidated runtime. Verify
  browser behavior and deterministic replay.
- Update the roadmap, capability register, architecture and affected system notes
  with behavior changes. Check the required evidence before accepting a phase.
  Commit coherent changes on V4 branches. Tag only with passing evidence for the
  claims made. Keep credentials, private records and personal histories out of Git.
