# Living through an ordinary month

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

This laboratory is separate from the released game and the three earlier experiments.
The [roadmap](../AUTONOMOUS_LIFE.md) distinguishes implementation from observed play.
Start in `v4/`. Run `make setup` on a fresh checkout. No subscription is required for
the world, tests, local inference or replay. No C-series data is imported.

## Reproduce an engine control

```sh
make life ARGS="--line example init"
make life ARGS="--line example run --days 1"
make life ARGS="--line example report"
make life ARGS="--line example replay"
make life ARGS="--line example inspect"
```

Open `http://127.0.0.1:8648/` for the private inspector. This address serves **spoilers**.
The engine control runs known, reversible routines and previously authorized transactions.
It cannot invent speech, consent, career changes or other personal decisions. Use
`init --coast` to exercise just Greyhaven. Every opening uses seed 42.

## Start local inference

Follow the [pinned model instructions](acceptance/life-models.md) first. The default
4B server listens at 127.0.0.1 on port 8698. Keep its terminal open while playing.
For a new world, `--adaptive` uses the evidence-first response format for
independent decisions and the choice-first format for incoming conversation.
The flags affect response order within the same private call. Run, play and
resume read the selected policy from the original world. The older diagnostic
policies are still available with `--local` alone or `--local --evidence-first`.
Each person has an individual record, calendar, interests, contacts and memories.
They share weights and receive different private requests. No long-running model
session, remote service or separate adapter per person is needed.

```sh
make life ARGS="--line local-example init --local --adaptive"
make life ARGS="--line local-example run --days 1 --workers 4"
make life ARGS="--line local-example report"
make life ARGS="--line example compare local-example"
make life ARGS="--line local-example run --days 3"
make life ARGS="--line local-example replay"
```

Days and hours in the CLI are **absolute elapsed targets**. Compare equal times.
Inspect the first day's runtime and evidence before using longer targets. The month
checkpoints are 1, 3, 7, 14 and 30 days. `pause` stops dispatch at the next journal
guard. Use `run --resume` to continue a pending operation with its original
configuration. Completed private answers are reused. A corrected malformed answer
retains both local samples. If the process dies during an unanswered local request,
a resume can repeat that unfinished computation.

The default database is `~/.dnd-engine/v4-lab/life/life.sqlite3`. Set `--home`
before a command to change the lab root for a disposable control. A line is a branch
in the database. Never commit private histories, training weights or raw replies.

## Enter the same date twice

```sh
make life ARGS="--line local-example enter visitor --newcomer Rowan"
make life ARGS="--line local-example enter resident --resident Bess"
make life ARGS="--line visitor play"
```

Open `http://127.0.0.1:8647/`. Use `--line resident play --port 8650` for a second
local server. A newcomer has a small purse and food, no household and no privileged
information. Taking over a resident preserves their history, physical activity,
duties and promises. New voluntary decisions belong to you. Signed mandates persist.
All player forms require same-origin submission and the current revision.

- **Action** accepts `walk to Yard`, `eat`, `work for 4 hours`, `interrupt`, `resume`,
  `continue work`, `cancel`, `rest`, `perform a ballad`, `record harbour: wind rising`
  or a numbered opportunity such as `choose 3`. Add your own words after a speaking
  choice. `try …` records an hour spent attempting a personal activity. A description
  cannot transfer property, bind a stranger or establish success.
- **Say** addresses the selected person here. A listener can decline, answer, ask
  a question or leave something unanswered. A specific invitation is available as
  an action such as `invite Bess to Yard in 3 hours` with Bess selected.
  To entrust a short literal phrase to a listener, select **Action** and type
  `confide copper gull`. Ordinary speech does not register a confidence.
  The recipient can remember it in private. Its source is withheld in
  speech-capable prompts and the model cannot repeat the literal phrase
  in dialogue, a letter or a public note. This does not detect paraphrases
  or confer secrecy on related ideas. The operator can still see the record.
  Both parties need the same terms. A warm sentence alone cannot create an appointment.
  A question at the end of your answer can reopen the conversation. You can also
  select a listener and use **Action** to offer a meeting here. For example, enter
  `offer 1 food for 2 coins in 3 hours: Shall I bring you supper?`,
  `offer lesson repair in 2 hours: Come see how I fit the joint.` or
  `offer loan 3 coins in 1 hour: Could you use a little help?` The price covers
  the whole lot. Check your calendar and choose the meeting when it comes due.
  Acceptance alone transfers nothing. Read or copy an accessible page with
  `read TITLE` or `copy TITLE as NEW TITLE`. To send a letter, use
  `write to NAME: your message` with a known correspondent.
- **Inquiry** shows local circumstances, contacts, skills, destinations, plans,
  remembered claims or possessions without advancing the clock.
  **Wait** advances a relative number of hours. It stops on the first new danger
  warning so you can respond. Waiting again can carry the danger through to death.
  `schedule study at 19` changes the daily calendar. `authorize routines` lets familiar
  behavior run while you are away. `revoke routines` restores manual control.
