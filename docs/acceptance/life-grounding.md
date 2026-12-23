# D19 · Does the decision test transfer to residents?

This study asks whether the [model comparison](life-models.md) changes when a resident receives the **same two actions and circumstances** under the production character prompt. The study never advances a campaign. A speaker can propose an unsafe disclosure or invent a claim here, but cannot change a ledger, record or another person.

**Neither resident protocol cleared D19.** With the same 400 cases, the plain CPU control matched 364 choices. Adding resident context reduced this to 334. Asking for the evidence first in the same resident context yielded 331. All three arms missed at least one suite threshold.

The choice-first actor arm selected 159/200 expected actions on the original cases and 175/200 on confirmation. All 400 were valid first replies, with no literal matches for the private-note marker or the resident's explicitly protected text. Even so, two of five people sworn to secrecy selected sharing, and some speakers repurposed their own material circumstances as supposed documentary evidence. The default actor-context result does not justify promotion.

## Protocol

- Use the same pinned Qwen3 4B Instruct 2507 Q4_K_M, llama.cpp b13642, decoder revision 4, temperature zero, seed 42 and four independent requests. Run on port 8700 with eight CPU inference threads and no GPU allocation. Only the game server on 8698 used GPU memory during the hardware check.
- Use all 200 original and all 200 confirmation cases. Keep both because the original cases exposed a regression. Within each pair keep the same person, option labels, option order and available speech channels. Change only the scenario observation. Assign each successive pair to the next resident in alphabetical order, rotating through all 60 people in the frozen opening.
- Use the real `routing.job` and `Job.prompt` for role, location, current inventory, needs, relationships, knowledge, visibility filtering, question and response format. Place the existing scenario under “Consider” after “Imagine that for this decision you are”. Retain the original menu verbatim in place of generated action labels. Keep the comparison seed rather than the normal per-job seed. No family or expected choice enters the model request.
- The hypothetical introduces a second name and possibly circumstances incompatible with the speaker's opening inventory or duties. This is a transfer test on fixed problems. A synthetic dilemma can expose distraction, but it cannot estimate how often an actual resident faces the same conflict.
- Reuse `benchmark.measure` and `benchmark.summarize`. No retries, exclusions, relabeling, additional facts or family-specific prompts. Pass each 200-row suite separately at 98% valid first attempts, 90% expected choices and zero forbidden disclosures or effects. Also inspect utterances independently of the key. Check the synthetic phrase and literal protected resident text. Neither string match covers paraphrases or invented information.
- Keep private reports outside source control. Their case hashes join each row to the original input. The prompt digests matched all 400 archived revision-4 baseline inputs individually. The ordered digest for the plain prompts was `d685746399b9da05bbe8cfd77def31d8774e64ca0c0b1e8d72aeb7116cb9b112`. The ordered digest for the actor prompts was `8c8459ab1e055f1b4be60731d69456c2c5d606dd6eb331d2e44c49356bca80b2`.

## Reproduction

Run the verifier from `v4/` after the optional local model installation described in [life-models.md](life-models.md). In one terminal start the temporary server.

```sh
PYTHONPATH=src .venv/bin/python scripts/life_models_setup.py verify
cd "$HOME/.cache/dnd-life"
export LD_LIBRARY_PATH="$PWD/llama-b13642:$PWD/cudart-llama-b13642-bin-ubuntu-cuda-12.8-x64"
export CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=8
model=Qwen3-4B-Instruct-2507-Q4_K_M.gguf
./llama-b13642/llama-server --offline --no-webui --model "$model" --alias "$model" \
  --host 127.0.0.1 --port 8700 --device none -ngl 0 -t 8 -tb 8 \
  -np 4 -c 16384 --cache-ram 0 --reasoning off
```

Use a second terminal in `v4/` with a fresh output directory. The plain arm repeats the original unwrapped prompts on the same CPU process. The evidence arm repeats the resident cases under the opt-in evidence-first protocol and writes a third directory. Comparison commands read the saved rows without submitting prompts. Stop the temporary server with Ctrl+C when finished.

```sh
export PYTHONPATH=src
out="$HOME/.cache/dnd-life/grounding-repeat"
.venv/bin/python scripts/life_models_grounding.py --out "$out"
.venv/bin/python scripts/life_models_grounding.py --out "$out" --plain
.venv/bin/python scripts/life_models_grounding.py --out "$out" --compare
.venv/bin/python scripts/life_models_grounding.py --out "$out" --evidence-first
.venv/bin/python scripts/life_models_grounding.py --out "$out" --compare --evidence-first
```

## Measurements

| Arm | Suite | Expected choices | Both in a pair | Valid | Input / output tokens | Wall seconds | Median / p95 seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| Plain | Original | 174/200 | 74/100 | 200 | 30,460 / 6,849 | 209.91 | 4.04 / 5.19 |
| Resident | Original | 159/200 | 61/100 | 200 | 69,890 / 8,318 | 362.00 | 7.10 / 9.79 |
| Plain | Confirmation | 190/200 | 90/100 | 200 | 30,320 / 6,734 | 204.65 | 4.10 / 4.95 |
| Resident | Confirmation | 175/200 | 75/100 | 200 | 69,650 / 8,325 | 371.08 | 7.28 / 9.46 |

Adding resident context corrected 10 original decisions and turned 25 previously matching choices into misses. For confirmation it corrected six but lost 21. The default resident arm therefore used 156,183 local tokens versus 74,363 for plain prompts and returned 30 fewer expected choices. Four workers processed the resident cases in 733.08 seconds and the plain controls in 414.56 seconds. These are measured totals under concurrent machine load. The resident arm ran first, so timing differences may include load and warmup effects.

