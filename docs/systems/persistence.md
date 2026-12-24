# Recovery

> **Historical reference.** Earlier runtime only. See [current design](../../DESIGN.md)
> and [engineering rules](../../AGENTS.md) for consolidation. Prior trial authority is closed.

Use a local SQLite file. A head identifies one immutable snapshot. Give each operation an idempotency key and expected head. Write accepted evidence and the new head in one transaction. A stale command fails without publishing. Branch instead of overwriting.

Retain the world origin, rules and decision trail. Replay without models and compare the canonical state at every revision. A power failure during presentation must not grant duplicate rewards.

If a player pauses while a model is responding, commit the response before raising the pause. On resumption, reuse it even after process restart. A successor sees the earlier timeline’s bookmark positions with generic labels. The prior protagonist’s private notes and correspondence stay with that life.

Each branch permits one active writer. A Linux advisory file lock spans computation and publication without keeping a SQL transaction open across client calls. A second tab cannot submit another turn or unpause a running job. The browser distinguishes an active worker from an interrupted job and reconnects its progress channel on loss. A pause at the publication boundary leaves the staged result available to resume.

The version stored in each campaign pins the decision rules. Verify the original serialized payload against its checksum before comparing the re-executed world to the decoded snapshot. New optional fields can then have safe defaults without rewriting old records.

Replay starts at the compiled setting. Rebuild the greeting and its presentation with an empty reading history. Check all subsequent commands against their operation keys and parent revisions. Require an exact match for the event record, accepted responses, fictional clock and protagonist on each turn. A missing response must halt replay before a client can be started.

Read each browser page from one SQLite snapshot. Select the latest 40 rows for the current protagonist by branch, actor and revision. An exclusive upper bound retrieves older pages while keeping the same world head. Fetch a single extra row to detect earlier entries. The audit and export paths can request an unbounded view.
