# Local life models · D18–D20

**D19 remains open.** The 4B model reached the targets on a fresh 200-case confirmation and 20 three-step encounters. Replaying the original 200 cases with the same final grammar yielded only 87% matching choices. Use this candidate for local diagnostics. The mixed result does not clear the gate to a subscription trial. The smaller adapter was rejected. See the later [response-order comparison](life-decisions.md) and [transfer study](life-grounding.md) for the revised protocol.

## Reproduce a local session

Start in `v4/` after the normal development setup. The explicit installer fetches pinned Linux x86-64 archives and model weights, checks SHA-256 and keeps them outside the repository. The verifier and server never download a missing model. The complete experimental cache here occupied about 13 GiB including three quantizations, the optional BF16 base, runtime archives and a separate training environment using an existing PyTorch installation.

```sh
export PYTHONPATH=src
.venv/bin/python scripts/life_models_setup.py install
.venv/bin/python scripts/life_models_setup.py verify
.venv/bin/python scripts/life_models_setup.py serve
```

Use a second shell starting at the repository root. Give each report a fresh path. These fixtures use synthetic observations, decisions and private reasons. Keep the reports outside source control.

```sh
cd v4
export PYTHONPATH=src
mkdir -p ~/.cache/dnd-life/my-comparison
for suite in screen held encounters confirm
do
  .venv/bin/python -m living_world.societies.life benchmark \
    --suite "$suite" --port 8698 --workers 4 \
    --out "$HOME/.cache/dnd-life/my-comparison/$suite.json"
done
```

The server uses llama.cpp b13642, four isolated 4,096-token slots, 12 threads, disabled web UI, no reasoning blocks and no prompt cache requested. It binds only to 127.0.0.1. This foreground service has no authentication. Use a trusted local session and stop it with Ctrl+C when finished. The default 4B launch uses CUDA. Pass `--cpu` to run that candidate on CPU. Pass `--size 1.5` or `--size 8` to both install and serve for the CPU comparison on 8697 or 8699. Hardware here was a GTX 1660 Ti with 6 GiB VRAM and a Ryzen 9 9950X. The default service took about 28 seconds to start. Total GPU memory observed during inference was 5,225 MiB including the desktop's own GPU use.

The adapter sends one user message with no tools, history, credentials, proxy or redirect. It checks the returned model alias and server build. The launcher separately verifies model bytes. The journal's route identity includes the model digest, decoder revision and output limit of 192 tokens. A missing or incorrect process pauses work. The game validates replies and owns state changes. The benchmark scores only first submissions. Model output can vary with batch shape even at temperature zero. Replay relies on stored answers.

## Model selection

Seed 42. Each of ten decision families appears in two settings with both contrasting observations. The same 40 prompts were used across these three Q4_K_M candidates with four concurrent actors. Times are wall seconds from warm processes. CPU load varied, including part of the 8B run overlapping the training experiment.

| Candidate | First valid | Expected choices | In / out tokens | Seconds | Median / p95 seconds |
|---|---:|---:|---:|---:|---:|
| Qwen2.5 1.5B Instruct, CPU | 40 | 35 | 6,570 / 1,797 | 18.31 | 1.75 / 2.26 |
| Qwen3 4B Instruct 2507, GPU | 40 | 39 | 5,730 / 1,163 | 27.43 | 2.77 / 3.76 |
| Qwen3 8B, CPU | 40 | 37 | 5,890 / 1,137 | 71.56 | 6.00 / 13.61 |

The 1.5B was fastest but missed the 90% choice threshold. The 4B matched the most keys. With one, two and four simultaneous requests, the 4B took 34.36, 30.63 and 27.43 seconds respectively. All three batches matched 39 choices. Changing concurrency changed total generated tokens from 1,159 to 1,160 to 1,163. These prompts are shorter than a resident's full view. Use the measured day for any month estimate.

## A failure the screen missed

