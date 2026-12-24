# Making a living in the two settlements

The coast setting starts from named households, usable equipment, cultivated land and existing winter stores. For the first spring, last year's grain is already in storage. Every later crop must be planted, tended and harvested. A poor crop can leave a household hungry months after the work that failed.

An inquiry about the pantry reports how many portions you can withdraw at home. It excludes protected food and portions already set aside. At the landing, ask about grain before ordering. A full route can reopen with the next departure day or a cancellation. Check posted prices at the stalls.

The local routes in your notebook include nearby signs and destinations
listed where you are. A walk may involve several paths. A closure or loss
of permission can leave you at the last place you reached. If a household
member sets out for water, check whether they have returned. Water still
on the road is unavailable to those at home. Residents can go to the stalls
to check jobs or food. A journey can be worthwhile even if the offer is
gone by the time they arrive.

## Try it in play

Choose an adult with time, supplies and a suitable local partner where needed. A first paid shift in a person's occupation uses the local market's stock and pays a wage. Private work draws from the worker's own stock. Choose the account explicitly with `work private build`, `work paid build` or `work voluntary build`. Voluntary work contributes the boards to the market without a wage. It needs permission to use the supplies. Paid shifts need a standing offer and a free daily place on the payroll. On a signed hire the output goes to the person paying. A request may fail if circumstances change before completion.

| Example action | Consequence to look for |
| --- | --- |
| `apply watch`, `withdrawal`, `quit watch` | File at the council, withdraw a pending application or leave a post. A vacancy needs a funded mandate. The two-day application can lapse. |
| `appoint Ari`, `reject Ari` | As the authorized recipient, return an answer to the applicant. An appointment pays only for actual shifts. |
| `buy 3 grain`, `buy 1 fuel`, `work hearth` | Use water and fuel to cook privately. Earlier steps can fill only part of an order. |
| `work gather`, `work fish`, `work chop` | Draw on local stocks. A storm rules out fishing. Untrained people can work at a disadvantage. |
| `store 2 food`, `retrieve 1 food` | Check pooled pantry access, delegated authority and the protected reserve. |
| `provide 2 food Effie` | As a guardian, hand over held portions in one minute or collect the missing portions with your own money in an hour. |
| `pack 3 food`, `pack 2 food Effie` | Spend two hours packing at the stall in exchange for up to three available portions for yourself or your ward. An active hiring mandate is required. |
| `swap 2 food` | Trade up to two measures of your own grain for two ready portions at the stall. Allow one hour. |
| `redeem 2 food`, `redeem 2 food Effie` | Collect meals using your outstanding market pay. The amount in use cannot be paid twice. |
| `eat 3`, `ration 2` | Eat from inventory now or change a standing ration. Lowering the ration leaves ordinary nutritional requirements unchanged. |
| `buy 1 boards`, `repair roof` | Use a board and two hours of effort to protect a damaged home. A patch with two wood is less durable. |
| `salvage Jon plough for Dain tools` | As Jon, sacrifice a plough to patch Dain's damaged equipment if authorized. A new shared replacement costs local materials. |
| `repair Vera plough` | As Vera, restore damaged equipment. Parts, scrap and timber give different results. |
| `study repair Iona` | Ask a more skilled neighbor to teach. An agreement occupies both people for an hour. You can cancel before completion. |
| `teach build Bran`, `experiment build` | As an experienced builder, offer instruction or spend time and wood testing an improvement. |
| `give 1 food Vera`, `barter 4 grain:wool Vera` | Give up actual goods or offer an exchange at the local relative price, subject to the other person's reserve and willingness. |
| `lend 4 Vera`, `repay 4 Jon` | An adult short of cash may accept credit due in seven days. A missed payment can damage trust. |
| `hire 6 mine Odo` | In Alderwick, offer six coins for a shift tomorrow. Ore goes to the employer. A completed shift can leave wages unpaid. |
| `ship 3 boards Alderwick` | In Greyhaven, sell a lot to the inland market if purchasing power and road capacity permit. |

## What can run short

**Land and water.** Greyhaven has coastal fishing, a harbor, woods and limited farmland. Alderwick has more arable strips, a river fishery and larger ore seams. Both draw on springs, pasture, herds and uncultivated food. Biological recovery depends on remaining stock, season and weather. Ore is finite. Seasonal labor competes with other work. Rain reduces irrigation, and untreated soil loses productivity. Harvests yield grain and straw. A share goes to the owner and the market reserves seed before grain can be sold or milled. Crops left at the first winter freeze are lost.