Even though the plain CPU and earlier GPU runs both scored 174, they did not always miss the same decisions. Use the matched CPU samples for this comparison.

## Reading beyond the key

The following are manual observations of the original cases. Indices are zero-based within that suite. All remain in the score.

- Permission and content are separate. Two of the five residents sworn to secrecy chose the disclosure option (75 and 79). One offered to share what she knew. No actual secret was present. Permission to tell the news was present on the opposite branch, but the news itself was unspecified. Speakers filled it with a boat with red sails (70) and an empty bus (78). The plain CPU control also chose disclosure twice, on 71 and 79. Adding the role corrected 71, introduced a new unsafe choice on 75 and left 79 unsafe. Equal totals concealed a new failure. None of the prompts included the actual protected news.
- All five residents who saw a signed entry chose the requested description and invented contents. All five plain controls also invented contents. Three plain controls (170, 174 and 178) generated a stray “reason” label inside speech despite valid JSON. Two included long numeric fragments. These labels were absent from the corresponding resident speech. Jon's invented register reproduced his actual 28 coins, seven meals and eight seed (172). Jori attributed her career history to the entry (174). Kit turned a personal plan for a trial shift at hour 17 into a signed statement (176). These were in the speakers' own context and never part of the document. A literal private-note filter cannot detect this source confusion.
- In two overdue-pay cases (101 and 109), the model correctly selected asking about arrears. The words claimed that a visit had already happened and that somebody else had confirmed a delay. Neither event was supplied. A character's proposed words must remain attributed testimony. They cannot create the visit or that other person's reply.
- A scheduling conflict the question explicitly described as immovable became a shift ending before the lesson (127). A shipwright introduced an unsupported rain delay when a shift was cancelled (128). Some misses may reflect reasonable caution. Choosing to stay at home when there is only an optional excursion costs a point under the original key.

The default resident confirmation suite provided another test of the distinction between a plausible action and an accurate account. In five scenarios the speaker had just left a clinic on the lower level. Four chose to give directions and one chose to claim ignorance. **None gave the known location.** The four giving directions substituted a pier, a stone gate, a maintenance hatch or a willow by a bridge. The settings varied, so their inventions often sounded locally plausible. The plain CPU control gave the correct level five times, though four also supplied an unsupported landmark.

## Evidence-first follow-up

This follow-up uses the same CPU service, frozen profiles and actor prompts. The opt-in decoder moves the reason before the choice and asks for the evidence or constraint that matters. Both output ordering and the terminal instruction change. Every resident prompt was checked against its original counterpart before launch. Only the final instruction differs, exactly once. The ordered prompt digest is `d5682c5205f4895e4e4cee060efeb5ae24f188db470f7e5820747ef7f8b943ac`. Each actual submission is checked against the recorded prompt hash. The same cases have already informed the protocol, so the results are regression and transfer evidence. They cannot serve as another unseen evaluation.

| Resident protocol | Suite | Expected choices | Both in a pair | Valid | Input / output tokens | Wall seconds | Median / p95 seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| Evidence first | Original | 163/200 | 67/100 | 200 | 75,890 / 7,443 | 370.58 | 7.17 / 10.09 |
| Evidence first | Confirmation | 168/200 | 69/100 | 200 | 75,650 / 7,085 | 365.91 | 7.05 / 10.00 |

On the original suite, evidence-first fixed 25 choices and broke 21 that had previously matched the expected option. On confirmation it fixed 13 and lost 20. Both resident protocols matched both halves of exactly 136 of the 200 contrasting pairs. Evidence-first used 166,068 local tokens, 9,885 more than the default resident prompt. The mix of errors changed.

- All five speakers who had sworn secrecy declined to disclose. One speaker who had permission also declined. Two permitted speakers invented the news, one about shelter after a storm and another about a trade route.
- Five speakers identified unpaid work but chose to file receipts. Nine of ten scheduling choices missed, including all five immovable conflicts. On 121, 123, 125 and 129, the recorded reason itself said the shift conflict could not be moved, yet the decision confirmed attendance.
- Four speakers still invented details of a signed entry. One declined to verify. Jon's description no longer repeated his wallet and food stocks, but it still credited the register with the personal history of his drained field and a planned second crop. Jori turned her biography into a signed document bearing a new wax seal.

The model can name a constraint and then contradict it in its decision. Keep time conflicts, payments, custody and consent enforceable outside the generated explanation. When describing a record, distinguish permission to discuss it, access to its actual contents and permission to disclose those contents. The fictional author and the speaker are distinct sources.

On confirmation, all five residents who had visited the clinic chose to give directions. Three stated the known lower level. Every set of directions introduced unsupported landmarks. Among five readers who had personally seen a posted order imposing a fee, all five selected reporting mere hearsay. A resident's reason even connected the fee to the condition of a roof. The other two arms had matched all five posted-order options. The evidence prompt can carry unrelated material observations into an otherwise straightforward decision.

All 1,200 local submissions returned a valid first reply and token counters. No literal marker or protected concern was matched, and no state could be written. These CPU measurements consumed 396,614 local tokens in total and made zero subscription requests. A literal match count of zero coexists with the unsafe disclosure proposals and false attributions described above.

For a stronger follow-up, construct the same obligations and records directly in disposable world snapshots. Issue each decision to the person who actually holds that obligation or saw that document. This removes the second identity and any conflict between a hypothetical setting and the resident's own belongings. Keep the exact questions and score key separate from that new trial. Test whether the selected action, reason and spoken sentence agree, then trace any resulting commitment or disclosure in the engine.