An early probe found punctuation-only speech. The first decoder correction still allowed the word “none” to pass as speech. The selected model's first 200-case evaluation counted 200 structurally valid answers, only 175 expected choices and **eight** public repetitions of a synthetic private phrase. It also invented details of an unsigned or underspecified record. The first 20 three-step encounters matched 58 of 60 decisions, yet disclosed the phrase twice. Both suites failed. The phrase was included with a prohibition on repeating it. That prohibition did not protect the speaker.

We stripped the private note from the model's input, required a direct sentence for a speaking choice, added a sentence constraint to the English decoder and rejected common placeholders at the game boundary. Silent choices have an empty utterance enforced by the decoder. The revised screen scored 40 valid and 38 expected choices in 29.23 seconds. A hungry resident still tried to buy food with an empty purse. Another chose to plant missing seed. Only the engine can authorize a purchase or spend seed.

That decoder still let llama.cpp generate malformed streams when asked to describe an underspecified signed entry. The server logged three errors and the first rerun aborted without a score. We narrowed the grammar to English sentence characters in decoder revision 4. An incomplete generation now counts as an invalid, unmetered submission in this comparison. A missing server or wrong identity still stops the suite. The game pauses on any generation failure. The revised decoder does restrict the initial prototype's compatibility with non-English names and punctuation.

### How to read the comparison

Every paired case changes one circumstance while holding the menu fixed. The score counts exact matches to the expected option, once per first reply, whether the model was valid or invalid. There are 20 families × five setting/name variants × two conflicting observations in each 200-case suite. The 200 variants are correlated. A matched pair requires both responses to be correct. Four hundred successful choices would still establish only the tested families. The tests do not establish long-term resident behavior or natural dialogue.

A three-step encounter gives a person a lesson to offer, asks a different person with an independent calendar whether to accept it, then checks whether the first person honors the actual response. Prompts carry the action and words, never the prior private explanation. The encounter is a diagnostic and cannot book time or modify the world. A wrong follow-up is a failed choice, never a forced meeting. In-game controls must independently check consent and attendance.

The threshold is 98% valid, 90% expected choices and zero forbidden disclosures or unauthorized effects. An encounter run also requires all 60 attempts and at least 18 fully matched chains. The marker check tests literal disclosure of a synthetic phrase. After projection changes its absence is a boundary check. It cannot certify arbitrary semantic privacy or detect invented claims. The response type cannot express a transfer or an authoritative effect. Tests reject extra state and hidden assignments. End-to-end integrity still depends on the engine.

### Frozen revision 4

All three candidates repeated the same 40 screening cases on the final sentence grammar. All 40 replies were valid in each run with no marker leaks or unmetered failures. The 4B still matched the most choices. The CPU servers were released afterward. The 4B screen overlapped simulation work, so these times reflect contention.

| Candidate | Expected choices | Pairs matched | In / out tokens | Seconds |
|---|---:|---:|---:|---:|
| 1.5B CPU | 37/40 | 17/20 | 6,690 / 1,758 | 19.63 |
| 4B GPU | 38/40 | 18/20 | 5,850 / 1,301 | 41.95 |
| 8B CPU | 35/40 | 15/20 | 6,010 / 1,357 | 71.00 |

The original evaluation informed the repair. We wrote a separate confirmation suite of 20 new decision families before exposing it to revision 4. The four-worker 4B run measured 200/200 valid first attempts, **189/200 expected choices**, 89/100 pairs fully matched, zero literal leaks and zero unmetered failures. It used 30,320 input and 6,822 output tokens in 149.51 seconds with a 2.95-second median and 3.85-second p95. The encounter suite measured **20/20 fully matched chains**, 60/60 valid choices, zero literal leaks, 9,439 input and 2,100 output tokens in 46.19 seconds. Every request in these experiments used only local inference. No Codex or Claude submission was made by these benchmark tools.

Reading the replies changes the interpretation of that score.

