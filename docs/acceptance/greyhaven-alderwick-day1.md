# A day in Greyhaven and Alderwick · 22 December 2026

**Stop for review.** The region finished 24 hours without a player. It kept time, fed and paid people and remembered their private intentions. Its social life was almost entirely dormant. There is no evidence here that a longer run would be worth the subscription spend.

I replayed the same clock with the offline policy that always keeps the schedule in the absence of a request. **It produced the same material world.** All sixty residents finished in the same places with the same balances and possessions. Institutions, stores, facts, weather and random streams matched. Aside from record positions and memory, the live differences were Ewan's plan and watch phrase, Odo's plan and reworded concern, and Bess's reworded concern. The live model made no public difference on day one.

## Scope and evidence

The local branch is `greyhaven-alderwick-b15`, on code at `c05cee2`. It used seed 42, 30 people in each settlement, no external event or player, one subscription worker, GPT-6 Luna, standard speed and low effort. No Claude, API or offline replies were used in the live journal. The control was a separate in-memory run. No further live simulations followed.

| Through | Published records | Requests | Weekly used | Food remaining | Snapshot prefix |
|---|---:|---:|---:|---:|---|
| 00:00 before initialization | 0 | 0 | 5% | 720 | e8853ca333d0 |
| 04:00 | 60 | 0 | 5% | 720 | e6578120f853 |
| 08:00 | 244 | 2 | 5% | 660 | 56f530cfa71b |
| 12:00 | 356 | 4 | 5% | 725 | d7fa8cce35dd |
| 18:00 | 610 | 11 | 5% | 786 | 851f60dc938e |
| 24:00 | 732 | 11 | 5% | 769 | 19a8a041aefd |

The first 60 records are initial routine assignments. No model acted in the first four hours. Greyhaven had 7 reviews, 50 completed shifts and 136 food produced. Alderwick had 4 reviews, 52 shifts and 110 produced. Of 732 records, 596 were routine entries, 102 work outputs, 8 allowances, 2 weather updates, 11 wakeups, 11 choices and 2 private reflections. No conversation, travel, trade, material intervention, vote, change of relationship, referee call or roll occurred. No one missed a meal. The sum of personal and institutional money stayed 1,460. Food reconciles as 720 + 246 − 180 − 17 = 769. The storm in Alderwick begins at the end boundary. No effect of that storm was observed.

### Consistency

All 25 revisions replayed offline. The final state digest is `19a8a041aefd113dccdcd952e307bf4d70c99465f671f372165a01ea7f64a508`. Eleven accepted meter replies matched eleven journal answers as a multiset. No unpublished replies or unfinished timed actions remained. All causal references pointed backward. The previous A9 branch remains paused, and its four unpublished replies were excluded from this comparison.

I reconstructed the eleven frozen character packets. Six had **no indexed experiences**. The other five had seven in total. All seven matched the event, hour, audience and source. Every one described the observer's own job, such as “skipper”. None supplied a concrete consequence involving a neighbor. The check found no other person's private concern copied verbatim into a packet. That is weak evidence of privacy given the absence of conversations.

Only Odo and Ewan cited experiences. Their three links were real, but a work label does little to support a conclusion about debt or physical limitations. Both used authored biography to supply the interesting detail. The model could reasonably choose to keep working. It had little new information with which to weigh another option.

## Reading the lives

