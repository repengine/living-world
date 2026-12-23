# The Living World

Live in a place that keeps changing when you leave. In Veyra, the pilots have brought six ships back to a city that insured nine. Take up shipbuilding, follow the paperwork, or ignore the fleet and get to know your neighbours. Far Lantern moves the same game to an orbital station.

## Play the communities experiment

The [fifth pass](COMMUNITIES.md) runs as its own game. Greyhaven and Alderwick
can develop without a player. Join an existing resident or arrive as a newcomer
at a saved date. The [player guide](docs/communities-play.md) covers starting
a new history, personal watches, time, work and interventions.
The [50-year review](docs/acceptance/communities.md) includes a playable
food shortage, three generational histories and the results of entering
as a visitor or resident.

With the project installed, run these commands in `v4/` to try a fresh offline
campaign. Choose another name if you have already used `coast-demo`.

```sh
make community ARGS="--line coast-demo init"
make community ARGS="--line coast-demo run --days 30"
make community ARGS="--line coast-demo play"
```

Open `http://127.0.0.1:8651/`. The demo uses policies and simple replies. A
world created with `init --local` uses the verified local model and never
contacts a subscription service. Its private inspector is separate from play.

## Start playing

Use Python 3.12, uv, Node 22 and npm. From the repository root, run the following commands.

```sh
cd v4
make setup
make play
```

Open http://127.0.0.1:8643. Later launches need only `make play` from this directory. The server binds to loopback. To choose another port, run `make play PORT=8743`. Stop the server with Ctrl+C.

Choose a setting, name your character and describe a background. **Preview campaign** shows the public situation. **Enter** starts your timeline. **Revise** returns to setup. The game saves after each accepted turn. Click **The Living World** at the top to return to your campaigns.

## Choose the voices

The first launch uses **Local rules**. Both authored worlds work offline with short commands and brief event descriptions. For the full prose experience, open **Storytellers** before entering a world or **Settings** in the notebook. Select a signed-in Codex or Claude Code subscription model for **Default**. Check **Choose by role** for individual overrides and effort. Save changes made in Settings.

- The Interpreter handles free-form actions. Character answers dialogue and chooses residents’ activities. Faction makes institutional decisions. Director, Narrator and Critic shape the prose. The separate Story Guide offers private advice.
- For **Custom**, set the Architect or Default model. Use a premise or the guided interview. The creator drafts places, households, ambitions, institutions and a hidden conflict. The Architect checks for contradictions and can correct named residents once before another review. Review the spoiler-safe introduction before entering.
- A model assigned to Character can make several calls per fictional day. A month can use hundreds. Try a single day first. **Pause** lets in-flight work finish. **Resume** reuses saved answers after an interruption. A subscription failure leaves work pending. There is no automatic switch to a paid API.
- The installed clients determine model availability. A listed model may still require sign-in. Restart the server after changing a client installation. Selecting a subscription model sends the relevant fictional context to that client.

## A first evening in Veyra

1. Select Iria under **Scene**. Ask “Which of those ships was due first?” in **Dialogue**. Then tell her “I promise to come back for supper.”
2. Choose **Action**. Try `go Anchor House`, then `go Red Quay`. Select Iria and say “Hello” in Dialogue. Read your obligation under **Journal**. Use `fulfill` in Action when you keep your word.
3. Try `work`, `train` or `project Repair the nets`. Select a person and use `send Could we meet?` to write a letter. In **Time**, enter `3 days`. Incoming letters and appointments can interrupt a wait. Check **World** for routes, posted shifts and institutions.
4. Open **Saves** and bookmark a turn. Choose a saved turn to branch. The original timeline stays in the campaign list. **Commands** contains more examples. Enter sends a turn and Shift+Enter adds a line.

Return a month later and ask someone “How have you been?” Their work may have changed a place you know. Try **People** to share a meal, ask for an apprenticeship or borrow money. **Possessions** lists the balance and lets you repay it in person. An injury can interrupt lessons and shifts.

## On Far Lantern

Speak with Kit about repairs. Follow the route from Dock Nine to Crew Mess and then the Air Plant. Use your thermal scan under **Character**. Decide whether to present the inspection in **Scene**. The hearing takes eight unpaid hours. You can also leave the dock union to settle matters while you follow the missing tender.

## Agency and consequences

An ordinary attempt follows the rules. Significant uncertainty uses one seeded check. Click the compact result to read the log. In **Direction**, explicitly establish a compatible new outcome such as “I lose the duel and wash ashore.” Names, routes, custody and established history constrain what is possible. To change an earlier event, branch before it.

Fights can leave you unable to work. Use `treat` and allow time to recover. An untreated severe wound can cause permanent impairment. A lethal duel requires explicit confirmation. If your character dies, conclude, return to a prior turn, or continue as a known living person with their own memories.

The story opens at the latest turn. **Read earlier turns** loads 40 more at a time. You can also do this from Chronicle, Mechanics and Saves. Gallery accepts PNG, JPEG and WebP pictures up to one million bytes for the current protagonist and timeline.

## Data and verification

V4 uses `~/.dnd-engine/v4/world.sqlite3`. Set `LIVING_WORLD_HOME` before launching for a separate data directory. Keep this directory private. It contains hidden history and accepted model responses. Stop the server before copying the directory for backup. Gallery pictures stay in this browser. V4 does not load or modify earlier campaigns.

Run `make replay` to check local timelines offline. For a clean test installation, run `(cd web && npx playwright install --only-shell chromium)` once, then `make ci`. The automated suite uses disposable data. See [verification and limitations](docs/acceptance/results.md), [the roadmap](ROADMAP.md), [design goals](docs/vision.md), [architecture](docs/architecture.md), [development](docs/development.md) and [working agreements](AGENTS.md).

## Autonomous society laboratory

The separate [Greyhaven prototype](docs/society-lab.md) includes a playerless clock, replayable decisions, a read-only inspector and the [Luna pilot report](docs/acceptance/luna-pilot.md). See [A-series milestones](SOCIETIES.md) for the live review gate.

The [autonomous life laboratory](docs/life.md) runs a fresh two-settlement world with
individual private decisions, a local model comparison, browser play and a separate inspector.
