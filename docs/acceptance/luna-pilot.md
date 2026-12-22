# Greyhaven pilot · 22 December 2026

## Decision

Keep the joint review gate closed. The next useful measurement is **one simulated day, at most 150 requests or one additional weekly point**, whichever comes first, after approval. Measure wakeups per resident, letters and replies per initiating action, referee repairs and how much work is still pending at the cutoff. Inspect rejected and accepted decisions before considering a seven-day run. The ceiling is a proposal. No trial allocation has been created.

## What ran

On the A9 branch at 09896f, the installed Codex app server ran 40 separate fictional requests with GPT-6 Luna, Standard speed and low reasoning. Each used a clean, tool-disabled ephemeral thread. No paid API fallback, no Claude and no live world advance. The benchmark recorded 37 weekly observations, one before each dispatch group and one at the end. Each read 4% used. This coarse shared meter cannot establish a per-turn percentage or sustainable weekly playtime. Any estimate that divides 40 by a zero percentage change is invalid.

| Observation | Result |
|---|---:|
| Elapsed wall time between allowance readings | 168.81 s |
| Input including cached | 618,023 |
| Reused input | 329,472 (53.3%) |
| Uncached input | 288,551 |
| Generated output including reasoning | 2,797 |
| Median and nearest-rank p95 total tokens | 15,518 and 15,880 |
| Median and p95 request latency | 3.08 s and 4.03 s |
| Slowest request | 30.95 s |
| Schema-valid requests | 40 of 40 |
| Rejected or retried on the original checks | 0 |
| Estimated credit equivalents | 0.838708 |
| Mean per request | 0.020968 |
| Structurally valid responses per 1,000 tokens | 0.0644 |

The [Standard rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) snapshot uses 2.5, 0.25 and 12.5 credits per million uncached input, cached input and output tokens respectively. Reasoning is already part of output. This is a comparison unit. No dollar cost or included allowance has been inferred.

| Case | Calls | Mean seconds | Total credit equivalents |
|---|---:|---:|---:|
| Full schema | 4 | 2.76 | 0.133575 |
| Compact fields | 4 | 3.36 | 0.099287 |
| Planning | 10 | 3.49 | 0.169988 |
| Conversations | 6 | 7.26 | 0.142944 |
| Institutions | 4 | 2.81 | 0.081586 |
| Referee | 6 | 2.88 | 0.143999 |
| Parallel | 6 | 2.89 | 0.067332 |

The final two batches used two and four workers. Mean service times at one, two and four workers were 3.87, 2.90 and 2.88 seconds. Different prompts, a latency outlier and caching confound the comparison. Prompt compaction and fresh client startup were measured. A persistent process pool was neither tested nor enabled. Recovery was tested offline to avoid paying for deliberately failed responses.

## What the answers revealed

Ewan combined shaky hands and succession worries into a concrete request for Ruan to take the helm. Other plans involved a guaranteed loan, an apprenticeship and a lost clasp. However, all ten planning samples proposed speech and all requested reviews in 4–24 hours. Nine packets included uncertain delivery reports. This small, deliberately skewed sample cannot tell us how often residents in quiet circumstances will speak.

All three dangerous crossings were classified as uncertain and all three ordinary signs avoided checks. The three crossings still described possible or unresolved consequences in at least one outcome. Structural acceptance overstated quality. Manual review therefore rules out at least three responses for direct use. Even if every other answer were useful, the yield would be at most 0.0596 per 1,000 tokens.

After the pilot, planning separates a concrete deadline from a standing review. Stable routines review in 14 days, open attempts in seven days and active exchanges of resources or commitments in three days. Messages and subscribed observations can wake people earlier. Conditional or duplicate stakes trigger a bounded repair path. The English wording check catches the observed failure pattern. It cannot prove semantic correctness. These changes have offline tests only.

## Sensitivity to decision frequency

Multiplying the overall observed mean by assumed request counts gives the following estimates. The final column uses the same average token lengths with all cache hits removed. Neither column is a confidence interval. Requests with long memories, stronger models or retries could cost more.

| Workload | Requests | Pilot mix | No cache |
|---|---:|---:|---:|
| Quiet village day | 4.4 | 0.09 | 0.17 |
| Quiet week | 31 | 0.65 | 1.22 |
| Quiet month | 132 | 2.77 | 5.21 |
| Low-activity year | 1,605 | 33.65 | 63.40 |
| Weekly activity with additional referee work | 3,650 | 76.53 | 144.18 |
| 30 daily resident calls alone | 10,950 | 229.60 | 432.53 |
| Daily calls plus comparable additional work | 22,200 | 465.48 | 876.91 |
| Two campaigns at three requests per turn, excluding background work | 600 | 12.58 | 23.70 |
| 100 residents, quiet month / year | 440 / 5,350 | 9.23 / 112.18 | 17.38 / 211.33 |
| 250 residents, quiet month / year | 1,100 / 13,375 | 23.06 / 280.44 | 43.45 / 528.32 |

The earlier low-activity scenario omits much of the cost of voting, replies and adjudication. Treat it as optimistic. The initial day alone includes 30 first decisions. The proposed 150-request trial would represent about 3.15 equivalent credits at the pilot mix or 5.93 without cache reuse. It has not run.