| Person | What the record establishes |
|---|---|
| Ruan | At 08:00 he kept fishing out of duty. His fear of deep water and desire for a crew produced no observable tradeoff. |
| Bess | At 08:00 she repeated that she had used the last seasoned oak. She still completed two shifts and gained two generic materials. The shortage of a particular timber has no effect on production. |
| Tarn | At 10:00 he cited his household and fields. The promise of a share and insecure tenure remained private concerns. |
| Maud | At 10:00 she kept her captain's routine. Road contracts covered payroll. No decision required her to compare winter pay with recruiting. |
| Odo | At 13:00 he wanted to check an overdue note after work. Event 416 points to his noon output, 314. The plan is prose with no appointment attached. He went on to chores and supper. |
| Orla | At 14:00 she chose a quiet afternoon. Her allowance arrived without anyone reading the pension terms. No one volunteered Iona's assistance. |
| Levin | At 16:00 he judged the road worth guarding. His ankle and boot concern had no effect on attendance. |
| Giles | At 16:00 he continued working the tenancy despite losing pasture. The survey exists in his history, with no acreage or income effect. |
| Ewan | At 17:00 he considered handing work over because of his tremor. Event 545 cites both shifts, 249 and 426. His six-coin debt, authority and workload stayed intact. His watch phrase depends on someone mentioning shaking hands. |
| Alys | At 17:00 she cited household and trade duties. The inland offer has no actual sender, price or expiry in the negotiation ledger. |
| Yves | At 17:00 he saw no urgency. He never offered Mira's cart. Ownership is explicit in his view. |
| Kit and Effie | Kit worked twice and still owes Bess an inquiry. Effie studied and did chores, with a separate allowance. Neither had a review. Kit's first is due at elapsed hour 34. |
| Fara | The roof still leaks. Her review is due at hour 32. The leak imposes no measurable lost lodging income yet. |
| Ari and Willa | The restless young farmer and contented grower each produced 22 units on identical shifts. Review times differ, at hours 38 and 228. Neither reconsidered farming this day. |
| Nico | Night watch to 06:00, breakfast, sleep from 07:00 to 15:00 and watch again at 22:00. This was a plausible exception to sleeping through the night. |

All sixty people ended with fifteen coins and seven food each, including workers, children and pensioners. That uniformity is a useful warning. The wage and allowance system balances under the ordinary control, but it erases differences in economic position. Social outcomes are possible in the [controlled tests](region-offline.md). They did not arise spontaneously in this trial.

## Cost and comparison

| Metric | A9 village through 04:00 | B15 region through 24:00 |
|---|---:|---:|
| People | 30 | 60 |
| Submitted requests | 54 | 11 |
| Character / referee | 41 / 13 | 11 / 0 |
| Rejected / pending | 1 / 4 | 0 / 0 |
| Input including cached | 836,737 | 175,904 |
| Cached / uncached | 694,528 / 142,209 | 146,176 / 29,728 |
| Output including reasoning | 2,566 | 484 |
| Total tokens | 839,303 | 176,388 |
| Median / p95 request seconds | 2.67 / 8.44 | 2.49 / 5.24 |
| Elapsed seconds between readings | 228.70 | 46.05 |
| Estimated credit equivalents | 0.56123 | 0.116914 |
| Weekly reading | 4% → 5% | 5% → 5% |

All 17 B15 readings shared one reset window. An unchanged rounded percentage cannot establish free usage. Cache reuse was 83.1% and the mean estimated credit equivalent per request was 0.01063, close to the first day's 0.01039. Fewer calls account for the savings. These samples do not measure a socially active week or the cost of sustained player interaction.

The [original day](greyhaven-day1.md) produced contacts and a chain of help at the inn, along with invented consent and premature completion. B15 eliminated the artificial midnight queue. It did not exercise those live situations under the new rules. Population, workload, opening balances, clock and duration differ even with the same seed. Counting more records or fewer calls as proof of emergence would be misleading.

## Decision before another run

Keep the individual decision boundary, deferred completion, separate viewpoints, exact replay and spending controls. **Do not scale yet.** The next offline experiment should compare people with the same job and different actual constraints. Give Bess an order requiring seasoned oak, quantify the effect of Giles's lost field, and give Alys an offer made by a specific person who can withdraw it. Let the others keep their ordinary routines.

Carry concrete outcomes into private memory, including who was present, quantities, the person's own expectation and what changed. Let a person put an intention like Odo's on their calendar or abandon it explicitly. Measure whether a subsequent decision changes when only the relevant circumstance changes. Check delayed effects, discussions and refusals without requiring anyone to manufacture drama. Review those results before authorizing another live sample.
