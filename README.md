# The Living World

The Living World is a simulation engine for text-based adventure games.
In this single-player game, you can meet the same people at different
points in their lives. Sixty residents share the port of Greyhaven and the
nearby settlement of Alderwick. While you let time pass, they go to work,
look for food, take care of relatives and make agreements with each other.

Choose a day to step into a resident’s life or arrive as a newcomer.
You can return to that day and play as someone else. Each choice starts
a separate branch and leaves the original history intact.

**In development.** The coast is playable in a local browser. The
[roadmap](ROADMAP.md) tracks what still needs work, including survival,
access to supplies and support for other settings. The earlier Veyra and
Far Lantern campaigns are test fixtures.

## Play locally

Use Linux with Make, Python 3.12, uv, Node.js 22 and npm. From the repository
root, install the locked dependencies and start the server.

```sh
make setup
make play
```

Open the library at <http://127.0.0.1:8643>. Use `make play PORT=8743` to
choose another port.

1. Enter a **World title**, leave **Offline policies** selected and choose
   **Create world**. This mode works without a model or account.
2. Open **Let time pass before entering** and advance a day, or join immediately.
3. Choose **Live as a resident** to inherit someone's relationships and duties,
   or **Arrive as a newcomer** to start without local ties. Name the branch.
4. Look in **Notebook** for plans and **Journal** for events you witnessed.
   Use **Branches** to bookmark a revision or try another path.

**Private local model** requires a separately installed local provider.
An interrupted decision stays pending for retry. There is no paid fallback.

## Save and replay

The library defaults to `~/.living-world/campaigns/worlds.sqlite3`.
Set `LIVING_WORLD_HOME` to choose a different data directory. Stop the
server before backing up the whole directory. Run `make replay` with
the same environment to verify stories offline.

Keep histories private. This project starts with an empty library and
doesn't import saves from the earlier D&D project. Use a matching build
and a separate copy of the data to revisit older worlds.

## Development

Install Chromium once for browser checks, then run the offline suite.

```sh
(cd web && npx playwright install --with-deps --only-shell chromium)
make ci
```

The [development guide](docs/development.md) covers focused tests, the
commit hook and offline replay. Read the [engineering rules](AGENTS.md)
and [design](DESIGN.md) before making changes. The [architecture map](docs/architecture.md)
traces execution. The [capability register](docs/capabilities.md) distinguishes
demonstrated behavior from open questions. The [engineering record](docs/acceptance/consolidation.md)
preserves the evidence and identifies revisions from the original project.

## Private research

The research CLI shares the simulation, clock and journal. Its histories
stay off the player’s shelf. The separate read-only inspector can expose
private information. To try a fresh offline history in a temporary directory,
run the following in a separate shell.

```sh
export LIVING_WORLD_HOME="$(mktemp -d)"
make community ARGS="--line coast-demo init"
make community ARGS="--line coast-demo run --days 30"
make community ARGS="--line coast-demo play"
```

Open the research player at <http://127.0.0.1:8651/>. The demo uses offline
policies. Stop the server with Ctrl+C.
