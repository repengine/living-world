# Greyhaven laboratory

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

Use the independent V4 installation. The lab defaults to offline decisions and stores local databases in `~/.dnd-engine/v4-lab/societies`. Use the same `--home` on each command for a separate disposable dataset. The inspector contains spoilers, including private memories. Start it from v4 with the following command.

```sh
make society ARGS="inspect"
```

Visit http://127.0.0.1:8644/ on the same computer. Select a timeline or resident, then open a numbered event to inspect its causes and consequences. Knowledge shows the actual information available to that resident. Decisions shows accepted structured replies. The archive retains an input digest and the state needed for reconstruction. It omits repeated raw prompts and provider transcripts.

## Reproduce an offline comparison

```sh
make society ARGS="init village-demo"
make society ARGS="run village-demo --until 90"
make society ARGS="fork village-demo --to late-boat"
make society ARGS="delay late-boat"
make society ARGS="run late-boat --until 150"
make society ARGS="run village-demo --until 182"
make society ARGS="fork village-demo --to resident"
make society ARGS="enter resident --actor Sela"
make society ARGS="run village-demo --until 365"
make society ARGS="fork village-demo --to visitor"
make society ARGS="enter visitor --actor Arden"
make society ARGS="view resident"
make society ARGS="replay village-demo"
make society ARGS="report village-demo --markdown"
make society ARGS="usage"
```

The local demonstration uses Greyhaven-offline, Shipment-offline, Resident-offline and Newcomer-offline. The initial world has no player. Supply dates, wakes, travel, council meetings and midnight settlement compete for the next boundary. Time is fixed during a provider request. Use absolute elapsed days for `--until`, and `pause LINE` from a second shell followed by `resume LINE` to continue a pending run. An interruption may end a player wait early. Use `--rev` for a prior branch point or to reject a stale command.

On a player branch, use `inquiry`, `say LINE --to NAME --text WORDS`, `action LINE --text WORDS`, `direction LINE --text WORDS`, or `wait LINE --until DAY`. These are engineering probes. The offline interpreter handles a simple “Go to” instruction and otherwise returns test decisions. Direction records authored text separately from material operations. The CLI cannot yet vet arbitrary changes to established fiction or provide the intended prose game. Keep experiments on forks.

For the other fixtures use `init LINE --setting town` or `init LINE --setting station`. These are preliminary scale and setting fixtures. The town repeats household templates. The station changes occupations, supplies and environmental conditions. Neither is accepted for live play.

## Recovery and usage

A branch has one writer. Each round leases up to four workers and persists each accepted decision independently before publishing the round. Reopening an interrupted job reuses stored replies. A completed round includes the command, resulting compressed snapshot, event list, replies and a checksum of the resulting state. Replay recomputes every transition from the branch point, verifies inputs and checks the stored snapshot. Verify a parent separately for history before a fork.

Use `usage` to read the existing pilot. No additional calls are authorized at the [A9 review gate](../SOCIETIES.md). See the [benchmark and caveats](acceptance/luna-pilot.md). The pilot command requires explicit live mode and the 40-attempt budget. Do not rerun it using a fresh home to bypass its durable counter.

A future joint review must set a request ceiling and a weekly point limit before a live campaign. A trial takes an explicit JSON allocation with reviewed=true, a unique lowercase name, requests, weekly_points and routes mapping Character, Faction, Adjudicator and Interpreter to subscription Codex model names. No allocation ships with the lab. Live initialization and execution require both --live and --allocation with the reviewed file. The trial database pins this allocation across resumes. An unassigned role or changed settings stop the run. Every rejected response counts. The guard pauses dispatch on unavailable usage, a reset, a one-point reserve before exhaustion, or either limit. In-flight jobs can still finish. Changing models or quotas never happens automatically.

## Reading the evidence

The offline policy intentionally repeats routine behavior. It is useful for exposing impossible schedules, transfers and information paths. Repeated intentions, initiative counts, participating households, seasonal inactivity, long causal chains and pending promises are diagnostics. A chain records a candidate cause, not proof of a human motive. Inspect individual decisions, alternative interpretations and the supporting events before drawing conclusions.

For live acceptance, sample two people from each of the original six households, spanning different ages and activity levels. Rate individuality, continuity, agency, material plausibility, relationships and information boundaries from one to five. Require a mean of four in each dimension and three overall for each person. Verify three independent month-long chains crossing households, one involving an institutional consequence. Reject confirmed impossible states, unauthorized information or decisions, duplicate outcomes and replay divergence. No agent receives quality targets.

The prototype still needs live depth evaluation, stronger checks on semantic conflicts and player consent, a more responsive economy, rich play and longer-term memory evaluation. A passing offline run does not close those milestones.

## Recorded offline evidence

With initial seed 42, all four demonstration branches replayed from their respective checkpoints. The village reached 365 elapsed days (the start of day 366) across 1,210 published rounds. All 30 residents survived. There were 1,175 decisions including votes, 1,097 repeated intentions, 77 meetings and 26 letters. Total coins including institutions and treasury remained 480. This repetitive test double fails the intended depth standard by design.

At 150 elapsed days there were 1,260 units in the control stores and 1,020 on the delayed branch. The difference confirms delivery scheduling. Reserves were too plentiful to cause meaningful pressure, and no convincing market response was demonstrated. The inspector compares those branches at the earlier endpoint. The resident fork hands Sela to the player at 182 elapsed days. The visitor fork introduces Arden after a year.

An earlier run exposed that dependents could starve with abundant household food if one designated guardian ran short. The revised standing care rule permits physically present adult household members to share surplus. It excludes a player donor. The baseline and four other offline seeds finished without that failure.
