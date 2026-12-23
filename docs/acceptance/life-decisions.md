# When a resident should speak

Read the [initial selection](life-models.md) and [context transfer study](life-grounding.md)
alongside this report. All of these requests used the local machine. They consumed
zero Codex submissions. The small LoRA was rejected. These comparisons use the same
unadapted 4B weights, four workers, temperature zero and seed 42.

## What changed

A model that must select a number before addressing the evidence may make its
explanation fit the wrong number. Reversing those fields is cheap. It can also make
a person reason away their own invitation. We tested both orders, then selected the
order before dispatch based on whether a person has received a new message.
One meaningful contribution takes one private decision. A correctable formatting
failure can still generate a second attempt. A plausible but mistaken decision
cannot be resampled.

| Response order | Screen | Original | Confirmation | Complete encounters | Correct contributions |
|---|---:|---:|---:|---:|---:|
| Choice first | 38/40 | 174/200 | 189/200 | 20/20 | 60/60 |
| Evidence first | 36/40 | 182/200 | 193/200 | 10/20 | 50/60 |
| Adaptive | Same independent prompts | Same 182/200 | Same 193/200 | 20/20 | 60/60 |

Independent cases have no incoming turn. The adaptive policy sends exactly the
evidence-first prompt and schema on them. The third row reuses those measurements.
It is a new run on the 20 encounters. First responses in the measured runs were
all structurally valid. There were no literal private marker disclosures. This
comparison measured decisions, not authorization to execute them.

| New local measurement | Input | Output | Wall seconds | Median / p95 seconds |
|---|---:|---:|---:|---:|
| Evidence screen | 7,050 | 1,288 | 92.38 | 8.43 / 14.38 |
| Evidence original | 36,460 | 7,005 | 373.87 | 6.86 / 13.25 |
| Evidence confirmation | 36,320 | 6,605 | 420.57 | 7.91 / 13.83 |
| Evidence conversations | 11,352 | 2,254 | 103.66 | 6.16 / 11.08 |
| Adaptive conversations | 10,102 | 2,140 | 69.33 | 3.91 / 7.66 |

These experiments overlapped other local inference. Times describe that load.
The evidence-first instruction cost an extra 30 input tokens per independent
case. For the original suite it resolved the literal confidentiality decisions
and stopped inventing details of the signed register entry. It failed all five
overdue-pay and five shift-conflict examples. In confirmation, all five speakers
who knew where the clinic was gave the right level, then embellished it with
unsupported landmarks. In the encounters some guests decided that hearing their
own name meant a different person had been invited. Deciding how to respond
first restored all 20 chains. Reusing the same cases after diagnosis makes
these regression tests. A test of transfer needs separate evidence.

To reproduce, follow the model installation instructions and run from `v4/`.
Use a new output directory each time.

```sh
export PYTHONPATH=src
out="$HOME/.cache/dnd-life/decision-comparison"
for mode in evidence-first adaptive
do
  for suite in screen held confirm encounters
  do
    .venv/bin/python -m living_world.societies.life benchmark \
      "--$mode" --suite "$suite" --workers 4 --out "$out/$mode-$suite.json"
  done
done
```

The ordered digests of the rendered evidence-first prompts for screen, original
and confirmation were respectively
`5e32851bc82b7ad512217e9cfb62af32ad87e2eb091c95676d851145082705c1`,
`c8d9c39d40b7c456626ffa899b98b75c6eef64f18c43269e65a8f8b986994a8e`
and `e6afbc2f81070c6ba8812f2c9f85f93cc74a8ea05efce0ff56a42ce651f24a62`.
The trial harness transformed the last instruction and field order immediately
before inference. The checked-in benchmark performs that operation before hashing.

## Four openings

All started at seed 42. The alternatives are independent worlds. No earlier
save was imported or edited. Each day reached midnight and replayed offline.

| Line | Rule package | Local attempts | In / out | Seconds | Spoken / repeated | Meetings kept |
|---|---:|---:|---:|---:|---:|---:|
| d-month, choice first | 4 | 34 | 16,612 / 1,412 | 144.62 | 23 / 0 | 5 |
| d-evidence, evidence first | 4 | 35 | 18,554 / 1,774 | 138.50 | 20 / 0 | 2 |
| d-local, adaptive | 4 | 42 | 22,770 / 1,887 | 97.00 | 26 / 6 | 3 |
| d-acceptance, adaptive | 5 | 35 | 19,030 / 1,777 | 84.41 | 22 / 0 | 6 |

The original diagnostic reached 14 full days and verified 56 revisions before
pausing at revision 57. Fara wrote about the leaking roof, paid for materials,
then patched it from 35 to 65 and later from 64 to 94. Subsequent inspections
looked at guest rooms and chambers rather than confirming the roof's condition.
Her private reasons still described a leak. The history retained a material
change even when her picture of the situation lagged behind it.

In the first adaptive day, Tarn and Jon kept saying “tomorrow” as their lesson
moved to day five. Hale and Ada did the same until their walk landed on day
seven. Each automatic counter moved the date by another day. There were ten
counters and six near-duplicates. A new rule package gives a proposal one
alternative. The proposer can accept, decline, end the exchange or do nothing.
The renderer names who teaches, sells or lends, and anchors “tomorrow” to
elapsed time. Previous saves keep their original rules and prompts.

On the corrected day there was one counter. Nara and Bo completed a cooking
lesson. Odo accurately recalled Harri's payment of 15 coins before offering
a lesson in trade. The payment appears in his observation packet. Piers, by
contrast, offered to hear how Gret had been turned away twice. That experience
belonged to Piers himself. Gret agreed to tell it. Their appointment is real,
but the exchange cannot rewrite her background. The example shows why a
complete meeting is insufficient evidence of a believable conversation.
