# Thirty days without a player

**A local month is affordable on this machine. The resident model failed the
grounding standard.** The simulation finished, all 120 revisions replayed
and the 60 people made a total of 994 private decisions. The local world
continued through 103,324 events. No subscription requests were submitted
by the simulation. Preserve this run as an experiment. Keep D27 closed.

The most convincing example is the changing relationship between Nell and Cato.
They completed a trade lesson, negotiated a three-coin loan, repaid it, then
lent in the opposite direction. At the other extreme, Levin kept reviewing
his concern about boots. Odo invented a convoy. Days later Harri talked as if
he had personally seen it. Follow these and other [selected histories](life-histories.md)
or inspect [the sixty-person comparison](life-roster.md).

## What was measured

The D-series started again at seed 42, with 30 people in Greyhaven and 30
in Alderwick. No C20 state was read into the simulation. The local line
`d-acceptance` used rule package 5, four workers and the unadapted Qwen3 4B
with the [adaptive response order](life-decisions.md). The matched control
`d-baseline` ran reversible routines and standing mandates in the same two
settlements. Neither had a player. Both ran to the midnight after day 30.
The local clock stopped at each requested target for analysis and offline replay.

| Day | Private calls | Input / output tokens | Distinct actors / speakers | Kept / missed | Lessons | Seconds for interval |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 35 | 19,030 / 1,777 | 29 / 19 | 6 / 1 | 3 | 84.41 |
| 3 | 82 | 47,303 / 3,943 | 39 / 29 | 11 / 1 | 4 | 119.34 |
| 7 | 165 | 95,416 / 7,543 | 53 / 40 | 20 / 1 | 6 | 204.41 |
| 14 | 352 | 212,592 / 15,765 | 60 / 44 | 41 / 2 | 11 | 486.34 |
| 30 | 994 | 639,159 / 44,225 | 60 / 52 | 125 / 4 | 41 | 1,758.33 |

Only the time column is incremental. The 44 minutes 13 seconds covers
advancement and persistence. Reporting, verification, the model comparison,
training and the browser runs are separate. Other evaluations and CI shared
the host for part of the run. Median request latency was 7.10 seconds and
p95 was 15.27 seconds. Concurrent service times sum to 7,389.67 seconds,
so adding them would overstate elapsed time. No local retry or cached token
was recorded. Of the 994 requests, 625 used the Reflection role and 369
the Character role. The role indicates which menu was offered. Only 249
of the resulting events were reflections. In 557 calls the protocol requested
evidence first. The remaining calls received the direct response format.

The final local digest is
`3c696034f4c3cad4de41af9dea9fc032da9826e61af4df17d106fd3430e41749`.
The control digest is
`357d744c2923e1357693c22ad239007a351a5ea13cd9b8138604eaacfb2a642b`.
Events, stored answers and snapshots together occupied 24,714,658 bytes
for the local branch and 23,016,511 for the control, excluding command
metadata, indexes and SQLite overhead. Restoring recorded decisions is
reproducible. Fresh inference can differ even with a fixed seed.

## Depth and consistency

- **Participation.** Greyhaven accounted for 576 decisions and 228 utterances.
  Alderwick accounted for 418 and 202. Twenty-six people spoke in each town.
  The median resident made 16 decisions on 15 distinct days and spoke six
  times. Effie made 30 private choices without speaking. The eight quiet people
  still had work, assets and relationships.
- **Commitment.** There were 202 proposals, four counteroffers and 131
  acceptances. At the end, 125 appointments had been kept, four missed and two
  remained booked. One completed meeting could not deliver its promised lesson.
  Eighty open messages lapsed. All 18 rejected actions were attempts to open
  another conversation while a question was pending. This is a real source of
  wasted inference when people decide simultaneously.
- **Relationships.** Fifty-five people finished with different social impressions
  from the control and 29 with different plans. There were only 28 pairs with
  completed meetings, and 82 of 125 meetings repeated a pair and purpose.
  Bran and Sela accounted for 18. Dependable contact and repetitive dialogue
  can look similar if we inspect only the count of meetings.
- **Money.** Both lines reconciled 402,945 coins including external reserves.
  Forty-two residents ended with different balances. The personal purses
  held 2,758 coins in the local world and 2,490 in the control. There were six
  new loans, five repayment events including opening debts, five diversions
  and two bilateral sales. People also worked, produced goods, paid rent,
  bought supplies and recorded 111 receipts. Two bargained sales
  in a month is weak evidence of a rich market. The local line ended with
  one unpaid coin and 687 meals across all stores. The control had no unpaid
  wages and 622 meals. See also the [separate shocks](life-offline.md).
- **Skills.** Sixteen people had different practice histories and thirteen
  had different skill values or techniques. Only Meg finished with a higher
  positive rank. The two lines shared eight other promotions. None of the
  residents attempted a new physical process. Invention remains a controlled
  demonstration.
- **Survival.** Both lines recorded 80 warnings about danger. The local world
  recorded 424 harm events against 422 in the control. Everyone survived
  and final health matched person by person. No one ended with a different
  vocation or location. Death, inheritance, crime and career changes have
  [controlled coverage](life-offline.md). This ordinary month did not prove
  how those changes feel in free play.

