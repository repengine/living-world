# First Playable release procedure

> **Historical reference.** This procedure applied to the first release.
> Prior trial authority is closed. For consolidation use the [development
> checks](../development.md) and [design](../../DESIGN.md). The commands
> below require separate authorization and the matching historical build.

Run 100 turns each of personal life, politics, conflict and a fresh generated world, plus 50 on Far Lantern. Review live prose separately from fixture outcomes. Accelerate ten years offline. Verify secrets, false accusations, an intercepted letter, an old promise, a failed duel, a changed home, succession, compatible direction and a winter interrupted during provider work.

Record client, settings, branch, revision and observed failures. Replay each reference campaign. Reject any disclosure, duplicate commitment, unauthorized change or replay divergence. A fixture run cannot stand in for live acceptance.

## Repeat a release trial

Run from the V4 directory. Use disposable storage and an authenticated subscription. Choose routes in the form provider/model/effort from the available models. Each turn requests live narration, including the opening. Custom setup also requests a live Architect. These commands can consume substantial subscription allowance. The ordinary CI suite runs entirely offline.

~~~sh
cases="apprentice council duelist custom station"
trial=$(mktemp -d)
export PYTHONPATH=src
.venv/bin/python scripts/live_campaigns.py --directory "$trial" \
  --narrator "$NARRATOR" --architect "$ARCHITECT" $cases
~~~

Repeat the same invocation to continue an interrupted run. Add `--audit-only` to check existing results offline. Use the same directory and route selections. The audit fails on missing turns, incomplete work, scenario drift, missing responses, broken events, early literal disclosure and replay differences. It checks the encounter outcomes, changed homes and intercepted correspondence. Read each private `read.json` transcript separately for quality, player agency and disclosures a literal check cannot recognise. Never commit the directories.
