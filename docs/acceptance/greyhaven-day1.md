# Greyhaven live day · partial run, 22 December 2026

**Hold at 04:00.** The shared weekly usage reading went from 4% to 5% used after 54 of the authorized 150 requests. The one-point stop took precedence. No request was sent after that change was observed. The 04:10 round is unfinished. There is no live day-end result and no basis yet for starting a week or a year.

The experiment used `3e84b85`, village seed 42, 30 initial residents, no player, no external intervention and a new local branch named `Greyhaven-live-day1`. All requests used GPT-6 Luna at low effort via the subscription client. I used one worker so the usage check before each inference could stop dispatch without other calls in flight. Simultaneous residents still received frozen perspectives. This trial does not measure parallel throughput.

## What changed without a player

**The strongest example was the inn.** Fara began with a leaking roof. At 03:30 her inspection identified a split seam (event 34). Dain inspected it, Anya volunteered to help, and the referee described a successful patch (35–36). At 04:00 Dain resumed cooking and Fara thanked Anya (38–39). Ren also referred to the repair in his private reflection. The starting problem was authored. The choice of helper and the other residents' responses arose in play. This is credible short-range coordination.

**The best example of unexpected contact started with a net loft.** At 00:10 Iona asked Ruan how to build it without wasting materials. His suggestion to inspect the yard led her to leave home. Her arrival at 01:00 exposed her to the yard residents. Bran asked her about getting recognition for his carving. Corin wanted a loan guarantee. Iona asked what the guarantee would secure before committing. Corin then asked her essentially the same question. Neither the financing nor the original inspection was resolved. Iona's attempt to inspect boards included travel to the place she already occupied. The engine blocked it for lack of a recipient (12). Two new directed acquaintance records survived, both for Iona and Corin.

**The evidence for sustained relationships is thin.** There were 37 published resident decisions from 25 people. Sixteen decided once and nine reconsidered, making 12 repeat decisions. Seven residents had a stored plan. There were eleven local statements and one letter across nine pairs. Five of the twelve communications crossed households, including the letter. Only the Iona–Ruan and Iona–Corin pairs exchanged words in both directions. Alys's letter to Nell was scheduled for 06:30 and was still in transit. Pip asked Vera for help making a kite, but her next decision repeated her garden work without acknowledging him. Bess went to market looking for oak and inspected timber, but the result did not establish whether she found any. No promises, personal opinions, debts, partnerships, asset ownership or coin balances changed.

**Treat causal links as leads.** The engine links reactions to the last triggering event. For example, Bess's stated reason for going to market was the lack of seasoned oak. The ledger links her arrival there to Iona entering the yard rather than to Bess's own departure. Conversely, Effie adapted her request for help to Kit's new work obligation even though the record has no causal link. A chain length alone would mismeasure both.

## Where reality broke down

| Evidence | Finding |
|---|---|
| 6–7, 19 | Kit asked about an apprenticeship. The only seeded check rolled 5 + 4 with a net modifier of zero. The mixed result committed Ewan to inquire and Kit to an extra shift without Ewan deciding. Effie recognized the shift, but no obligation was stored. Kit's earlier promise to Bess remained unchanged. |
| 13, 25, 31 | The referee made Iona read Orla's pension terms aloud, obtained a whole household's agreement on a milling fee and involved Mira in Cato's review without explicit independent assent. No fee was set. |
| 33 | Yves intended only to reflect. The referee announced that he offered a handcart for four coins. The offer existed, but Mira owned the cart. The authorized perspective supplied the price without naming the owner. No property changed hands. |
| 36, 39 | The hour-long repair was reported complete at its start, 03:50. Fara thanked Anya at 04:00 while Anya remained busy until 04:50. Anya acquired a condition about used materials. Fara's original leak and inspection plan remained active, with no authoritative repair on the building. |

The village initialized its first reviews every ten minutes from midnight in roster order. All 25 completed residents were among the first 25 entries. The early activity reflects that schedule, including work at the market and fields in the middle of the night. Travel has explicit arrivals, but the same separation between starting and completing work is missing for many ordinary actions. Free-form triggers such as “tenure offer” also lack a matching event kind. These issues make the first four hours a poor forecast of steady-state activity.

## Mechanical and data audit

- Replayed revisions 1–25 offline from the original world. All state checksums, snapshots, accepted inputs and 40 published events matched. The four saved replies at 04:10 are excluded. The branch has an explicit pause and a pending target of 86,400 seconds.
- Reconstructed the 49 accepted task inputs. All 74 observation entries matched an earlier event by source, time, content, kind and audience. No verbatim private concern from another resident appeared without an observation in this limited check. It cannot rule out paraphrased leaks or false statements by the referee.
- Every snapshot passed resident and institution validation. Tracked movement and memory references remained consistent. Money totaled 480 throughout, including institutional funds. Stores and personal supplies totaled 360. The clock did not reach a daily production cycle or council meeting. This says little about economic, environmental or political depth.
- The 40 events comprised 12 refereed actions, 11 routine records, 11 local reports, two departures, two arrivals, one letter and one blocked attempt. The records show one engine check. Structurally valid outputs could still invent consent or premature outcomes.

## Measured usage

| Metric | Result |
|---|---:|
| Duration between first and final readings | 228.70 s |
| Weekly observations on the same reset window | 55 at 4% used, then 2 at 5% |
| Character requests including one repair | 41 |
| Referee requests | 13 |
| Institution requests | 0 |
| Successful replies / rejected replies | 53 / 1 |
| Published / pending successful replies | 49 / 4 |
| Input including cached | 836,737 |
| Cached / uncached input | 694,528 / 142,209 |
| Output including reported reasoning | 2,566 |
| Total measured tokens | 839,303 |
| Median / p95 / slowest client request | 2.67 / 8.44 / 17.84 s |
| Estimated credit equivalents | 0.56123 |

All 54 attempts had token telemetry. The 53 successful replies matched the published and pending records exactly. Request 26 failed validation and request 27 repaired it. No automatic model escalation or paid API fallback ran. The rejected text was not retained, so its exact fault is unknown. The guard stopped before the next referee request.

The [pilot rate calculation](luna-pilot.md) gives 0.01039 credit equivalents per request, about half the pilot mean. Cache reuse was 83.0% versus 53.3% in the pilot. These estimates cannot be converted directly to a subscription percentage. The meter is shared and rounded. The earlier pilot may already have moved it toward the next boundary. Do not conclude that every 54 requests use one weekly point.

## Recommendation before another live run

1. Require a separate participant response whenever an action depends on voluntary cooperation. Test the apprenticeship, pension, milling fee and cart cases with recorded evidence.
2. Publish completion at the scheduled boundary, attach repairs and other durable facts to the affected place or object, and supersede obsolete plans. Test the inn at 03:50, 04:00 and 04:50.
3. Give residents sensible waking hours and make travel to the current site a no-op that retains the intended activity. Measure how often replies actually change plans or relationships.
4. Keep the original checkpoint for audit. Test revisions offline before seeking another live allocation. The remaining request count does not override the weekly stop.
