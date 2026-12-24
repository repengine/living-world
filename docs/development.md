# Development and acceptance

Work on `v4/consolidation` from `v4/`. Start with [AGENTS.md](../AGENTS.md),
[the design](../DESIGN.md) and [the active phase](../ROADMAP.md). Use the
[architecture map](architecture.md) and [capability register](capabilities.md)
to trace the behavior in the current source. The original audit and earlier
campaign procedures describe previous builds.

## Set up once

Use Python 3.12, uv, Node 22 and npm. Install the dependencies and Chromium.

```sh
make setup
(cd web && npx playwright install --only-shell chromium)
```

For manual experiments, isolate a fresh directory in the current shell.
Keep it for replay and diagnosis until you have recorded the results.

```sh
export LIVING_WORLD_HOME="$(mktemp -d)"
make play
```

Choose **Offline policies**. Stop the server and run `make replay` in the
same shell to reconstruct library stories. See [play and research](communities-play.md)
for selecting a private history. Keep databases, private prompts and credentials
out of Git. Reproduce older evidence with a matching checkout and a separate
copy of its data. Never point another build at a personal campaign.

## Match the check to the decision

| When | Run from v4 | What this verifies |
| --- | --- | --- |
| Editing a rule | `make focus TESTS='tests/test_physical.py tests/test_ways.py'` | Select the affected tests or individual pytest cases. Add a failing example, a neighboring case and a transfer case for the rule under review. |
| Editing instructions or evidence | `make check-agents` and `make focus` | Validate documents and imports, then exercise the governance checks including rejection cases. |
| Iterating on play | `node web/communities.mjs --quick` | Short offline browser journeys. Also examine what a player can actually understand and do. |
| Delivering an implementation change | `make ci` | Governance, Ruff, strict mypy and TypeScript, full offline Python suite with at least 90% aggregate coverage including the checker and selected research scripts and a separate 90% floor for the consolidated packages and shared mechanics, web build, library restart and two 100-turn coast browser controls with replay. |
| Changing a retained earlier path or comparing its replacement | `make reference` | First Playable and A–D browser checks plus the older Store soak. These exercise the reference runtimes. |
| Checking both suites together | `make checkpoint` | Runs CI and reference checks. Use for a clean installation or transfer review that needs both. |

The V4 workflow runs CI on relevant pushes, pull requests and manual dispatch.
Pull requests and manual dispatch also run the reference checks. The full Python
suite still covers retained modules. Retire their checks with their implementations
once the shared runtime covers the valuable behavior and regressions.

For a simulation beyond these controls, write down the open question, the
shortest useful horizon, what would distinguish the explanations and when to
stop. Reuse evidence while its assumptions still hold. Reduce a surprising
result to a small counterexample before running a bigger panel. Follow the
design's study gates, privacy rules and cost limits. CI uses no live inference.
The E4 confirmation seeds remain reserved pending register verification.

## Record a decision about readiness

1. Review the change separately from implementation. Trace each route to the
   authoritative rule and downstream effects. Include a plausible refusal or
   blocked attempt. Test an unrelated situation that the same rule should handle.
   Check recovery, player visibility and what could motivate a later action.
2. Update the [register](capabilities.md). Keep its six-column table last.
   Split claims if their evidence differs. Keep required levels tied to the
   design. List only demonstrated levels under Shown, with links to the exact
   scope. Use `—` for no evidence. Leave a concrete gap under Open work until
   the whole claim holds. Update affected architecture and system notes.
3. Append conditions, tested revision, results, failed cases and remaining
   limits to the [engineering record](acceptance/consolidation.md). Separate
   offline controls, stubs, actual local reasoning, browser automation and
   human experience. Preserve earlier results when reopening a claim.
4. At phase acceptance, review the full design requirement and all rows.
   Replace closed gaps with `—`. Add a heading such as
   `### Acceptance 3 — <tested Git revision>` using 7–40 lowercase hexadecimal
   digits, then a blank line and the review. Cite the implementation commit.
   Mark the phase Complete and activate the first unfinished phase together.
   If evidence fails, keep or reopen the earliest affected phase and record
   what still holds in later phases.

The checker validates ordering, declared evidence, file links and a revision
reference. Reviewers must verify the revision, the substance of the evidence
and the coverage of the original requirement. A tag requires passing evidence
for its claims. A phase transition alone never justifies a release.