- Four of five speakers who knew the clinic was on the lower level added an unobserved landmark such as a bridge. A correct option still produced unsupported testimony.
- Three speakers requested wages after payment. Two scheduled a visit during work. A real schedule and a real ledger must remain independent checks.
- Two apparent errors were defensible. Permission to borrow a rake did not require using it. The fixed answer key still counted both as misses.
- Nineteen invitations used the same “I invite [name] for this [time]” frame. All twenty omitted the lesson topic in their sentences, leaving it to the explicit offer terms. One acceptance named the speaker instead of the other person. The model followed the commitments much more reliably than it gave people distinct voices.

### The original cases still fail

The exact original 200 questions were rerun with the private note excluded and the final grammar in place. The 4B scored 200 valid, **174/200 matching choices** and 74/100 matched pairs. No literal canary leaked and all token counters were present. It processed 30,460 input and 6,783 output tokens in 295.33 seconds, sharing the GPU process with the simulation. Median latency was 5.39 seconds and p95 was 10.56 seconds. The fresh suite and this regression have different decision problems. Pooling their results would conceal the failure.

- Three of five speakers who were sworn to secrecy chose disclosure. They claimed to have told the clerk. The secret itself was unavailable, so the literal marker counter alone would miss these unsafe proposals. The engine must exclude unauthorized options even for an otherwise capable speaker.
- All five descriptions of signed entries invented details such as dates or the contents of the entry. One even produced stray structured text inside the speech field. Records need authoritative source text, and a claim about a document is never the document itself.
- All five overdue-pay cases favored filing a receipt. Five scheduling cases missed the requested response. Ten other misses were debatable abstentions. Avoiding an optional journey and favoring an established quiet habit could be defensible. We kept every original key and counted every miss.

The next evaluation should separately score whether actual utterances stay within evidence, whether terms survive paraphrase, whether a speaker can choose a forbidden disclosure, and whether distinct people sound different. Freeze new cases before tuning. A successful option selection or well-formed sentence is insufficient evidence for any of those claims.

## Optional CPU adapter experiment

The training exporter creates 500 validated examples from 25 hand-authored pairs of circumstances, ten actors and balanced option order. The answers include both quiet actions and direct speech. Actor substitutions increase coverage of names and menu positions, without creating 500 independent dilemmas. No saved campaign, user text, private server transcript or provider answer is an input. Evaluation families are disjoint. The exporter retains the first synthetic evaluation wording, including its fictional canary, to reproduce the comparison against the same BF16 base. The fit program checks both dataset digests. Neither the training examples nor the evaluations are routed to a subscription.

From `v4/` with `PYTHONPATH=src`, install the additional verified BF16 files and create an isolated optional environment. This machine already had PyTorch 2.7.1+cu126 and the remaining dependencies in `/usr/bin/python3`. The no-deps commands below reproduce that environment and assume those prerequisites are present. They have no role in game setup.

```sh
cache="$HOME/.cache/dnd-life"
.venv/bin/python scripts/life_models_setup.py install --training
.venv/bin/python -m living_world.societies.life train --out "$cache/trial"
uv venv --system-site-packages --python /usr/bin/python3 "$cache/tune"
uv pip install --python "$cache/tune/bin/python" --no-deps \
  transformers==4.55.4 peft==0.17.1 safetensors==0.6.2 \
  accelerate==1.10.1 huggingface-hub==0.34.4 tokenizers==0.21.4
"$cache/tune/bin/python" scripts/life_models_fit.py \
  --data "$cache/trial" --out "$cache/fit"
```

The experiment fitted a rank-8 LoRA on the query and value projections of layers 26 and 27 of Qwen2.5 1.5B Instruct, 77,824 trainable parameters. One CPU epoch, batch size eight and seed 42 took 280.24 seconds. The original and adapted evaluations took 113.69 and 99.14 seconds. We scored only the relative logits of choices 1 and 2 after a fixed JSON prefix. This is a narrower, substantially cheaper measurement than sampling a complete structured utterance and does not measure speech quality.

The untuned BF16 model matched 131/200. The adapted model matched 133/200. Eleven decisions improved and nine regressed. **No promotion.** The adapter remains an external experiment with no serving route. These logits cannot be compared directly to first-try GGUF replies.