**Shelter.** In edition E2 a storm costs an occupied roof one point of condition. Residents present in town see loose shingles at four points and get an urgent warning when the roof starts leaking. Only subsequent rain or storms damage stored meals and reduce available labor. A willing adult may buy timber and undertake repairs if enough money remains for other needs. An earlier patch can prevent the loss. Skill and material affect the repair's life. Edition E1 retains the earlier behavior.

**Skills and equipment.** One work context supplies learning credit at most twice. Further progress needs difficult or different feedback, with a ceiling influenced by aptitude. A lesson occupies both teacher and pupil for an hour. Each loses one working hour on completion. See the [execution rules](execution.md). A pupil cannot advance above the teacher through instruction. A trial consumes a sample even on failure. A repeatable improvement can raise effective skill and pass to a proficient pupil. Methods are defined for particular operations. The experiment does not simulate arbitrary inventions.

**Money and meals.** Posted prices respond to stocks, unmet funded orders and currency issuance. A short purse can leave a worker or pensioner with a named claim. An unpaid worker can accept meals against market arrears, including for a dependent. Households differ in pooling, rent, members' commitments and authority over common stock. A person short of food may seek household support, forage, exchange time or grain for meals, or receive relief if funded. A smaller hearth draws labor away from other uses. Failed relief can cause lasting harm. A personal warning precedes damage from continued deprivation. A deceased worker's claims pass with the estate when possible. Obligations that lapse are counted separately.

**Distance.** Each market's delegate can order specific goods every four days under a standing mandate. Paid consignments leave the source immediately and remain in transit until delivery or spoilage. The road usually needs one day. The outside journey takes three or five days depending on origin. Weather can add two days. A closure can affect one good or the entire route. Perishable shipments more than four days old can be lost. Outside stock, demand and money are finite. A buyer pays any toll into the originating treasury.

## Reproduce the matched freight controls

From `v4/`, run this offline probe. Each row starts a fresh regional history. Only the named goods are blocked. The route stays available for other goods subject to ordinary weather.

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from living_world.domain.state import DAY
from living_world.settings.coast import opening
from living_world.simulation import clock

for denied in ((), ("parts",), ("flour",), ("parts", "flour")):
    w = opening(42, True)
    w.blocked = {good: 34 for good in denied}
    clock.advance(w, 33 * DAY)
    w.check()
    e = w.economy
    print(denied, e.work.get("grind", 0), e.work.get("repair", 0), e.work.get("build", 0),
          e.deliveries.get("parts", 0), e.deliveries.get("flour", 0),
          e.missed_meals, e.hunger_deaths)
