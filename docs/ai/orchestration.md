# Clients

> **Historical reference.** Earlier runtime only. See [current design](../../DESIGN.md)
> and [engineering rules](../../AGENTS.md) for consolidation. Prior trial authority is closed.

The original campaign supported subscription clients by role. Its protocol called for isolated requests without tools, at most four concurrent calls, result validation, one repair and one fresh request. Failure stopped the operation and preserved unfinished work. Metered fallback was prohibited.
