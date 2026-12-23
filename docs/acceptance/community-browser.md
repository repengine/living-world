# Two visits after fifty years

**Both 100-turn browser campaigns completed on the first local attempt and
replayed through revision 101.** In each, a neighbor finished shared work
before the player left town and another waited for a promised meal. Both
players got home in time. Conversation was less reliable. Three replies broke
off mid-sentence. One speaker invented a source and cited him again. Another
reply placed a real inheritance more than two years too late.

This report contains spoilers for `e-generations`.

## Where the stories began

Seed 42, E2, elapsed day 18,250, revision 611. The calendar showed year 51,
day 1. Greyhaven had three residents present and Alderwick had 49. That
imbalance limited the range of encounters available at home. Kestrel arrived
in Greyhaven with 18 coins and six portions of food. Nelsa began on a
separate branch as an established 22-year-old porter with 252 coins, one
portion, memories of deaths in the community and a family history.

The [browser driver](../../web/communities.mjs) followed comparable routes.
It chose listeners and opportunities from the player's controls and varied
follow-up questions with the visible replies. Each story recorded 49 actions,
18 inquiries, 10 spoken contributions, nine waits, six standing orders, five
watch commands and three directions. Each rejected a stale tab and an attempt
to rewrite the past. Neither rejection counted toward the 100 turns. The
first revision was entry. The tests checked the parent hash after each story,
the notebook, journal paging, research views and layout at 390 and 1,280
pixels wide.

| Result | Kestrel · visitor | Nelsa · resident |
| --- | ---: | ---: |
| Time in the world | 6d 8h 31m 12s | 6d |
| New events in the world | 265 | 259 |
| Events visible to the player | 175 | 173 |
| Recorded blocks | 14 | 17 |
| Different listeners | 3 | 3 |
| Unique reply texts in ten replies | 9 | 10 |
| Dice checks witnessed | 0 | 0 |
| Local model calls | 10 | 10 |
| Input / output tokens | 1,835 / 366 | 1,815 / 371 |
| Inference seconds | 11.179 | 11.112 |
| Browser trial seconds including verification | 54.737 | 54.459 |

The two branches used **4,387 tokens** in twenty calls to
`Qwen3-4B-Instruct-2507-Q4_K_M.gguf`. Every receipt was for speech. No
subscription calls were made. These are additional costs after generation
of the shared history. The routes exercised ordinary actions, private replies
and standing routines. They provide no estimate for repeated difficult
judgments, free-form interpretation or combat.

## Follow the consequences

Event numbers below refer to the selected story in the research inspector.

- **Kestrel** promised food to Nelsa (484748). She accepted the next day
  (484792). Kestrel and Tamen each contributed separately to their gathering
  project (484796, 484828), which finished at 484829. Kestrel visited
  Alderwick and gave Arsa food. A warning about the deadline arrived there
  (484897). Kestrel returned on day five, gave Nelsa the promised portion
  (484924) and faced a hunger warning the next day (484949). Kestrel
  finished with 28 coins, one portion and one missed meal. The sequence
  alone cannot attribute that shortage to the gift.
- **Nelsa** had access to a household store, a paid trade and existing
  relationships. Tamen accepted her pledge (484793), and Tamis accepted
  a joint project (484794). Tamis contributed on day three (484828).
  Nelsa returned and delivered the food on day five (484921). She and Tamen
  later met to carve (484986). Tamen's familiarity with Nelsa increased
  from 1 to 8. Nelsa finished with 251 coins, one portion and no missed
  meals. Seven blocks reported no working time left, even as the driver
  kept trying to work.

Both routes produced the same broad outcomes for travel and commitments.
They do not establish how often a different player choice would alter the
future. The [paired interventions](community-interaction.md) address that
question separately. A block records an event in the world. Scheduled work
and compound actions can generate events independently of a turn, so these
counts are not failure percentages.

## What the replies got right and wrong

- Tamen's orchard work and the rain matched the situation. Tamis accurately
  gave a public food price of one coin. Tamis also volunteered the exact
  size of a private purse, 247 coins, in response to a general question
  about food. Nelsa likewise answered a question about her occupation with
  her cash and food totals. The facts were available to the speakers. Their
  willingness to disclose them and their relevance deserve separate tests.
- In Kestrel's story, Arsa introduced a mill keeper named Berrin (484872)
  and later cited a wind report from him (484904). There was no Berrin in
  the region's record. The repeated claim remained speech. It established
  neither a person nor a weather observation.
- In Nelsa's story, Arsa recalled that Berren inherited 30 coins from Delly
  with no outstanding debt (484901). The memory was real. Arsa called it
  last week, although the recorded succession was year 48, day 178. Berren
  and the invented Berrin have different names.
- Replies 484916 on the visitor branch and 484836 and 484901 on the
  resident branch hit the 160-character limit and ended abruptly. The
  visitor reply also ended in a stray character. Ten distinct strings in
  Nelsa's story included two near-identical accounts of the same food
  shortage. String uniqueness overstates conversational variety.

## Reproduce or review

Use the [play guide](../communities-play.md) for the local model and server.
To repeat the browser trial, keep the original history, choose an unused
prefix and run from `v4/`. The local model can vary on a new run. The saved
stories replay using their recorded replies.

```sh
node web/communities.mjs --local-history --line e-generations --resident Nelsa --prefix another-visit
make community ARGS="--line e-play-visitor replay"
make community ARGS="--line e-play-resident replay"
make community ARGS="--line e-play-visitor inspect"
```

| Saved line | Final state digest |
| --- | --- |
| `e-generations` | `83973dc1752fb865d2713a1827d01f6b0b345f229b37a8660b1ac40eb43ca760` |
| `e-play-visitor` | `06506d8c6fa8847051be811826781bbc4f7c0b918a4493a54ab912e46a77e5cb` |
| `e-play-resident` | `04190bc26fdd96448f052c0877e34d6483666815db5ee74d81e179df5950debd` |

## Repeat with evidence available to the speaker

After the [conversation changes](community-local.md), both routes completed
another 100 turns and replayed through 101 revisions. The two visits again
produced 175 and 173 observations, 14 and 17 blocked attempts, one shared
project and a fulfilled pledge each. Both preserved the parent. Of the 20
calls, three selected responses from known evidence and 17 generated prose.

| New saved branch | Tokens in / out | Seconds in inference | Browser seconds |
| --- | ---: | ---: | ---: |
| `e-recall-visitor` | 1,726 / 312 | 10.0 | 53.4 |
| `e-recall-resident` | 1,718 / 306 | 24.4 | 68.3 |

An overlapping grain trial used the same local server for part of the second
visit. These timings should not be interpreted as the effect of the new
protocol alone.

Nelsa gave her correct occupation at event 484741 in Kestrel's story.
Arsa held back or asked for clarification when questioned about news in
both stories. No reply exposed a purse balance, repeated the invented name
or broke off at the limit. The catch is how little useful information some
answers contained. In the visitor's story the standard refusal appeared
twice. On Nelsa's branch Tamen returned to a wet orchard and preserved roots
across several replies. His description of preservation chambers had no
support in his observations. In Kestrel's story Arsa claimed storm damage
to a path near the ridge. Dialogue still cannot be treated as verified
local knowledge.

Running the driver today uses the new speech protocol. Replay the original
`e-play-visitor` and `e-play-resident` branches for the earlier evidence.
