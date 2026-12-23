# D-series offline evidence

All controls use fresh seed-42 worlds. The two source populations are 30 people in Greyhaven
and 60 across Greyhaven and Alderwick. All figures in this note describe controls without
a speaking model. Reproduction instructions are in [the lab guide](../life.md).

These controls were repeated with rule package 5 after correcting rolling counteroffers. The new 30-day control reached the same stocks, consumption and event counts as the earlier edition. The two rule packages retain different checkpoint identities. All 57 published frames of the earlier local diagnostic and both one-day evaluations still replayed.

## Elapsed time

These runs retained the current state, audited balances, round-tripped checkpoints and
discarded daily event buffers. They tested time, production, weather, needs, information
and obligations. They never supplied a new private decision. The figures include both
living and deceased people in the initial population. Nobody died in either ordinary run.

| Elapsed days | 30 people, events | 30 people, meals left | 60 people, events | 60 people, meals left |
|---:|---:|---:|---:|---:|
| 1 | 1,668 | 396 | 3,338 | 798 |
| 7 | 11,888 | 318 | 23,778 | 657 |
| 30 | 51,122 | 290 | 102,260 | 622 |
| 90 | 153,287 | 290 | 306,972 | 623 |
| 365 | 622,610 | 288 | 1,246,989 | 635 |
| 1,825 | 3,112,177 | 290 | 6,233,483 | 634 |

Five years took 54.97 and 124.59 wall seconds during concurrent local work.
Cash including outside holdings balanced to 401,472 and 402,945 respectively. There
was one coin outstanding on day seven and none outstanding on day thirty. The last
checkpoint had zero failed commands in either population. Missed shifts and economic
shortfalls have separate event types. These runs establish mechanical durability.
They have no aging, reproduction or autonomous social innovation.

The full two-town control `d-baseline` also recorded every frame to disk for the first
30 days. All 120 revisions replayed. The resulting digest matched the in-memory
month at `357d744c2923e1357693c22ad239007a351a5ea13cd9b8138604eaacfb2a642b`.
Two 20-turn browser controls from a disposable engine day reached the following
midnight and replayed at revision 21, including entry. The parent digest stayed fixed.
The replay check also ran on isolated database copies of the older A live day and
offline branches, B15 and all 67 revisions of C20. No historical branch was advanced.

## Paired controls and limits

| Case | What the test changes or checks |
|---|---|
| 1. Ordinary life | Keep work, eat and rest with no private decision provider. No invented speech. |
| 2. Loss of land | Restore two strips to Giles and compare his earnings after two days. |
| 3. Changing work | Seek a sentry post or apprenticeship. Require an authorized person and a completed meeting. |
| 4. Solitude | Vary social appetite and prior contact. Personal leisure changes needs without inventing a friend. |
| 5. Attachment | Revisit someone's company after working together. Vary trust and resentment in subsequent scoring. |
| 6. Broken promise | Compare joint attendance to one attendee waiting alone. A missing witness cannot see the no-show. |
| 7. Scarcity | Limit stock, partially fill a purchase and recheck actual goods and funds before the next claim. |
| 8. Workmanship | Compare repairs to the same roof, weather exposure, later wear and remote knowledge. |
| 9. Lost knowledge | Remove a craftsperson. Compare legible, damaged and absent field notes. |
| 10. Teacher and learner | Compare repeated practice, demonstration, feedback and the teacher's actual knowledge. |
| 11. Aptitude | Change learning potential under matched challenges. Require technique breadth for mastery. |
| 12. New materials | Experiment with wool as a crop input. Test losses, partial insight, confirmation and later use. |
| 13. Outside supply | Delay or block freight. Check conservation at dispatch, interception and receipt. |
| 14. Diversion | Distinguish hidden treasury losses from evidence a named official can audit. |
| 15. Currency | Issue, counterfeit and retire coins. Test price changes and absence of unauthorized issuance. |
| 16. Pay | Interrupt levies and appropriation. Test arrears, voluntary desertion and retained obligations. |
| 17. Theft | Check witness, report, evidence, investigation, apprehension and release separately. |
| 18. Death | Deprive a resident of necessities. Require danger before lethal harm. Check estate and office succession. |
| 19. New arrival | Enter without a household, authorize routines and replay. |
| 20. Resident | Take control during ordinary life. Check stale forms, commercial mandates and explicit work continuation. |
| 21. Absence | Leave a site, advance time, return and verify that the independent parent remains unchanged. |
| 22. Unfamiliar activity | Resolve a storytelling performance, interruption and resumption with recorded outcomes. |
| 23. Other setting | Two technicians handle a pump and a record in orbit using the same components and evidence logic. |
| 24. Failure and order | Interrupt a private batch, reuse its accepted input and compare serial and parallel publication. |

The orbital control exercises equipment and records in isolation. It does not prove a
second complete economy. Likewise the five-year control cannot establish that five
years of private thought would be interesting or affordable. The relevant tests are
in `tests/test_life_*.py`, with the receipts for long advances in `scripts/life_soak.py`.

## What survives a temporary shock

A separate pair of 60-person controls applied 12 days of war or rebellion at
the opening and continued for 30 days. All 60 lived, all 402,945 coins reconciled
and no command failed. The baseline and each shock started from their own
fresh world. The unpaid amount is the sum of wages due across the two towns.

| Condition | Unpaid at day 1 | Unpaid at day 7 | Unpaid at day 30 | Output events by day 30 |
|---|---:|---:|---:|---:|
| Ordinary | 0 | 1 | 0 | 3,115 |
| War | 7 | 50 | 45 | 3,115 |
| Rebellion | 0 | 121 | 0 | 3,098 |

The war left arrears after the intervention ended. In the rebellion control
wages recovered, but fewer shifts produced output. The controls cannot decide
to desert or steal. Those are personal decisions in the separate scenario tests.

```sh
PYTHONPATH=src .venv/bin/python scripts/life_soak.py --days 30 --shock war
PYTHONPATH=src .venv/bin/python scripts/life_soak.py --days 30 --shock rebellion
```
