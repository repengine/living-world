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
make install-hooks
(cd web && npx playwright install --only-shell chromium)
```

For manual experiments, isolate a fresh directory in the current shell.
Keep it for replay and diagnosis until you have recorded the results.

```sh
export LIVING_WORLD_HOME="$(mktemp -d)"
make play
```

Choose **Offline policies**. Stop the server and run `make replay` in the
same shell to reconstruct library stories. To check one line, use
`make replay ARGS="--branch LINE"` with its actual branch identifier.
See [private research](../README.md) for a separate research history.
Keep databases, private prompts and credentials out of Git. Reproduce older evidence with a matching checkout and a separate
copy of its data. Never point another build at a personal campaign.

## Match the check to the decision

| When | Run from v4 | What this verifies |
| --- | --- | --- |
| Adding or changing an implementation | `make duplication` | Check ownership, repeated logic, overlapping records and copied code against the whole active source. |
| Before committing | `make verify-commit` | Add route comparisons and the regression tests named in the review file. The local hook uses staged files. |
| Editing a rule | `make focus TESTS='tests/test_physical.py tests/test_ways.py'` | Select the affected tests or individual pytest cases. Add a failing example, a neighboring case and a transfer case for the rule under review. |
| Editing instructions or evidence | `make check-agents` and `make focus` | Validate documents and imports, then exercise the governance checks including rejection cases. |
| Resolving consolidation gaps | `make compliance` | Fail on any detected ownership violation and run the route comparisons with expected failures disabled. Both parts run even when the first fails. |
| Iterating on play | `node web/communities.mjs --quick` | Short offline browser journeys. Also examine what a player can actually understand and do. |
| Delivering an implementation change | `make ci` | Governance, Ruff, strict mypy and TypeScript, the full offline Python suite, both coverage gates, web build, library restart and two automated coast journeys with replay. |
| Changing a retained earlier path or comparing its replacement | `make reference` | First Playable and A–D browser checks plus the older Store soak. These exercise the reference runtimes. |
| Checking both suites together | `make checkpoint` | Runs CI and reference checks. Use for a clean installation or transfer review that needs both. |

Coverage has two independent 90% floors. The first combines the runtime,
governance scripts and selected research scripts in [the Makefile](../Makefile).
The second covers the active runtime, including mixed modules in full. See
[ownership](ownership.md) for how the file list is built.

The V4 workflow runs `make check-agents P=python` before installing project
dependencies. Its full `make ci` runs on relevant pushes, pull requests and
manual dispatch. The repository root runs the older engines’ checks separately.
Pull requests and manual dispatch also run the reference checks. The full Python
suite still covers retained modules. Retire their checks with their implementations
once the shared runtime covers the valuable behavior and regressions.

For a simulation beyond these controls, write down the open question, the
shortest useful horizon, what would distinguish the explanations and when to
stop. Reuse evidence while its assumptions still hold. Reduce a surprising
result to a small counterexample before running a bigger panel. Follow the
design's study gates, privacy rules and cost limits. CI uses no live inference.
The proposed E4 confirmation seeds 81301–81320 still need a check against the
[archived experiment register](acceptance/consolidation.md) and subsequent use.
They have not been reserved.

## Resolve a consolidation failure

Run `make compliance` for the outstanding source locations and failing
comparisons. Use `make focus` for governance and the nearby controls. The migration
exception list in [ownership](../scripts/ownership.py) is empty. A new
edge outside the declared layers fails normal CI. All [route tests](../tests/test_convergence.py) now
assert ordinary success or refusal without expected failures. Keep them
unconditional. The compliance run also ignores expected failure markers.

Resolve a dependency at its owner. Recheck siblings, legitimate refusals, elapsed time,
balances and replay. Keep the [inventory](ownership.md) current. Finish with
both commands green before accepting this part of Phase 3.

The scanner checks static imports at each dependency edge, including local
imports. It follows imported aliases and re-exports for protected operations.
Selected field changes, mutations and literal frame writes are checked by
syntax. Dynamic dispatch, indirect aliases, generated SQL and differently
written rules can escape static analysis. The active import graph must stay
acyclic. Compare caller permissions and behavior even when the scan passes.

## Resolve duplication before commit

1. Search for the operation, the state it reads or changes and the people
   allowed to perform it. Trace player, policy and study routes. Look for
   the same decision made elsewhere with different wording or control flow.
2. Run `make duplication`. Inspect both locations of each finding. Share
   equivalent behavior at its lowest permitted owner and remove the competing
   implementation. Compare the routes for success, refusal, time, costs and
   replay. Protect a newly identified bypass with a caller or writer check.
3. When responsibilities really differ, explain the distinction and cite a
   regression test in [duplication.toml](duplication.toml). Use the exact
   section and key printed by the check. Give `reason` in at least eight
   words naming both responsibilities and explaining why they differ.
   Set `test` to a specific `tests/test_module.py::test_name` with a meaningful
   assertion. Inspect the assertion and add a distinguishing case if needed.
   The checker verifies the reference and source fingerprint. Reviewers
   still judge the explanation and whether the test proves it.
4. Run `make verify-commit` and `make ci`. The hook installed with
   `make install-hooks` checks the Git index in a temporary directory using
   this checkout's installed tools. It preserves other hooks. If a hook
   manager is in use, chain [pre-commit](../scripts/pre-commit) from it.
   CI independently checks the committed tree on pushes and pull requests.

The [Python check](../scripts/review.py) compares normalized code including
short rules and nested blocks, plus overlapping record fields.
[The pinned jscpd scanner](../scripts/duplication.py) compares active Python,
study scripts and web code at five lines and 50 tokens, including unchanged
files and copies in one file. A separate pass compares renamed identifiers.
Structural comparison uses 0.85 similarity. Renamed matches confined to
declarations and overlapping windows of the same text are excluded. Tests,
historical modules, governance tools and generated bundles stay outside the
clone scan. No model, network, base branch or Git history is required.

Exact copies of at least ten lines and 100 tokens, unauthorized effects and
cycles must be removed. Other findings block until resolved or specifically
distinguished. A review binds both source fragments and paths. Line shifts
are harmless. Changed fragments, another occurrence or an obsolete review
require attention. There is no blanket baseline or percentage allowance.

## Follow a requirement through review

From Phase 4 onward the design lists each capability's task range and minimum
evidence. For example, `4A.1–3` identifies three obligations under `4A`. Find
those IDs in the roadmap and the `4A` row in the register. Read the objective
and insufficient evidence before choosing work. Check the actual rule and its
other callers. A single change may cover several items across phases. Mark
only what the evidence supports and retain the earliest open phase.

Keep IDs with their original meaning if work moves within a phase. Add an
unnumbered checkbox for a newly discovered defect or follow-up. For an expanded
design requirement extend the range with a new ID, or give a new capability
its own range and register row. Preserve existing obligations and evidence
levels. Avoid duplicate trials when the same history answers several questions.
Resolve unnumbered findings before phase acceptance too.

## Record a decision about readiness

1. Review the change separately from implementation. Trace each route to the
   authoritative rule and downstream effects. Include a plausible refusal or
   blocked attempt. Test an unrelated situation that the same rule should handle.
   Check recovery, player visibility and what could motivate a later action.
2. Update the [register](capabilities.md). Keep its six-column table last.
   In Phases 0–3 split claims if their evidence differs. In Phases 4–19 keep
   one row per design ID and describe partial results within it. Keep required levels tied to the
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

`make check-agents` checks the required guides, phase order, declared evidence,
acceptance revision format and ownership boundaries. It checks local file links
in top-level Markdown and throughout `docs/`, including evidence links. Follow
the [archive index](acceptance/consolidation.md) for retired reports. Files in
`plans/` are historical inputs and never supply current acceptance evidence.

In Phases 4–19 the checker also reconciles design IDs with tasks and claims,
rejects reduced evidence requirements and blocks closing a row with unchecked
obligations. Reviewers must verify the tested revision, the substance of the
evidence and whether the work still meets the original requirement.
A tag requires passing evidence for its claims. A phase transition alone never
justifies a release.
