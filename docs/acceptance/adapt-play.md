# What changed when a person took over?

**Taking control itself changed the comparison.** Across the eleven cases
with a full year of follow-up, every resident on routine care alone had a
different measured world from the one left autonomous. Against that routine
baseline, a timely intervention changed a measured outcome in eight cases.
Those differences include indirect effects elsewhere in town. They cannot
all be attributed to the intended remedy.

This study uses the seed-42 engine at `5ce8f23` with the updated
`scripts/community_branches.py` study driver. The 48 matched branches used
offline policies. A separate browser trial used both offline policies and
local inference. All names below belong to the simulated world.

After the worker conservation changes at `27cbcc7`, replay again verified
the control, all 48 study branches, the local parent through day 365 and
both 100-turn local stories. The register reproduced exactly. Both offline
browser routes reached identical final state hashes. Rechecking required
zero new model submissions.

## Picking moments before playing them

A fresh two-town control ran for 1,095 days. The driver reconstructed every
day from founding through day 1,095 and verified the complete state,
events and private answers at each checkpoint. Inspecting only monthly
saves in development missed hearings that opened and closed within a few
days. The new scan sees the world on the daily boundary. Shorter windows
can still escape it.

The [register](adapt-play-register.csv) contains 1,699 eligible observations
across 1,336 source events plus 96 exclusions at the final adult-availability
check. A standing invitation can appear on several days and a hearing can
reach many witnesses. Each source event contributes at most one selected
case. `at` is elapsed seconds. `revision` marks the preceding or exact durable
checkpoint. `selected` gives the study number.

Eligibility depends on the kind of opportunity. Examples include an open
hearing where a vote remains available, an unsettled offer, an open claim
or a local warning with an affordable response. The driver checks relevant
access, presence, supplies and time when scanning. Direct evidence such as
a visible stall can qualify without an earlier event. The same uninterrupted
warning counts once per person. Earlier filters remove impossible actions
before the register stage. The file covers only the candidate paths in
`openings`.

The plan went to disk before the first intervention. The deterministic
selection favors underrepresented families of decisions, towns, roles,
actions, dates and residents. Six cases came from each town. No shortage,
challenge to authority or migration passed the screen. No person entered
in the potential-carrier role. Controlled tests separately exercise a
market order after an artificial shortage, carrying water, blocked
deliveries, recall and relocation with consent in
`test_communities_player.py`, `test_communities_authority.py` and
`test_communities_survival.py`. Those controls establish available paths.
Natural use in those missing categories remains open.

## Four histories from each moment

The unentered sibling stayed under autonomous control. Each of the other
three branches handed the same person to a player with routine activity
authorized. One received no further instruction, one received the specified
response, and one received a different response. Each active branch made
one decision. Follow-through still depended on actual time, labor and
further instructions. Nobody automatically took over after a death.

| Case | Elapsed day | Town | Person | Timely | Alternative |
| --- | ---: | --- | --- | --- | --- |
| 1 | 1 | Greyhaven | Ada | Support Ewan’s lease claim | Oppose |
| 2 | 238 | Alderwick | Nara | Accept Rosa’s partnership | Decline |
| 3 | 466 | Alderwick | Ari | Support Nell’s road petition | Oppose |
| 4 | 16 | Greyhaven | Mira | Accept Bess’s visit | Decline |
| 5 | 2 | Alderwick | Bo | Support Giles on the pasture | Oppose |
| 6 | 223 | Greyhaven | Alys | Agree to have a child with Ruan | Decline |
| 7 | 1,017 | Alderwick | Hugh | Support Wren’s road petition | Oppose |
| 8 | 77 | Greyhaven | Mira | Accept Fara’s visit | Decline |
| 9 | 535 | Greyhaven | Hale | Contest Ada’s estate | Give Esme one coin |
| 10 | 762 | Alderwick | Nico | Accept Wren’s shared project | Decline |
| 11 | 208 | Greyhaven | Ruan | Accept Alys’s partnership | Decline |
| 12 | 81 | Alderwick | Odo | Accept Bo’s visit | Decline |

All 48 branches replayed. All 12 unentered siblings matched the full
persisted parent state at their last saved point still covered by the
1,095-day parent. Weather and elapsed time matched across all four arms
at each shared observation. No inference was submitted. The trial does
not measure whether local model choices would survive the same comparison.

The table counts pairs with **at least one difference** among people’s
locations, stores, labor, relationships, households, health, livelihoods,
property, estate rulings, offices, construction, markets and population
outcomes. The comparison ignores text, IDs, random stream cursors, weather,
open business and the fact of having just testified. A difference might
be helpful, harmful or incidental.

| Time since entry | Cases | Routine vs autonomous | Timely vs routine | Alternative vs routine | Timely vs alternative |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two hours | 12 | 0 | 8 | 8 | 8 |
| 7 days | 12 | 11 | 9 | 8 | 9 |
| 30 days | 12 | 12 | 9 | 8 | 9 |
| 90 days | 12 | 12 | 9 | 8 | 9 |
| Next season | 12 | 11 | 9 | 8 | 9 |
| One year | 11 | 11 | 8 | 9 | 9 |