## Repetition and decision quality

The [historical C20 day](living-day1.md) used 142 submissions and 2,457,409
subscription tokens including cache. Its 100 delivered utterances included 15
near-duplicates. For both studies the metric compares lowercase word sets
within a speaker and calendar day. A Jaccard similarity of 0.60 or more to a
prior utterance counts once. The D month had three such repetitions in 430
utterances (0.70%). This clears the numerical goal of less than half the
historical rate. The lower volume matters. Averaged over 30 days, the
residents spoke only 14.3 times per day combined. They also tended to make
appointments rather than sustain conversations.

Removing the day boundary gives **171/430 near-duplicates (39.8%)**.
Within each person's private explanations 136 were exact repeats. The final
sixteen days required 642 calls, over 40 a day, compared with 25 a day in
the first fourteen. A cheap opening extrapolated indefinitely would understate
the growing burden of repeated private reviews.

All 994 recorded decisions replayed. No spoken output exactly copied a
protected opening concern or one of the checked private interpretations.
The [first 200 decisions](life-voices.md) showed why literal matching and
valid JSON are inadequate. A reviewer found 108 supported decisions,
56 uncertain and 36 with clear errors. In a separate
[registered single-resident test](life-single-role.md) only 131/200
choices matched the stated goal and five synthetic confidential labels were
disclosed. The explicit protection fix passed ten focused tests. Neither
finding supports promotion of the model to trusted authority.

## Cost and scale

The month used **683,384 local tokens**, of which 44,225 were output.
No paid fallback, Claude test or Codex simulation was run. This means the
local approach displaced all subscription calls for this experiment. There
is no measured hybrid saving or weekly percentage change. The commonly
quoted 73.7 million tokens is a linear projection of the historical C20 day,
not a bill or an observed C20 month. Local tokens include different provider
overheads, different scenarios and much less speech. Their counts cannot
predict Codex allowance.

| People | Monthly decisions | Local tokens | Wall time on this host |
|---:|---:|---:|---:|
| 60, observed | 994 | 683,384 | 44.2 min |
| 100, proportional estimate | 1,657 | 1.14 million | 73.7 min |
| 1,000, proportional estimate | 16,567 | 11.39 million | 12.3 h |

The estimates assume unchanged participation, context size and throughput
on the same four-worker server. They omit population-dependent scheduling
and social search overhead. They are planning estimates. Neither larger
population was simulated. The [five-year controls](life-offline.md) used
no inference and answer a different question.

## What changed with a player

Two separate branches began at midnight on day 31. In each, Playwright
submitted 20 turns through the player interface, checking layout at 1280
and 390 pixels. The player asked about possessions and memories, declared
an intention to learn a trade, slept, ate, spoke, wrote a note, tried to
tell a story, travelled to the Fair, drew the stalls and returned at midnight.
Wait commands advanced the world. The player lost the thread of the story
on both lines. Both checks showed the engine result. Neither player had a
model decision made on their behalf.

| Entry | Branch events | Local calls | Input / output tokens | Seconds |
|---|---:|---:|---:|---:|
| Kestrel, newcomer | 3,496 | 44 | 30,336 / 1,982 | 129.07 |
| Bess, resident | 3,434 | 42 | 28,706 / 1,858 | 121.72 |

These counts exclude the inherited month. Elapsed time includes the fork,
browser actions and final report. Each branch verified through revision 21
in a separate replay. The parent digest remained unchanged. Neither branch
submitted a subscription request.

**Kestrel** asked Anya what was most difficult about her work (104408).
Anya replied, “The most difficult part is keeping the audience engaged when
they're not sure they'll stay.” (104410). Kestrel wrote a note about
returning before midnight (104425), stumbled in the contest (104444) and
returned to the Inn exactly at midnight (106722). The note recorded an
intention. It could not shorten the journey.

**Bess** took over an existing shipwright's life. She asked Bran the same
question at the Yard (104389). It went unanswered (104430). During Bess's
return journey, Bran and Sela met to draw (105944). Bess reached the Yard
at midnight (106662). The journal does not explain Bran's silence. On both
branches, Meg and Bo met for stories and Mira and Cato met for a trade lesson
at 20:00 while the player was travelling.

The two browser walks used scripted player inputs and real local NPC inference.
They establish short-term continuity, a recoverable setback, two entry modes
and independent activity during travel. They did not exercise unrestricted
prose interpretation or a long player relationship. A separate offline test
killed Ruan after a danger warning, continued as Ewan and branched from
before the loss, preserving the original history.

## Decision

Keep the saved month for inspection. Do not scale up or start D27.
The main risk is a character confidently acting on the wrong experience.
Before the next comparison, show each person a short list of relevant facts
with sources, amounts, deadlines and travel times. Check feasibility before
dispatch, keep testimony distinct from direct experience and require the
person to decide whether to commit. Revisit a grievance when something
relevant changes or a review is due. Track how many of those reviews add
anything new.

Test the revision on fresh paired decisions with opposite evidence, then
check conversations and decisions in a new history. Preserve the original
scores. Require at least 98% valid first replies, 90% grounded choices
and zero unauthorized effects or disclosures before considering hybrid work.
The subscription comparison and its cost target remain unmeasured.
