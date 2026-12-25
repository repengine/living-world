# The Living World

Start a history in Greyhaven and Alderwick. The sixty residents can live
without a player. Choose a date, take up a resident’s life or arrive as a
newcomer. Create another story from the same date to try a different choice.

## Repository split

This directory preserves the D&D checkout at the split. The standalone
`living-world` repository starts with its own history, runs these commands
from the repository root and stores new worlds under `~/.living-world`.
The instructions and save location below apply to this original checkout.
Keep each build’s data separate.

## Play

Use Python 3.12, uv, Node 22 and npm. From `v4/` run

```sh
make setup
make play
```

Open http://127.0.0.1:8643. Use `make play PORT=8743` to change ports.
Choose **Offline policies** for a reproducible world without a model.
**Private local model** requires the local provider. A failure leaves the
turn pending. No paid fallback is used.

Give the world a title, create it, then use **Let time pass before entering**
or join immediately. Choose **Library** to resume a different story,
**Notebook** to review your plans, **Journal** for witnessed history, and
**Branches** to bookmark a revision or try another path.
See the [roadmap](ROADMAP.md) for the transfer of the other settings,
generation and presentation. Veyra and Far Lantern are still first playable fixtures.

## Data and verification

The library lives under `~/.dnd-engine/v4/campaigns/worlds.sqlite3`.
Set `LIVING_WORLD_HOME` for a separate root. Stop the server before
backing up the whole directory. Keep it private. Older histories require
their original Git revision and data directory. Use fresh worlds here.

Run `make replay` to reconstruct library stories offline. For a clean test
installation run `(cd web && npx playwright install --only-shell chromium)`
once, then `make ci`.

## Working on One Living World

Read the [engineering rules](AGENTS.md), [full design](DESIGN.md) and
[active roadmap](ROADMAP.md). The [architecture map](docs/architecture.md)
traces current execution paths. The [capability register](docs/capabilities.md)
separates demonstrated behavior from open work. See [development and checks](docs/development.md)
and the [engineering record](docs/acceptance/consolidation.md). Earlier plans
and reports preserve the history of the experiments.

## Private research

The research CLI uses the same world, clock and journal. Its histories
stay off the player’s shelf. The read-only inspector can expose private
information. Start an explicitly selected history for a study as follows.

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

The [archive index](docs/acceptance/consolidation.md) identifies the earlier
50-year experiment. Reproduce it using its recorded revision.