Hugh died of old age on day 1,227 in all four histories. His last shared
scheduled observation was 90 days after entry. The autonomous control
continued beyond his death before its reporting boundary. The underlying
death events give the actual date.

### Inspectable consequences

- Hale challenged Esme on day 535, event 5580 following Ada’s estate
  notice 5568. Ruling 5601 awarded Hale 128 coins on day 538. By day 542
  Hale held 322 coins against 206 on routine care. At one year those
  balances were 216 and 207. The later nine-coin gap includes subsequent
  income and spending.
- Nara’s acceptance and her autonomous life both ended the year partnered
  with Rosa. Routine care alone left both single. In the refusal branch
  Rosa partnered with Jori.
- Nico accepted Wren’s project on day 762. Wren contributed the next day.
  Nico’s work never arrived. The project failed on day 766. Wren’s trust
  in Nico at one year was 1 after acceptance, 21 on routine care and
  19 after declining.
- Both reactions to Ewan’s lease claim in case 1 left the measured
  one-year outcomes equal to routine care. Giving testimony did not
  guarantee a different decision.

## Four automated browser journeys

Each journey used the player page for 100 turns through Chromium. The
operator verified the branch after play. The 390 and 1,280 pixel layouts
were checked for overflow and reviewed visually. The offline pair entered
on elapsed day 1. The local pair used an isolated SQLite backup of
`adapt-42`, replayed through revision 14 on elapsed day 365 and forked as
`adapt-play-year`. Both local entries share state hash prefix
`97325b18b9cc`. These are early-life trials. Playing after 50 years and a
human account of what was legible remain untested on this revision.

| Policy and person | Witnessed events | Blocked attempts | Accepted offers | Replies | Distinct reply texts | Local input / output tokens | Final state prefix |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Offline Kestrel | 185 | 8 | 6 | 10 | 4 | 0 / 0 | `6e4c63ae7311` |
| Offline Bess | 173 | 14 | 3 | 10 | 2 | 0 / 0 | `eee0e8ee89e1` |
| Local Kestrel | 173 | 11 | 6 | 10 | 10 | 1,606 / 188 | `d2127bfd3016` |
| Local Bess | 163 | 16 | 3 | 10 | 9 | 1,547 / 181 | `ecfb3ee439a9` |

The four histories each verified through revision 101. The local pair
submitted 20 requests with zero failures, zero unpriced attempts and
16.398 seconds of recorded model time. These figures cover play only.
The model shared the machine with concurrent work. The dates and starting
conditions differ across modes, so these raw counts cannot isolate a model
effect.

Each character scheduled gathering for one minute later and reloaded the
page. Work started at the appointed time. The player interrupted and
resumed. On both local stories, events 3692, 3694 and 3696 connect the
instruction, start and completion. Gaining two food required two hours
and two units of labor. The same chain appeared in both offline runs.
Each character crossed the pass, spoke with residents and returned.

In local play, Alys accepted Kestrel’s proposal, then each contributed
before completing their project at event 3768. Kestrel could not suspend
the market’s buying authority. Ada accepted Bess’s pledge at event 3743.
Bess had no labor left to honor it when she tried, and the pledge went
unfulfilled at event 3859. Both private grain orders failed, one for lack
of affordable supply or a carrier and one for lack of available labor.
The journeys demonstrate refusal of an unauthorized action, offers that
need consent, a rejected rewrite and its explanation. Neither local route
produced a formal refusal of a social invitation. The matched branches
exercise explicit refusal separately.

Ten unique sentences still allowed shallow play. Ada reused a stock
assurance about rain and supplies. Two speakers referred to the facts
available to them in terms that sounded like instructions. Crowded
schedules caused repeated blocked actions. The script does not adapt
well to depleted working time. These are significant limits on the
experience. A human trial should separately ask when the first warning
made sense, what the person thought they could do and which later
changes they could trace to their own actions.

## Repeat the measurements

From `v4/`, use a new local directory. The first study command registers
the candidates without opening any branches. The second verifies the
same manifest before running them.

```sh
study=$(mktemp -d)
export PYTHONPATH=src
.venv/bin/python -m living_world.societies.communities --home "$study" --line coast init --seed 42
.venv/bin/python -m living_world.societies.communities --home "$study" --line coast run --days 1095
.venv/bin/python scripts/community_branches.py --home "$study" --line coast --prefix adapt-play-42 --list --register "$study/register.csv"
.venv/bin/python scripts/community_branches.py --home "$study" --line coast --prefix adapt-play-42 > "$study/branches.jsonl"
```

The branch report retains the intervention, observations, cost, replay
count and last shared time. Use `--resume` with the same study arguments
after an interrupted run. Keep the directory private. For the browser
commands see the [play guide](../communities-play.md). The local browser
driver used `--through-day 365 --resident Bess --prefix adapt-play-release`.
The results describe automated play. Earlier developmental runs with a
changing schema or a different labor rule were discarded as measurements
and repeated on this engine.
