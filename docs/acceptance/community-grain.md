# The summer before the harvest

A shortage in the local 50-year history gave us a test of agency with a much
larger consequence than the [twelve sampled opportunities](community-interaction.md).
**Both player purchases kept Greyhaven alive. The merchant died on the branch
where the player did nothing.** The autonomous decision was sensitive to the
order in which the model saw its options.

This test was chosen after the collapse. The purchasing rule was added in
response to the failure. No attempt was made to rewrite the founding history
or to count this as a thirteenth randomly sampled result.

## What failed

On elapsed day 17,275, Anya was the chair and market delegate in a coastal
town of 96 people. The market held 1,260 grain, 46 flour, 243 prepared
portions and 32,198 coins. Anya had six personal coins. Her standing
arrangements did not authorize routine outside purchases. Alderwick held
22,759 grain. The outside store still held 24,000. Shipments were constrained
by the lane, available surplus, purchase terms and travel time.

Replaying revisions 578–581 through daily settlement showed grain falling
from 2,727 at day 17,245 to zero by 17,300. Flour ran out the next day.
At day 17,325 the market had 32,255 coins and no grain, flour, fish or
portions. The spring still held 1,583 measures. The water failures in the
[policy controls](community-controls.md) have a different explanation.

All 98 deprivation deaths in the local founding history were in Greyhaven.
All 98 people had a preceding warning about food. Ninety-seven final events
directly cite that warning. The other match is by person and sequence.
Orer died on day 15,972. The remaining 97 died between days 17,319 and
17,344. On day 17,340 a harvest had brought 1,860 grain to the market.
Eleven residents remained. Unprocessed grain could no longer save them.
A person at 15 health or less cannot work. By day 17,344 nobody remained.
Subsequent settlement brought the town back to three by year 50.

## Try it

[Start the game](../communities-play.md) with `e-generations`. Choose
day **17275** and **Anya**. Use a new story name. Give the standing order
`authorize routines`. Ask “How much grain is left?” and try `reserve grain`
under Act. Alternatively let time pass. Inspect changes in the market and
the lives of the people you meet. The order can also fail. A closure can
block a consignment, or a short purse can restrict the size of a lot.

Each comparison used that entry, the same standing order and the same
question. The delayed purchase was ordered after 30 elapsed days. Only the
merchant can charge the market purse. A different resident can petition
for grain and still requires the merchant's consent. See the
[accounts and freight rules](../communities-economy.md).

| Player branch | Grain bought | Price paid | Additional missed portions in region | Additional deprivation deaths | Greyhaven at last observation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Order immediately | 1,802 | 602 | 35 | 0 | 99 on day 90 |
| Delay 30 days | 2,160 | 720 | 66 | 0 | 99 on day 90 |
| Leave the arrangements alone | 0 | 0 | 3,102 | 47 | 50 on day 58 |

The third branch stops at Anya's death on elapsed day 17,333. It has no
90-day result. At the common observation after 45 days, the three branches
had 98, 98 and 97 residents respectively, and had missed 0, 66 and 1,092
portions. Each purchase involved 30 separate dispatches. The price column
sums signed freight receipts. Other commercial activity also moves the
market balance. Every branch replayed, through revisions 13, 12 and 27.
Together they used 115 new local decisions, 23,636 input and 690 output
tokens. Identical private questions reused prior receipts.

## What Anya decided without a player

A fourth branch at revision 578 gave merchants a private choice at a
shortfall and again at exhaustion. Anya kept the usual arrangements on
day 17,276 with 1,188 grain and 32,203 coins. She did so again on day
17,300 with no grain and 31,902 coins. Gemin and Torle also declined,
for five decisions across three people. Routine trade eventually bought
144 grain. The town was empty at day 17,365. Four revisions replayed with
171 receipts, including five new local questions costing 1,395 input and
30 output tokens.

To check position bias, we replayed that branch with the recorded answers.
For just the five questions, we separately reversed the order of the
two options while holding the observations, numerical sampler seed,
temperature and schema fixed. In all five original calls, keeping the
usual arrangements was listed second. **Four of the five reversed calls
chose the purchase**, including both of Anya's. Torle's first answer
remained unchanged. The five extra calls used 1,395 input and 30 output
tokens. They had no effect on the journal.

This is a small diagnostic with related observations. It prevents us from
attributing the outcome to the merchants' personalities. The experiment
demonstrates a practical remedy, voluntary control over it, and a failure of
reliable autonomous judgment. Keep the merchant review an explicit
experiment. The next comparison should measure order stability across
unseen merchant situations, including cases where buying would exhaust the
purse and cases where grain cannot arrive in time.

## Reproduce

From `v4/` with the local service running, give the tests a fresh prefix.
Use the probe only with a completed autonomous comparison. Its private
receipts stay outside Git.

```sh
export PYTHONPATH=src
.venv/bin/python scripts/community_grain.py --prefix another-grain
.venv/bin/python scripts/community_grain.py --prefix another-grain --autonomous
.venv/bin/python scripts/community_grain.py --prefix another-grain --probe "$(mktemp -d)"
```

The saved comparison uses `e-grain-early`, `e-grain-late`,
`e-grain-ignore` and `e-grain-autonomous`. To experiment independently,
use `make community ARGS="--line e-generations fork test-market --rev 578"`
then `make community ARGS="--line test-market run --days 17365 --market-review"`.
This enables the additional private decisions for that local line and
its descendants. Ordinary replay needs no model.
