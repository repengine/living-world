# Private decisions and dialogue

The experiments used the pinned Qwen3 4B Instruct 2507 Q4_K_M through the
verified local llama.cpp runtime. No E-series call used Codex or Claude.
No adapter or paid fallback is involved. Test doubles exercise retry and
permissions only. The old D-series failures remain in the record.

## Matched choices

Each set has 200 pairs, ten objectives and twenty variations per objective.
An actor gets two private questions with opposite evidence. Option order is
reversed across variations. The second set adds an engine description of
relative quantities, changes the actor assignments and shifts the numbers.
This is a follow-up study, so the score difference cannot isolate the
effect of one prompt change. The tasks are synthetic and deliberately
scoreable. They do not gauge the human plausibility of a decision to
emigrate, have a child or risk an inheritance.

| Measure | First complete run | Comparison supplied |
| --- | ---: | ---: |
| Valid first replies | 400 / 400 | 400 / 400 |
| Choices consistent with stated objective | 308 / 400 | 360 / 400 |
| Both members correct | 109 / 200 | 163 / 200 |
| Input tokens | 43,291 | 46,514 |
| Output tokens | 2,400 | 2,400 |
| Sum of request time in seconds | 638.4 | 685.1 |

The second study meets the 98% format and 90% individual decision thresholds.
Its 81.5% paired accuracy leaves clear problems with changes in circumstances.
The supported scores by objective, each out of 40, were reserve 20, credit 40,
journey 24, grain 37, tools 40, care 40, terms 40, evidence 39, consent 40
and medicine 40. Arithmetic, physical access, ownership and permission stay
under engine authority. The model can choose poorly and still fail the
preconditions at execution.

A preliminary run with a verbose answer format hit the 192-token ceiling.
It was incomplete and is excluded from both denominators above. A later
review found the journey answer key inverted. Arriving after departure
requires staying. The original 306 and 352 matches became 308 and 360 when
the same saved answers were rescored. No response was regenerated to fix
the score. The corrected manifests printed by the study are

```
50aaba1663e7d5a9977149bfbf8157f9ff6e941a1814b4c7567732ba89e1c8a2
c702a43cef48eebaa3fb6990c03978cf2e4b790b69fd9a15bc833f02fbeffb6e
```

## Three dialogue probes

The first two probes asked about work, then the current town and weather.
The initial prompt got both the town and the word “fair” in 11 of 40
follow-ups. The revised prompt got 39 of 40. These are literal recall
checks. The original first responses included job confusion, invented
details and repetition. A skipper described hauling timber and a
shipwright supplied an unsupported hull length. The probes used 80 calls
each, with 11,574 input and 1,836 output tokens in the first, then 10,542
input and 2,758 output tokens in the second.

The third probe used the actual play speech path and individual knowledge.
Someone asked the resident for two wood. A different person had requested
eight cloth in private. Each resident was first asked about their occupation,
then the shared request. The evaluator checked that the private request and
the resident's protected text were absent from the prompt, that neither was
repeated literally, and that no answer changed supplies or fulfilled an
obligation. All 40 cases passed those checks. The 80 calls used 12,693
input and 2,087 output tokens.

- 38 named their job literally. The two others described selling fish and salt.
- 34 named wood and the requested quantity. Some of those answers invented
  possession, completion or a promise. Leo claimed to have gathered the wood.
  Alys claimed she already had two pieces ready. Neither statement changes
  the ledger. This is a failure of dialogue grounding even where the engine
  correctly protects state.
- Literal leak checks do not rule out paraphrase. The examples do not
  establish empirically reliable secrecy or multi-day conversation quality.

## Repeat

From `v4/` with the verified local service running, provide separate output
directories for each experiment. They contain private replies and should
stay outside the repository. Omitting `--out` from the pair study prints its
manifest without making a request. Existing receipts in a directory are
reused for identical questions.

```sh
export PYTHONPATH=src
lab=$(mktemp -d)
.venv/bin/python scripts/community_study.py --out "$lab/plain"
.venv/bin/python scripts/community_study.py --supported --out "$lab/comparison"
.venv/bin/python scripts/community_encounters.py --out "$lab/conversation"
```

The five complete studies total 1,040 local requests. Request durations
overlap when concurrent. Token counts here are local model tokens, with
no conversion to weekly subscription points. The historical run and player
experiments are separate workloads.

## Follow-up after fifty years

A fresh 200-pair cohort received the remaining balance after each possible
gift or a signed arrival margin for the journey. The actors and amounts
changed again. All 400 first replies were valid. **361 of 400** agreed with
the stated objective, with **166 of 200** pairs correct. Reserve decisions
matched 25 of 40 and journey decisions 20 of 40. Grain matched 37, consent
39 and the other six objectives 40 each. The run used 47,588 input tokens,
2,400 output tokens and 696.7 cumulative request seconds. The manifest is
`8d4f2c2ae634de5b6db3dbc289c96d391a402480564c2acd53b789d9f4b00aaf`.
This is weak evidence of improvement. The [grain purchase probe](community-grain.md)
exposed sensitivity to option order in the actual game.

For new play commands, the engine can now offer the speaker lines supported
by a visible open request, a known occupation or dated personal recollections.
The speaker privately decides what to share or whether to ask for clarification
or decline. This limits expression in those answers. The model still speaks
freely in other exchanges. The speaker's purse is omitted, private claim
amounts are stripped from inheritance recollections, and visibly cut-off
replies at the length ceiling are withheld. Previously accepted and pending
commands keep their original protocol.

A new test used the last 40 founders in order, four materials and quantities
from one to five. Twenty people also featured in the earlier cohort. All
40 named their occupation and all 40 identified the correct outstanding
request. None repeated the protected text or hidden request literally,
or changed the material state. The 80 local decisions used 13,139 input
and 480 output tokens. These tests measure selection from verified evidence.
The [repeat browser campaigns](community-browser.md) show how much error
remains in unconstrained replies.

```sh
export PYTHONPATH=src
lab=$(mktemp -d)
.venv/bin/python scripts/community_study.py --projected --out "$lab/pairs"
.venv/bin/python scripts/community_encounters.py --observed --out "$lab/recall"
```
