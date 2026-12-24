# Greyhaven and Alderwick

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

The third regional experiment starts with sixty people in nineteen homes. Each adult has a trade, a pension or a role at home. Younger people have school, work or chores. The opening describes past ties and obligations. It contains no invented simulation log. The first live day is the beginning of the proposed month. See the [measured results](acceptance/living-day1.md).

## Running the lab

Use these commands from v4. Examples create separate local offline experiments.

```sh
make living ARGS="init coast --village"
make living ARGS="init quiet --policy routines"
make living ARGS="init meetings --policy contact"
make living ARGS="init town"
make living ARGS="run quiet --until 24"
make living ARGS="run meetings --until 24"
make living ARGS="run town --until 24 --workers 4"
make living ARGS="compare meetings --to town"
make living ARGS="life town --actor Giles"
make living ARGS="social town --actor Kit"
make living ARGS="economy town --actor Bess"
make living ARGS="view town --actor Ewan"
make living ARGS="report town"
make living ARGS="replay town"
make living ARGS="inspect"
```

Open the inspector at http://127.0.0.1:8646 on the same machine. It exposes private records and spoilers. Follow a decision to its causes and immediate consequences, inspect a particular day or compare private interpretations. Viewpoint shows the evidence a particular person can use. The other tabs are for investigators. The usage tab covers the whole allocation even at an earlier world revision.

The default local root is ~/.dnd-engine/v4-lab. The living journal and the C20 meter are separate SQLite files. No other game reads them. The CLI accepts an alternative --home for testing. The live runner has one fixed root, history, model route, worker, seed and time limit. A resumed attempt shares its previous meter. There is no live advance command for a player or for day two.

## Entering an offline branch

```sh
make living ARGS="fork town --to stranger"
make living ARGS="fork town --to local"
make living ARGS="enter stranger --actor Rowan"
make living ARGS="enter local --actor Kit"
make living ARGS="play local --text 'go to Quay'"
make living ARGS="wait local --until 25"
make living ARGS="view local"
make living ARGS="play stranger --text 'eat'"
```

Times are absolute hours from the start. Waiting can stop early on a personal interruption. A person chosen by the player no longer receives private character calls. Use the authorize or withdraw command to control automatic routines. Use play with “say to NAME: words”, “go to PLACE”, rest, work, eat, repair, return or activity pause, resume and cancel. The action command also accepts a JSON Thought. Direction is separate. Rewriting history requires a fork. The lab renders local observations and compact resolved checks. The offline physical fixture only handles chalk marks. There is no live free-form campaign interface here.

## What happens at a boundary

1. The scheduler advances to a shift, delivery, reply, completion or requested time. A commute occupies half an hour and intertown travel takes twelve hours. A person on the road cannot be in a local conversation.
2. A named person may execute a standing instruction. Work requires elapsed time, working tools, a site and any required inputs. A new hull takes two seasoned oak shifts. Maintaining an old boat consumes boards. Harvest depends on planting, weather, plot size and work. Shops pay wages from finite accounts. Service professions have simpler shifts. Exports, orders and shipments use actual stock, cash and transit time. Households can share board, owe rent or keep separate purses.
3. A common workplace, supper or visit creates contact. A trace of shared time is distinct from an impression, agreement or claim of friendship. Review timing, visible opportunities, plans and incoming requests can call a person. A group never gets a turn. A private prompt includes their resources, recurring experience, source-attributed observations and personally relevant beliefs. It omits engine event numbers. Statements and beliefs can be wrong.
4. Freeze inputs for simultaneously ready people. Gather independent decisions with one to four offline workers. Every meaningful live contribution has one owner and one private model request, with separately counted repairs. Apply decisions in stable order. Each new spoken response takes two simulated minutes. A person can ignore someone, refuse, counter, end a conversation or invite a response. Only addressed listeners and intentional public witnesses receive speech. A private change of mind needs an information path to reach others.
5. Recheck time, ownership, consent, price and resources. Typed proposals cover hard transactions. The physical referee can propose ordinary local facts and bind stakes. The engine owns costs, outcomes of uncertain checks, commitments and all changes to physical state. New work has to finish. A promise alone produces no goods.
6. Append events, accepted decisions, causes, time and digest. Snapshot every twelfth boundary and at command completion. To read an intermediate boundary restore the preceding snapshot and replay the intervening frames. Pending decisions are saved separately before publication. Use pause and resume for offline work. A failed live audit requires investigation.

## Interpreting the results

Routines runs without social contact logging or model decisions. Contact adds encounters. Full adds individual decisions, using a deterministic test double unless the specifically metered experiment is running. The double continues ordinary work and acknowledges messages. Delegating a decision to it cannot establish good characterization. Timed opportunities, shared work counters, inferred preferences and signed agreements are separate measures. A credible long friendship requires later choices informed by the relationship.

The economy has fixed opening work contracts, a small set of production recipes, simplified price changes and bounded external supply. Tool ownership, work access and physical custody are separate. Hired help can establish collaboration, but bespoke contracts still need later decisions to actually do the work. Markets can hold excess stocks while an individual goes hungry. Long absence tests check conservation and continuity. They cannot validate the social plausibility of a month of live choices.

## Reviewing the measured day

The following commands are readbacks. The review script compares the live head with an independent offline control at the same elapsed second. It verifies every saved response and reconstructs the evidence visible at decision time. Keep the inspector and review output private.

```sh
make living ARGS="report greyhaven-alderwick-c20"
make living ARGS="replay greyhaven-alderwick-c20"
make living ARGS="usage"
PYTHONPATH=src .venv/bin/python scripts/living_review.py
```

One person can make several decisions. A private contribution can be rejected on formatting, blocked at execution or heard but left unanswered. The usage command counts all attempts, including repairs, and the report counts published replies. A pending batch may contain metered replies outside the published history. Keep the entire lab directory together, including database sidecars, when preserving the experiment.
