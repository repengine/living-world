# Working on V4

Work from `v4/`. This file governs V4. The game must install and run independently of
the older engines, their saves and personal development tools. Use [ROADMAP.md](ROADMAP.md)
for unified development and [COMMUNITIES.md](COMMUNITIES.md) for the E4 evidence gate.
Begin the [adaptation plan](ADAPTATION.md) with its preliminary engineering audit.

## Development and evidence

- This is a development branch. Revise or replace rules, data formats and modules directly
  when that improves the simulation. Remove obsolete paths. Old experimental saves do
  not require migrations, parallel rule implementations or compatibility switches.
- Keep historical reports honest. Record the Git revision, seed, rules, run conditions
  and failures. Use the matching revision to reproduce old results. Compare new behavior
  in fresh worlds. Never silently reinterpret, overwrite or delete someone’s earlier history.
- Within a given build, keep checkpoints immutable, revisions monotonic and each branch
  append-only. Restore and replay accepted decisions offline. Persist pending work
  separately. Interruptions, retries and reloads must preserve time, costs and outcomes.

## Engineering review in every phase

- Before attributing an outcome to personality, model judgment, economic conditions or
  emergent behavior, trace the code. Establish what the person could observe, consider,
  authorize, execute and reconsider **in the run that produced the outcome**. A skipped
  decision cannot count as a refusal. Record any missing evidence.
- For Communities, audit the existing simulation, play paths, tests and experiment
  tools before starting adaptation. Map shared state and authority across subsystems.
  Classify findings, reproduce high-impact failures offline and assign corrective work
  to the earliest affected phase. Resolve measurement errors before relying on results.
- Start each phase with a dedicated source review. Read callers, state changes, early
  returns and downstream effects. Compare routine, local-model and player paths.
  Challenge the intended rule and the assumptions in its tests. Try a small case that
  should change the outcome and a nearby case that should leave it alone.
- Make improvement part of the implementation. Fix defects at their source, simplify
  coupled or duplicate rules and add missing capabilities. Separate corrections from
  calibration and feature changes so their effects can be tested independently.
- Review the resulting diff and adjacent paths in a separate pass. Check the original
  counterexample, legitimate refusals, consequences and replay. Record what changed,
  which tests demonstrate it and what remains uncertain in the phase notes.
- Progress from focused tests to integrated short runs, then long histories and play.
  Hold affected conclusions and expensive trials while a defect could invalidate them.
  Reduce surprises to small cases, reopen the relevant review and repeat affected checks
  after repair. Coverage and replay alone cannot establish that a rule makes sense.

## People and their world

- A world runs without a player. Each person acts from their own evidence, experience,
  capacities, needs and commitments. Offices and organizations confer rights and duties.
  Trace decisions to people, including the author of each standing instruction.
- Let circumstances create opportunities. People can cooperate, refuse, make mistakes,
  change course or live quietly. Never arrange an outcome to improve a story or score.
- The engine owns time, resources, access, physical consequences and uncertainty.
  Resolve consequential uncertainty once. Preserve inputs, expression, seed, draws
  and resulting changes. Respect routine competence and warn of foreseeable lethal risks.
- Validate proposals and commitments against current conditions at execution. A model
  can provide ordinary fictional detail consistent with evidence. It cannot decide a
  mechanical outcome, move goods, invent consent or choose the player’s response.
- Distinguish an observation, a belief, a claim and an established fact. Track how
  information travels. Project separately for each observer. Keep private evidence,
  storage keys, hidden truth and diagnostics out of inappropriate views and prompts.

## Playing and testing Communities

- A player enters a separate branch as a newcomer or resident. Preserve their control
  over words, loyalties and voluntary choices. Distinguish an attempt from explicit
  Direction. Corrections to the past start a branch. Time advances only in the world.
- Make emerging situations observable and actionable while action is possible. Test
  intervening early, acting differently, missing the opportunity and staying uninvolved.
  Check what persists after a return visit. Keep the research inspector separate.
- Individual policies can handle routine behavior and ordinary agreements. Use private
  local inference for difficult deliberation, new dialogue and interpretation in local
  runs. Keep jobs isolated, resumable and measured. Offline policies are controls.
  Report their results separately from model quality.
- Communities uses local inference only. No subscription or paid fallback is authorized.
  Prior trial budgets are closed. Claude testing remains TBD. Benchmark before long
  local trials and retain the twelve-hour ceiling for a 50-year trial.

## Delivery

- Keep one owner per capability. Depend inward from transport to application to domain.
  Shared records live in `src/living_world/domain/`, rules in `simulation/` and history
  in `application/`. Keep experiments under `societies/` out of those dependencies.
- Use typed Python 3.12+, strict mypy, Ruff, strict TypeScript and accessible controls.
  Test rules, boundaries, failures, recovery, replay and browser behavior. Keep automated
  checks offline with at least 90% coverage. Run `make ci` here for implementation changes.
- Update the roadmap and relevant system notes when behavior changes. Keep the first
  unfinished phase active. Commit coherent changes on V4 branches. Tag only with passing
  evidence. Keep personal campaigns, private model records and credentials out of Git.
