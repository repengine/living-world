# Recovery

Use a local SQLite file. A head identifies one immutable snapshot. Give each operation an idempotency key and expected head. Write accepted evidence and the new head in one transaction. A stale command fails without publishing. Branch instead of overwriting.

Retain the world origin, rules and decision trail. Replay without models and compare the canonical state at every revision. A power failure during presentation must not grant duplicate rewards.
