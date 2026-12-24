# Local campaigns

> **Historical reference.** Earlier runtime only. See [current design](../../DESIGN.md)
> and [engineering rules](../../AGENTS.md) for consolidation. Prior trial authority is closed.

Use SQLite for the authoritative record. An operation can fail between a model response and publication. A single transaction at publication and independent work records allow reconstruction without a running service. Keep human-readable scenario and rules inputs under version control. Copy the accepted inputs into the campaign to protect replay from package edits.
