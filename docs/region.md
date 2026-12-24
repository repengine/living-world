# The regional laboratory

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

Greyhaven and Alderwick share one clock. The experiment asks whether people can have quiet, consequential lives while the player is absent. Each of the sixty people has a private perspective, history, affiliations, daily habits, material situation and review schedule. Organizations do not receive model calls. This is an experimental CLI and private inspector. It is separate from the campaign UI and the version 1 society journal.

## Inspect or reproduce

Work in v4. These commands need no provider.

```sh
make region ARGS="init example"
make region ARGS="run example --until 24"
make region ARGS="replay example"
make region ARGS="report example"
make region ARGS="inspect"
```

Open http://127.0.0.1:8645 and select the branch. The inspector contains spoilers. Select a person under Viewpoint for their bounded perspective, or People for the full internal record. Timeline numbers open the event and its direct consequences. Cause links go backwards. Earlier moves to the prior revision. The Decisions tab separates notifications, intentions and reflection. Usage displays the live allocation only on its own line.

Times in the CLI are absolute elapsed hours. Journal times and activity deadlines are seconds. A half-hour walk and a twelve-hour journey across the region advance everyone. Pass `--village` at initialization for the original thirty alone. Use `--seed` for independent worlds. Saves live in `~/.dnd-engine/v4-lab/region`. Supply `--home` for disposable offline experiments.

```sh
make region ARGS="fork example --to resident"
make region ARGS="enter resident --actor Kit"
make region ARGS="view resident"
make region ARGS="say resident --to Ewan --text 'Could I try the yard tomorrow?'"
make region ARGS="action resident --text authorize"
make region ARGS="wait resident --until 36"
make region ARGS="fork example --to visitor"
make region ARGS="enter visitor --actor Rowan"
PYTHONPATH=src .venv/bin/python -m living_world.societies.region action visitor --text '{"act":"travel","travel":"Keep","intent":"Find the recruiter"}'
```

An existing character retains their knowledge. A newcomer starts at the Inn. Either takes control with standing work disabled. Authorize or withdraw a routine explicitly. An incoming request, arrival or important change can interrupt a wait. The player may pause, resume or cancel their own timed activity through action. Direction accepts a compatible local detail. Branch from an earlier revision to revise history. The separate pause and resume commands control pending simulation work. Offline characters use a deliberately simple test policy. The live repeat has no player and cannot be extended through these commands.

## Who owns each change

1. `state.py` builds fresh data from the authored Greyhaven roster, including its private concerns, partners, contacts, promises, debts and handcart. Alderwick adds the Keep, Crofts, Arcade, Lodge, Forge, Hall and Fair. Initial market floats fund contracted wages and dependent allowances. These opening balances differ from A9.
2. `life.py` charges one meal against one unit of stock and tracks hydration, fatigue, age and illness hourly. At shift end it checks attendance, working time, tools and health. Weather changes yields. Household support, merchant credit, wages, spoilage, market stocks and tool supplies are finite. A person leaving the farm misses shifts. A garrison job needs an adult applicant and a recruiting officer with authority, both at the Keep. Lodging is a separate contract.
3. `views.py` projects the person's own reports, direct observations, duties and visible surroundings. Position numbers are local to the packet. A speaker's claim can be wrong. `events.py` distinguishes what woke someone from which experiences they cited. Private choices and reflection are excluded from other perspectives. An absent observer retains prior knowledge until they see the new fact.
4. `engine.py` takes frozen inputs and collects independent replies before applying changes in stable order. Standing decisions allow long quiet stretches. The initial review clock samples prior routine history with a seeded personal offset. Subsequent horizons range from six hours for urgent matters through one to three days for unease, seven or fourteen for ordinary life and twenty-eight for contentment. Named messages and local changes can interrupt. An eight-decision daily ceiling per person defers cascades. No event count earns a depth score.
5. `social.py` holds requests in transit until delivery. The recipient may decline, counter, ignore or accept. An acknowledged undertaking stays open until work is recorded and the recipient confirms it. Orders require authority and can be refused. The chair may delegate specific powers. A policy needs individual votes reaching quorum. An asset offer checks ownership, custody, presence and price again at acceptance.
6. The physical referee sees local constraints and an attempt. A validated result can establish an ordinary fact. Only consequential uncertainty uses the shared seeded resolver with three precommitted outcomes. A timed task retains its chosen terms and reserved supplies. Completion checks for intervening changes before publishing a new fact. The same site, conditions and request may reuse an ordinary ruling explicitly marked reusable.
7. `archive.py` records input-bound answers before publishing a frame. A retry consumes saved answers. Replay regenerates the tasks, events, seed cursors and snapshots with no provider. `trial.py` shares the established meter, keeps one durable allocation and adds actor and reason for every submitted slot.

## What the tests can establish

Run `make ci` and `PYTHONPATH=src .venv/bin/python scripts/region_soak.py`. The second command uses the same scheduler in memory, discarding event batches daily after checking their links. Five regional years and one village year exercise calendar and resource invariants. The shorter journal runs cover persistence, concurrency and exact replay. A controlled choice in a test demonstrates a possible outcome. It cannot show how likely a person is to choose it.

The model's narrative language remains open. Text screening cannot prove every sentence physically consistent. A statement cannot directly change another person's decisions, balances or custody. The world uses local sites, aggregate stocks, simplified weather and paid shifts. A letter has transit time without a simulated courier itinerary. There is no general legal code or natural-language proof that a completed shift met arbitrary contract terms. Private reviews still depend on authored starting lives and the model's judgment.

## Repeat boundary

B15 is a one-time joint day. The only live entry point is `make region ARGS="repeat --live"`. It pins the seed, two settlements, fixed storage location, role routes and one worker. The original interrupted A9 trial remains separate. Use `make region ARGS="usage"`, `make region ARGS="report greyhaven-alderwick-b15"` and `make region ARGS="replay greyhaven-alderwick-b15"` for readback. Count every provider attempt including invalid replies. Stop at 24 hours, 150 requests, a two-point increase in weekly usage, missing telemetry, reset or integrity failure. No automatic continuation to week, year, scale or play testing.
