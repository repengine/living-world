# Cross-system review at debccfc

The consolidation review first examined `39f86ea` and `e3c2973`. These
observations were reproduced on a clean archive of `debccfc`, the last
committed game at the pause. Python 3.12.3, rules v3, E2 format 12, fresh
Greyhaven and Alderwick worlds, both towns, offline policy, no private data,
inference or human play. Uncommitted phase 8 work is outside these results.

## State at the interruption

The worktree also contained changes to domain invariants, knowledge, resources,
state and ties, plus activities, kin, play, production, social and the physical
and community social tests. Two new files were untracked at the pause,
`src/living_world/simulation/projects.py` and `tests/test_undertakings.py`.
The edits advanced the format to 13 and included partial delivery, crop access,
joint stores, cancellation and estates. The three affected test files passed
36 offline cases. These observations describe local work outside `debccfc`.
They establish neither acceptance of agreements nor equivalence across routes.

For the next pass, the [roadmap](../../ROADMAP.md) determines priority.
Preserve and inspect the pending changes before working on overlapping files.
Check whether a participant can actually learn of an undertaking, decline or
undertake the correct work, lose access, interrupt it and contest performance.
Keep evidence of shared execution separate from evidence of independent terms.

## Execution and measurement

Use a disposable [Ledger](../../src/living_world/application/journal.py) and
`opening(42)`. Advance the parent to day 2 and then day 30. For each comparison
enter a separate resident child one second before the relevant midnight, wait
to that boundary, issue the command and replay. Days below are elapsed since
founding. Look at the event sequence, labor and occupied intervals.

| Elapsed day | Action | Autonomous history | Resident branch |
| --- | --- | --- | --- |
| 1 | Giles, `inspect pasture` | Decision 207 and document 208 at 86,400 seconds | Document after 900 seconds |
| 2 | Ewan, `repay 15 Mira` | Decision 401 and transfer 402 at 172,800 seconds. Eight hours of labor left | Same amount, 60 seconds elapsed and seven hours left |
| 10 | Iona, `teach repair Kit` | Apprenticeship 1793 and lesson 1794 at 864,000 seconds. Both charged one hour immediately | 3,600 seconds. Taking control of Iona also changes Kit's selected mentor to Vera, so this comparison isolates a path difference only |

[Personal plans](../../src/living_world/simulation/plans.py) can call a resolver
directly. [Apprenticeship](../../src/living_world/simulation/kin.py) selects a
mentor and changes occupation before calling instruction directly. Compare
[scheduled work](../../src/living_world/simulation/activities.py) including
the new two-person demonstration path. A valid solution need not preserve the
observed price of a transaction. Decide its justified cost and apply it across
routes. Reconcile the [audit](../../scripts/community_audit.py) against the
actual journal. In this run survey inspection is unverified despite a document.
Alys's baking experiment is attempted, with separate learning and fulfillment.
Do not infer success of the method or benefit from a linked event alone.

## Reach across sites

Enter Kit at founding on seeds 41 and 42. Submit `request passage to Keep`,
`cross the guarded bridge to the Keep`, `whistle a tune`, say `Hello` to Bess
and `give 1 food Bess`. Both branches replayed at revision 6. On 41 Kit reached
the Keep while Bess stayed in the Square. She missed the whistle, remained
nearby, answered immediately and received food (7 to 8). On 42 Kit turned
back and Bess witnessed all three interactions. Trace the site filter for
expression against the town checks for proximity and transfers. Define channels
for seeing, hearing, physical handoff and remote delivery. Check unrelated
sites, travel, legitimate communication, projections and time to reunite.

## Choice and opportunity

For each `opening(seed)`, advance to days 28, 91, 182 and 273 using
`clock.advance`. Round-trip the world through JSON before the last three
advances. Count actual [assessments](../../src/living_world/simulation/ambitions.py)
where `development.reviewed` changed. Observe the existing aims plus admitted
proposals at ranking, before the quiet option. Count unchanged reviews too.
The journal suppresses some repeated choices. Use read-only instrumentation
on the producing revision. Counts are reviews, not distinct people.

Specifically, wrap `assess` to compare the review day before and after each
call. For a new review whose final `choice` is `QUIET`, test whether `aims` is
nonempty or `opportunities` returned a candidate with a free slot on this call.
Clear the candidate observation between calls. At this revision a quiet result
adds no proposed aim to the retained set. Count all remaining new reviews in
the last column. This distinction cannot be reconstructed from emitted events
alone.

| Seed | Quiet alone | Quiet with another eligible aim | Other or urgent |
| --- | --- | --- | --- |
| 42 | 134 | 2 | 385 |
| 62 | 145 | 4 | 364 |
| 113 | 148 | 3 | 407 |

In 427 of 436 quiet reviews there was no other eligible aim. Giles had none
on days 5, 61, 117, 173 and 229 in each run. These figures describe the
personal ambition review only. They cannot establish satisfaction, unhappiness
or a lack of daily decisions. Kit's later reconsideration after assignment
cannot establish that Kit chose the initial career. Vary a discoverable
alternative, knowledge of it and constraints independently. Check the person's
subsequent use of time, relationships and remembered reasons. Do not optimize
the proportion of quiet lives or turn these observations into expected outputs.
