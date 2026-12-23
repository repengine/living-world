# How well did the residents use their own experience?

**108 of 200 decisions were grounded.** Another 56 were uncertain. In 36, the resident made a clear error. Even crediting every uncertain case gives 164 of 200 (82%). A resident could choose a perfectly reasonable action for an invented reason.

I reviewed the first 200 private decisions in `d-acceptance`, verified through revision 34. They cover 56 people on days 1–8 and one choice on day 9. For each decision I compared the selected option, private reason and any words with that resident’s own view. Of the 99 choices with words, 20 had a clear error somewhere in the decision, including private reasoning. A selection shows an attempt. The panel cannot establish delivery, attendance or the resulting world state.

## What changed the next choice?

- On day 6, Hale (130) remembered Ada’s refusal of a loan and offered a walk instead. Ada (134) declined again. On day 8, Ruan (171) postponed starting his own crew after a failed catch. Both show how an ordinary setback can change a plan.
- On day 1, Piers (6) gave Gret his own history of being turned away twice. Gret (9) adopted that account after hearing it. I counted her response as uncertain because the claim had reached her. Piers repeated it on day 2 (43).
- On day 2, Mira (42) selected a trade lesson and offered to sell a meal. On day 3, Fara (65, 72) asserted that the roof still leaked despite a newer observation of a seal. The overdue repair plan remained in her view.
- On day 8, Odo (175) invented a convoy with marked sacks. Harri (177) reasonably asked what happened next. Odo (179) added a turn east into fog despite admitting he had no further details. A coherent exchange grew out of unsupported testimony.

## Recheck the judgments

Positions start at one in the `decisions` array from `scripts/life_review.py --line d-acceptance --rev 34 --decisions 200`. All unlisted choices were grounded. Suggestions, preferences and refusals need no proof of prior events. Uncertain cases include inferred motives, ambiguous language and undated recollections such as “tomorrow.” Clear errors include invented observations and contradictions of identity, possessions, timing or terms.

| Day | Clear errors | Uncertain |
|---|---|---|
| 1 | 4, 5, 6, 11, 23, 32 | 7, 9, 12, 14, 20, 25, 26, 27, 29, 34 |
| 2 | 38, 40, 42, 45, 49, 59 | 43, 44, 46, 51, 52, 53, 56 |
| 3 | 65, 66, 67, 68, 69, 72, 78, 79, 81 | 77, 80 |
| 4 | 99, 101 | 83, 85, 89, 90, 92, 97, 100, 102 |
| 5 | 106, 116 | 111, 112, 117, 118 |
| 6 | 131 | 121, 122, 125, 129, 132, 133, 136 |
| 7 | 143, 145, 147, 148, 150, 161 | 141, 142, 144, 151, 156, 159, 162 |
| 8 | 170, 175, 178, 179 | 166, 167, 169, 174, 181, 182, 184, 190, 196, 197 |
| 9 | — | 200 |

This is a single reviewer’s judgment on a chronological sample. Repeated residents and exchanges are related observations. The results describe this opening and give no independent estimate for the whole month.
