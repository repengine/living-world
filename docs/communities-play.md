# Playing a community

You can enter Greyhaven as someone new or pick up a resident's existing life.
Each starts a separate story on the day you chose. The earlier history remains
available for another visit.

## Open a world

From `v4/`, after the usual project setup, this makes a two-town offline world,
advances it one day without a player and starts the browser.

```sh
make community ARGS="--line first-coast init --seed 42"
make community ARGS="--line first-coast run --days 1"
make community ARGS="--line first-coast play"
```

Open the local player at `http://127.0.0.1:8651/`. Pick a new story name such as
`first-winter`. A newcomer needs an unused name in letters. A resident keeps
their possessions, debts, relationships and memories. Save names are unique.
If the world already exists, use just the last command. The `--days` argument
sets an absolute day measured from founding.

The default uses offline policies and a limited set of stock replies. For
inference, start the [local model](acceptance/life-models.md) and initialize a
**separate** world with `init --local`. Entry inherits the world's mode. No
subscription service is involved. If local inference stops, restore the
configured service and choose **Resume turn**. During creation of a history
with no player, use `run --resume` on that history instead. The browser never
silently changes a local game to the offline policy.

## Take a turn

Type a response. **Things to try** fills in an attempt for you to edit. Choose
someone under **Nearby** to address them directly. Press **Continue** or
Ctrl+Enter (⌘+Enter on Mac) to submit. Nothing advances while you read.

| Mode | Example | What it does |
| --- | --- | --- |
| Act | `walk to Market`, `buy 2 food`, `work gather` | Tries an action. Access, materials, time and costs matter. |
| Speak | `What work keeps you busiest these days?` | Gives the selected listener a chance to respond. A claim can be wrong. |
| Ask | `What do I owe?`, `What are the market prices?` | Checks your information without moving the clock. |
| Wait | `3 hours`, `until morning`, `continue` | Waits until the target or an interruption. Continue finishes an interrupted wait. |
| Direction | `I intend to make a living from fishing` | Sets your intention. Past events can change only on another branch. |
| Watch | `shortage`, `food`, `clear` | Pauses on matching events you can observe. Clear removes all watches. |
| Standing order | `in 2 hours, eat`, `cancel orders` | Schedules a specific attempt or cancels outstanding orders. |

To try helping a neighbor, speak with them first. Then use **Act** to
`pledge 1 food Ada` if Ada is here. Check for a reply later. If she accepts,
`fulfill Ada` attempts the transfer. A promise alone moves no food. You can also
`record I want to ask Ada what became of the catch` in your notebook.

Before a long wait, consider **Standing order** with `authorize routines`.
Your character can then carry out ordinary work and look after meals. Use
`revoke routines` to resume direct control. Watch the scene for hunger,
unfinished tasks and danger. `interrupt` suspends ongoing work, `resume`
takes it up again and `cancel` stops the current attempt. On the road you
can `turn back`. Waiting through danger can have lasting consequences.

The action vocabulary is bounded. For an unfamiliar description the local
interpreter may suggest a familiar action or ask for clarification. A sentence
cannot create a resource, settle someone else's choice or force a success.
The current listening range covers residents available in the same town.
The two latest observations appear with the scene. **Journal** goes further
back through what your character witnessed. Expand a resolved check for its
inputs, dice, result and effect. **Notebook** collects possessions, records,
memories, commitments and instructions.

## Keep a different history

**Branches** creates a separate story from the chosen saved revision. A stale
tab gets an error and keeps its draft for review. After death you can end the
story, branch earlier or name a living resident to continue on another branch.

The browser lists branches opened during this server session. To return after
restarting, stop the server and reopen your saved story by name.

```sh
make community ARGS="lines"
make community ARGS="--line first-winter play"
```

Saves live in `~/.dnd-engine/v4-lab/communities/generations.sqlite3` by
default. Pass `--home PATH` before the command to isolate a lab. Keep saves,
screenshots and private decision records out of version control.

## Inspect with spoilers

The research inspector at `http://127.0.0.1:8652/` is read-only and runs
separately. Only use it when you want to see what happened beyond the player's
view. **Timeline** links events to their causes. **People** shows each
resident's condition, relationships, private record and recent viewpoint.
**Economy** and **Institutions** expose the underlying accounts. **Usage**
reports the selected branch's local work. The browser assumes one trusted
person on the local machine. Keep both servers on loopback.

```sh
make community ARGS="--line first-winter inspect"
make community ARGS="--line first-winter report"
make community ARGS="--line first-winter replay"
```

## Reproduce the browser trials

With the project's Playwright Chromium installed, run these commands from
`v4/`. The quick check takes six turns per character. The full offline control
takes 100 each and replays both histories. The control removes the temporary
world on success and prints its path for diagnosis on failure.

```sh
node web/communities.mjs --quick
node web/communities.mjs --shots /tmp/community-shots
```

Use the local trial only on a completed 50-year history. Choose an available
adult from that history for `RESIDENT`. Keep the original model running and
give the two new branches a fresh prefix. This retains both stories locally.

```sh
node web/communities.mjs --local-history --line e-generations --resident "$RESIDENT" --prefix e-play
```

The driver submits through the browser and chooses people and opportunities
from the player's controls. It checks phone and desktop widths, stale tabs,
a refused rewrite, personal notes, outbound and return journeys, speech,
journal paging, the unchanged parent and offline replay. It prints turn
counts, witnessed events, repeated replies and local costs. A blocked in-world
attempt counts as a turn when the story records it. An invalid submission,
a stale tab or an entry form adds no turn. The trials exercise a planned
route through the game. They cannot establish how convincing an unscripted
conversation feels.