- **Direction** records a present intention, mood or compatible withdrawal. Examples
  include `I intend to join a crew`, `I feel uneasy` and `I concede` during a performance.
  Branch from an earlier revision to change prior events. After death, use
  `end story` in Direction, branch earlier, or name a living resident to continue.
- **Resume** in the mode selector continues a stopped computation. The action
  `resume` instead returns to interrupted physical work.

The browser is a local prototype. Free text covers a bounded set of commands,
social speech and personal attempts. It does not interpret arbitrary new physical
processes. A longer absence can take considerable real time. No simulated time
passes while the browser or model service is idle.

## Inspect causes

Read [individual choices](life-people.md) and [work and public accounts](life-material.md)
for the rules behind the inspector. Every speech-capable prompt omits protected
opening concerns and private deliberations. A witness can still be mistaken.
An observed fact, reported claim, written statement and actual condition are
distinct. Physical access and literacy determine who can retrieve a page.
Wear can erase it. A technical record can convey a known technique but cannot
grant practical judgment. An attributed author can be false.

One SQLite writer publishes per branch. Every six simulated hours at most, a frame
binds the command, model inputs through their fingerprints, accepted answers,
dated events, causal edges and resulting state digest. Every fourth frame and
every command boundary include a compressed snapshot. Partial work is separate.
The same resolver receives recorded replies during verification, without a model.
For a recorded local sample, verification checks that the final response matches
the decision and any discarded first response actually failed validation.
Reports include inherited history in `usage` and just this branch in `branch_usage`.
The D-series model identity includes the inference build, quantization digest and
decoder revision. Sampling seeds use the actor, time, world seed and frozen view.
Daily weather and contested claims have distinct seeded streams. The player and
model never receive storage keys. The inspector can traverse causes and results.

## Validate without a subscription

```sh
make ci
PYTHONPATH=src .venv/bin/python scripts/life_soak.py --village
PYTHONPATH=src .venv/bin/python scripts/life_soak.py
PYTHONPATH=src .venv/bin/python scripts/life_soak.py --days 30 --shock rebellion
```

The long controls discard transient event buffers after each daily audit. Use
`make life` for a complete journal. The offline browser suite uses temporary
worlds. After a complete, replayed local month named `d-acceptance`, run
`cd web && node life.mjs --local-month` once for two 20-turn local branches.
The [saved experiment](acceptance/life-month.md) already contains both branches.
To inspect it on the original machine, use the following commands from `v4/`.
These read the journal without starting an inference server.

```sh
make life ARGS="--line d-acceptance report"
make life ARGS="--line d-play-newcomer replay"
make life ARGS="--line d-play-resident replay"
make life ARGS="--line d-acceptance inspect"
```

For personal play, start the [local model](acceptance/life-models.md) and
enter a fresh branch from `d-acceptance` using a new name. Keep the two
measured branches unchanged. D19 remains open because the local model
sometimes confuses private knowledge, speaker roles and personal goals.

The separate D27 comparison has one fixed home, branch and allocation. Only
the trial command is allowed to reach the subscription. An allocation that stops
is closed to further dispatch. Counting covers malformed replies and repairs.
Missing or inconsistent telemetry stops the trial. A rounded weekly percentage
is shared usage and cannot prove the cost of a single request.

## Audit a life

The review command prints private histories. Use it only as the operator. Substitute
the line and event number from your own journal.

```sh
export PYTHONPATH=src
.venv/bin/python scripts/life_review.py --line d-acceptance
.venv/bin/python scripts/life_review.py --line d-acceptance --person Fara --rev 28
.venv/bin/python scripts/life_review.py --line d-acceptance --decisions 200
.venv/bin/python scripts/life_review.py --line d-acceptance --event 1
make life ARGS="--line d-baseline compare d-acceptance"
```

The decisions report replays the branch and reconstructs the first requested
number of private views, options, choices, words and reasons. It does not
call a model. Use it to check whose experience a speaker is actually citing.
It checks for literal copies of private phrases and cannot detect all paraphrases.

The roster includes each resident's work, health, stores, relationships, decisions
and activity. A person's experience includes what they witnessed. The event trace
follows only recorded causes. A sequence of private reasons can suggest a longer
connection without proving that each earlier event was necessary. The review also
counts meetings between the same two people for the same purpose, and measures
repeated phrases across all days. Compare that with repetitions within each day
in the ordinary report. Familiar routines can be desirable even when repeated.

In `compare`, numeric deltas subtract the first line from the second. Compare
`changed_experience` for exposure to different learning contexts,
`changed_skill` for ability or technique and `changed_rank` for a level change.
Identical evidence stored at different journal positions does not count as a change.