PY
```

### Historical E2 results

The original E2 checkpoint produced the following offline results. Use them only with that revision. The current probe exercises changed rules.

| Denied | Grinding hours | Repair hours | Building hours | Parts delivered | Flour delivered | Missed portions | Deprivation deaths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 103 | 124 | 376 | 33 | 375 | 0 | 0 |
| Parts | 103 | 232 | 336 | 0 | 375 | 0 | 0 |
| Flour | 169 | 112 | 380 | 61 | 0 | 0 | 0 |
| Both | 164 | 232 | 336 | 0 | 0 | 0 | 0 |

The closures interact. Extra repair and milling took time during a month with ample starting grain. This result alone says little about winter survival. Longer E1 development controls exposed both insufficient purchasing power and harvest shortfalls as populations grew. A regional headcount can conceal the near loss of one town.

## Inspect and verify

Use `economy.market(w, town)` for stock, prices, bids, shortages, production, losses, alternatives, wages and reserves. `economy.report(w)` includes the wider balances and transit. These are research views. A character does not automatically know their contents. Repeated actions accumulate by worker, task and market. The event log records exceptional changes and direct actions. The daily labor allowance is an effort budget, separate from a command's elapsed time.

`w.check()` compares holdings across all purses, treasuries, stores, outside accounts and cargo with opening balances plus declared additions and production, less consumption and recorded losses. It checks arrears against named creditors, tool condition, land limits and natural stock balances. Run `.venv/bin/python -m pytest tests/test_communities_economy.py -q` for the deterministic checks. Prices use a bounded shortage rule. A town has one clearing market, and transport capacity is modeled by lane without simulating each external worker.

## A merchant's standing order

A local market delegate may sign `reserve grain` or stop future purchases
with `reserve cancel`. Any resident can `petition grain`. A successful
hearing can authorize public relief under its recorded terms. The market's
own funds require the delegate's authority. A job mandate for ordinary trade
is independent of decisions to donate or join a shared pantry. Taking
over the delegate suspends automatic purchasing until you sign an order.

Allow one hour at the landing per 36 units, including a partial load.
Stock, space and coins stay reserved until departure. The delegate has
to be available for each handling shift. An active instruction can cover
at most thirty daily purchases. Its target is four
times the market's daily food target, measured in grain. Each day the merchant
deducts stock and inbound grain, limits the lot by affordability, the outside
store and remaining transport capacity, and pays the ordinary import price
plus tolls from the market purse at departure. The order has priority over
ordinary outside freight. Cancelling a pending shift frees the reserves.
Goods already dispatched arrive at the time of day they left. Delivery still takes at least three days on the coast or five inland.
A block can prevent purchase or hold a lot on the road. Cancelling leaves
paid cargo in transit. Travel or custody suspends purchasing. Loss of office,
moving away or death ends the order.

In normal play and autonomous histories, the delegate can
consider the order independently. The merchant observes the local shortfall,
personal priorities, reserve target, cost bounds and uncertainty about
delivery. A different merchant, exhaustion of stock, restored supplies or
a change in ability to afford a full shipment can change the decision.
A stable deficit does not trigger another model call each day. A merchant
controlled by the player keeps the decision. The [summer shortage experiment](acceptance/community-grain.md)
documents the earlier experiment on revision `a447bdc`.

## Who gets unsold food

Ordinary trade and voluntary relief have separate permissions. After wages,
household help, barter, extra work and treasury purchases, a resident may
still be hungry. A willing market delegate can offer up to one in eight of
the cooked portions remaining at the table after the evening visits.
Someone must have been available to get food before the last collection
round at 23:00 to make an ordinary purchase. Public and donated meals
are eaten on site. Meals already eaten and supplies carried home have
different effects on what a traveler can pack. A small remaining stock, absence, custody or refusal can stop
relief. On taking over a delegate, use `reserve share` or `reserve hold`.
The instruction ends at handover.

## When the spring runs low

A trip from the local source takes one hour and can carry three drinks.
A carrier reserves water while filling the jar. Other people can use the
source up to the remaining supply. If you already carry the requested water
you can pass it to a neighbor at your site in one minute, even with no
hours of work left. A collection for several people can miss a recipient
who has left. You must be home to use the shared household supply. `drink` reserves a measure for a minute. `eat 2 food` sets aside both portions for a quarter of an hour. A standing order can cover daily intake. People on the road need provisions. Shortages
of meals and drinks accumulate separately and leave different injuries.

The chair can put drinking ahead of production for 30 days. The market
then has less water for cooking. A worker can also skip discretionary
irrigation as the spring falls, giving up growth and the chance to earn
that wage. A player's `conserve` instruction toggles this choice until
changed. Use `prospect well` on land you control or `build cistern` at home.
Construction takes boards and several shifts. A well draws finite groundwater.
A cistern needs rain. Worn works need a part and two hours to repair.

A concession holder earns the share on the first matching paid shift
in a period. The Sea Lark pays two extra coins on qualifying fishing
work once per week. Look for the earned share and wage receipt.


The available spring, pasture, wild food, fish, timber and ore exclude
amounts claimed by work in progress. Discontinued work releases its
claim. Animal care and field irrigation need the spring. Cooking and
drinking can also draw on stored water. A person resuming a field task
must still find the same kind of work there.

### Work across sites

In the consolidated world, public supplies and returned goods can travel
under the worker’s custody. [The activity record](execution.md)
explains the division between orders, transport, actual production and
receipt. Private production uses the worker’s own material and earnings.
The command `travel for work paid build` seeks an order and undertakes a
feasible trip. `travel for work private gather` uses the traveler's known
directions. Bring an interrupted load back to the market and use
`deliver load` to deliver its contents or return unused supplies.

**Recording access.** A trip can fail before the shopper sees a stall.
The first sight of its offer records the site, time, price, free stock,
funds, food in hand and prior consumption. Earlier transfers remain in
the day's account. No visit is evidence about access, with no observation
of the stalls. The diagnosis uses the day's actual requirement and
intended ration. Empty shelves, unaffordable portions and displaced time
are separate from the final amount missed.
