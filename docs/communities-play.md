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

### Play from an existing history

For a local history you created with the current build, start the model in
one terminal, then start the game in a second terminal. Both commands use the
`v4/` working directory. The first verifies the cached artifacts before serving.

```sh
PYTHONPATH=src .venv/bin/python scripts/life_models_setup.py serve
```

```sh
make community ARGS="--line first-coast play"
```

Open **Choose a different date** to preview a day since founding. The game
reconstructs the selected day from a checkpoint and recorded decisions.
The people available reflect that date. The first day is day zero. Saved player branches
can have much finer time resolution than the founding history. Choose a
fresh branch name to begin. The final date and history stay intact.

The older `e-generations` history and [Anya's grain crisis](acceptance/community-grain.md)
belong to revision `a447bdc`. Keep that database separate. Fresh worlds use
format 6 and will develop their own opportunities.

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

An instruction like `in 1 minute, work gather` sets the **start** of work.
The gathering itself takes time. Being on the road or already working when
it falls due can cost the opportunity. An interruption keeps the remaining
work on your branch. A long interrupted wait remembers its original
deadline. Use **Wait** with `continue` to keep going.

The action vocabulary is bounded. For an unfamiliar description the local
interpreter may suggest a familiar action or ask for clarification. A sentence
cannot create a resource, settle someone else's choice or force a success.
The current listening range covers residents available in the same town.
The two latest observations appear with the scene. **Journal** goes further
back through what your character witnessed. Expand a resolved check for its
inputs, dice, result and effect. **Notebook** collects possessions, records,
memories, commitments and instructions.

New local conversations can draw on a witnessed request, a dated family
memory or the speaker's occupation. The speaker can share a detail, ask
for clarification or decline. Casual speech can still include inaccurate
claims. Check a request in your notebook before acting on it.

## Intervene while there is time

A resident's own aims, obligations and past experience remain in their
notebook when you take over. Your choices can diverge from those aims.
An urgent observation pauses time. You can act, ask for details or continue
the wait. The world keeps its original deadlines.

| What you observe | Examples of what you can do |
| --- | --- |
| A neighbor asks for two portions | `answer 1 food Mira` gives one portion now. `volunteer Mira` creates a promise. `refuse Mira` declines it. Replace Mira with the actual name. The request lasts 18 hours. |
| Your relief claim passed but the treasury could not pay | Try `request 1 food Bess` with someone nearby. If an earlier request is still open, wait for its result. You choose whom to ask next. |
| A contested inheritance | Ask about your estate. Use `contest Vera` within thirty days as a local competing claimant. The hearing can redistribute remaining coins. |
| Loose shingles | Ask about the roof. `buy 1 boards`, then `repair roof` before rain spoils supplies. Two wood also work. |
| Grain stocks falling | Ask “How much grain is left?” The market delegate can use `reserve grain` to buy supplies for up to thirty days or `reserve cancel` to stop future purchases. Others can `petition grain`. |
| A shortage at the spring | Ask about water. `petition water` requests priority for drinking. With authority, `reserve water` enacts it and `reserve abolish` restores open access. This can reduce grazing, cooking or crop yields where those tasks use water. |
| Your neighbor cannot get water | `carry water` fills your jar. `carry water Mira` brings a drink to Mira if accessible. A journey or job may use the hours you need. |
| The market has stopped buying | Ask about stocks. The delegate can `reserve trade` or `reserve suspend`. A neighbor can `petition supply Mira` when Mira is the delegate, `petition accounts` or `petition delegate Hugh`. A nominee can decline. |
| Ready meals but no money | If you hold the market appointment, `reserve share` lets the market offer up to one portion in eight to residents who have exhausted other options. Use `reserve hold` to withdraw that offer. Check food stocks later to see how much remains. |
| A public hearing | `support Giles` or `oppose Giles` before the announced time. Inspection of a local document such as `inspect pasture` may supply evidence. |
| The boat needs a new skipper | `nominate Ruan` as the current commander or an experienced fisher. The incumbent and nominee both need to agree. |
| A threat or muster | `defend`, `strike Hugh`, `parley`, `yield` or `withdraw` when in reach. Another person may strike while you wait. Guards can refuse to muster and hunger can end a march. |
| A suspicious withdrawal | `audit` inspects the books. A witness can `denounce Ada` and the local office holder can act on evidence. A second witness repeating the same account cannot secure another sentence for it. |

For more options, see the [economy guide](communities-economy.md) and
[family and cooperation guide](communities-kin.md). Heard claims can be
wrong. Use **Act** for commitments and transfers. A spoken answer alone
cannot settle a transaction.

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

For a local trial, use a completed history with no pending work. Choose an
available adult with time for a gathering shift. Keep the model running
and give the two new stories a fresh prefix. The example below uses a
history stopped on day 365. For the full 50-year study omit `--through-day`.
The driver verifies the actual date against the requested one.

```sh
node web/communities.mjs --local-history --line adapt-42 --through-day 365 --resident Bess --prefix adapt-play
```

The driver submits through the browser and chooses people and opportunities
from the player's controls. It checks phone and desktop widths, stale tabs,
a refused rewrite, reloading a scheduled order, interrupted work and its
physical result, personal notes, outbound and return journeys, speech,
journal paging, the unchanged parent and offline replay. It prints turn
counts, witnessed events, repeated replies and local costs. A blocked in-world
attempt counts as a turn when the story records it. An invalid submission,
a stale tab or an entry form adds no turn. The trials exercise a planned
route through the game. They cannot establish how convincing an unscripted
conversation feels.
