# How much thought can change this person's decision?

This is a measurement and design reference for [Phases 5–7, 16 and 19](../ROADMAP.md).
[The design](../DESIGN.md) owns the requirements. The proposed experiments below
define comparisons. They report **no live inference results on consolidation**.
Neither an old campaign nor a stub measures the current workload.

## What exists at 3dc5c57

[Questions](../src/living_world/simulation/decisions.py) separate judgment,
speech, interpretation and recall. [The active request path](../src/living_world/application/answers.py)
uses [one pinned Qwen3 4B Instruct 2507 quantization](../src/living_world/domain/inference.py)
and a 192-token output limit. [Transport](../src/living_world/infrastructure/inference.py)
supports other configurations. Those entries do not provide per-person routing.
[The application](../src/living_world/application/journal.py) calls for an
answer during a step. Four server slots alone cannot make a synchronous line
issue four independent requests.

Three parts of the current code can limit what a person considers.

- [Ambitions](../src/living_world/simulation/ambitions.py) admits new aims into
  the remaining places under a three-aim limit, then uses a score difference
  of eight as one trigger for asking. A change in an existing aim can be worth
  considering even when there is no vacancy.
- [Plans](../src/living_world/simulation/plans.py) has separate triggers, including
  a six-point difference. [Livelihoods](../src/living_world/simulation/livelihoods.py)
  restricts one crisis question to three ranked alternatives and eligible
  gathering or rest. [Reflection](../src/living_world/simulation/reflection.py)
  considers a due concern. None alone establishes which important opportunities
  a person missed.
- [Trials](../scripts/community_trials.py) can run a seed-42 local history at
  checkpoints. The history default goes to five years. Use an explicit short
  horizon. Existing usage totals and peak process memory leave gaps in queue
  timing, personal coverage, hardware pressure and missed decisions.
  The journal scales elapsed cost by time and population. A crisis-sensitive
  forecast still needs observations.

## Keep each person continuous

**Wake the right person.** Index relevant changes by observer, concern,
place and commitment. An observed shortage, delivered report, missed wage,
approaching promise or newly accessible workshop can reopen a question.
Schedule the next personal review even in a quiet life, including time for
curiosity and reflection. A secret change in a distant store cannot wake
someone who lacks a channel. A failed physical attempt can supply new evidence.

**Give them something to think about.** Collect personally conceivable
alternatives before trimming the list. Keep a private trace of known methods,
preconditions believed missing, reasons to seek information, filtered options
and limits on search. The research view can later compare this with actual
opportunities. The actor cannot query that comparison. Let someone consider
replacing an existing goal, asking for advice or proposing a new combination
of known methods even with zero or one apparent way forward.

**Choose attention before choosing a model.** Urgency determines when a
response is needed. Depth depends on what additional thought could change.
An immediate escape can be obvious. An almost certain resignation can still
require careful thought about housing, dependents or an old promise.

| Decision | Evidence available to the person | What the extra effort buys |
| --- | --- | --- |
| Routine | Repeating an authorized act with unchanged requirements | Recheck access, participation and reservations. Act competently without a call. |
| Personal policy | Familiar alternatives and settled preferences | Compare expected costs, commitments, prior experience and the option to decline. Set a reason to review. |
| Local deliberation | Novel evidence, a disputed interpretation, misunderstanding, repeated failure or a plausible missing method | Retrieve relevant episodes and contrary evidence. Seek information, suggest a method, respond or refuse. |
| Extended deliberation | Irreversible commitment, livelihood, major conflict of duties, uncertain succession or risk to a dependent | Compare longer effects, uncertain beliefs, alternatives, terms and reasons to wait. May use the same model with a different task and evidence budget. |

Direct exchanges can need more interpretation. Apply the same right to serious
thought to a stranger facing a private decision. Exclude named status, player
proximity, hidden facts and eventual success from priority. Test adjacent
thresholds with fixed stakes, then change stakes at fixed scores. Record the
reason for escalation or restraint. A close score alone is a weak proxy.

**Remember what matters.** Construct a small, typed packet of current
obligations, goals, dated observations, attributed claims, contradictions
and personally relevant episodes. Start with three to six retrieved episodes
as a development comparison. Preserve binding terms and the most relevant
counterevidence even when testing a short packet. A derived summary retains
source references, observer, uncertainty, date and version. A retraction
invalidates the affected summary. Rebuild it from the original record.
A private interpretation may be wrong and remains attributed. A public reply
gets only authorized material. Test paraphrase leaks as well as exact strings.

**Give decisions consequences.** A response can identify an option, ask a
question, suggest a validated method or propose terms using handles scoped to
that person's packet. The engine checks current reality at execution and can
refuse an impossible step without exposing hidden reasons prematurely.
Negotiation creates a separate decision for each participant. A council acts
through its members, mandates and votes. A summary cannot create memories,
evidence, permissions or agreement. Observe what actually happened before
revising a belief or deciding whether to try again. See [Park et al.](https://arxiv.org/abs/2304.03442)
for the distinction between retrieval, reflection and planning.

## The first measurements on consolidation

Freeze the tested commit, rules, fresh world, scenario, observer set, model
digest, server build, template, grammar, decoding options, thread count, slots,
context, batch shape and device split. Keep the inherited routing unchanged
for the reference. Include setup and measurement overhead. Record privacy-safe
aggregates only in the [engineering record](acceptance/consolidation.md).
Raw packets, per-person inspector data and model replies stay private and local.

| Question | Shortest useful comparison | Evidence or stop condition |
| --- | --- | --- |
| Can the instruments distinguish a real call from a reuse or missed review? | Offline policy and forced stub controls for no offer, filtered offer, declined offer, interruption and successful delivery. Reconcile the journal and research reader. | Separate logical decisions, requests, actual submissions and outcomes. Stop affected comparisons on bad attribution. |
| What does the unchanged route cost? | First live pilot on the pinned 4B. Use a fresh, unentered two-town seed-42 day with an offline twin. Separate cold launch from warm service. Use distinct homes and no prior answers. | Record actual calls, including zero, by role. Compare costs from identical starting circumstances. Divergent histories cannot isolate one model effect. Stop at one day for review. |
| What happens under pressure or in play? | Match a short predeclared shortage with the quiet case. Use a separate private two-turn interaction and an offscreen counterpart with the same evidence. Include known failure, repair, contradictory report and refusal. | Observe actor coverage, changed choice, time to first visible reply and impact on other actors. Run a targeted role probe if the natural day never invoked that role. Keep it out of natural demand counts. |
| Does deeper reasoning help? | Freeze development packets before seeing answers. Hold options and model fixed while varying retrieval. Hold evidence fixed while enabling method search. Finally hold packets fixed while varying policy, model and depth. Reverse order. | Score objective correctness, discovery, grounded disagreement, privacy, downstream effect and cost separately. A changed response alone earns no credit. |
| Does it scale? | Compare one worker or household, 30 residents and a connected 60 at eligible stages. At each measured scale compare quiet conditions and bursts. Follow the 1, 30, 365 and 1,825 day gates before considering 18,250 days. | Measure contention with interactive work and forecast with observed demand, including uncertainty. Repeat affected checkpoints after a rules, model or scheduling change. Keep expansion and E4 confirmation on hold. |

Use a small predeclared development set for model selection. Preserve the
200 fresh objective pairs, two evidence states, two orders, 800 first replies
including invalid ones, 98% validity, 90% paired correctness at fixed order,
95% order agreement and all-four report. Retain the forty two-exchange cases,
200 consequential and separate 200 private decisions if available, blind
preference review and the remaining design checks. Never tune on confirmation.
Count harm by family. Preserve uncertainty where several choices are reasonable.

## A fair local comparison on this machine

On 24 December 2026 the host reported a Ryzen 9 9950X with 16 cores and 32
threads, about 123 GiB of RAM visible to Linux and a GTX 1660 Ti with 6,144 MiB
of VRAM.
File sizes below are decimal GB. The observed files still need digest
verification before serving. No live performance or fit follows from these sizes.

| Candidate | Question worth measuring | Constraint |
| --- | --- | --- |
| Cached Qwen3 4B Instruct 2507 Q4_K_M, 2.50 GB | How does the current route perform on real consolidation prompts? | Preserve the current template and launcher as the control. Measure single-request latency and actual concurrency first. |
| [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) | Does a newer small model improve evidence changes and dialogue without unacceptable delay? | One [Unsloth Q4_K_M file](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/blob/main/Qwen3.5-4B-Q4_K_M.gguf) is about 2.74 GB. Verify backend, chat template, reasoning switch, grammar and peak usage before comparison. If the runtime must change, rerun the control there too. |
| Cached [Qwen3 8B](https://huggingface.co/Qwen/Qwen3-8B-GGUF) Q4_K_M, 5.03 GB | Does CPU-only extended reasoning improve difficult cases enough to justify waiting? | Compare alone, then concurrently with GPU dialogue. Vary CPU threads and measure simulation slowdown. Evaluate partial offload only if it leaves measured headroom. |
| Cached Qwen2.5 1.5B, [Phi-4-mini](https://huggingface.co/microsoft/Phi-4-mini-instruct) or [Llama 3.2 3B](https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct) | Is there an unresolved latency problem or persistent family of errors? | Test only candidates addressing the observed problem. Every role needs its own qualification. |
| Larger [mixture of experts example](https://huggingface.co/Qwen/Qwen3-30B-A3B) | Is there still a high-value reasoning deficit? | Measure weight residency, memory bandwidth, sustained load and tail latency before assuming an advantage. |

The [launcher](../scripts/life_models_setup.py) and optional training script
use `~/.cache/living-world` unless given `--cache`. Run them with
`PYTHONPATH=src` from the repository root. The launcher sets
four slots, 16,384 total context, 12 threads and reasoning off. Check the
actual template and per-slot limits. The [llama.cpp server reference](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
documents slots and memory controls. Verify options against each pinned build.
Measure weights, runtime buffers, KV or other state, desktop use and peak
allocation together. Compare one slot with two and four only if work is
independent. Report p50 and p95 end-to-end latency with sample counts, prompt
processing and generation separately. For sparse samples report individual
times. Bound total tokens including reasoning and retries. Keep reasoning off
for the first short dialogue comparison. Do not store private reasoning text.

## Scheduling, publication and cost

Keep **actor attention** independent of **machine scheduling**. The simulation
decides which question matters. The application binds a qualified local
configuration by role and requested depth before dispatch. Hardware load can
change how long the human waits. It cannot silently make an actor less capable.
Consider different CPU and GPU workers only after measuring one worker.

- Batch independent questions from a common verified state. Separate each
  actor's packet and output. Reconcile answers in deterministic world order,
  independent of worker completion. Check a competing reservation, a withdrawn
  offer, a death, a branch split and a late correction. Invalidated work is
  charged and discarded. Ask again only if a changed decision is still due.
- Use world deadlines for commitments and bounded queue aging for neglected
  work. An interactive request can take a free slot. The clock cannot pass an
  unresolved required decision. A timeout pauses the affected line. A person's
  voluntary deferral needs an in-world reason. No automatic policy or model
  substitution. Nonbinding index preparation may run ahead if always rebuildable.
- Bind request and receipt to actor, role, event and decision instance, line
  and revision, evidence version, options and their order, template, schema,
  model, runtime, sampler, seed and budgets. Retain accepted answers separately
  from pending work. Interrupt before dispatch, after reply, after durable
  acceptance and across publication. Verify single effects and costs after
  recovery. Offline replay consumes receipts without a model. Report unknown
  costs explicitly.

For each role, attention level and population report opportunities per
person-day, who could perceive each opportunity, reviews due and missed,
filtered choices, escalations and reasons, unique people, repeated decisions,
execution and later reconsideration. Audit a stratified sample of **uncalled**
opportunities independently, including distant people, new arrivals, dependents
and individuals without office. Mark objective missed opportunities against
predeclared criteria. Compare similar circumstances across prominence and
location. Report concentration and longest waits. Equal call counts would
say little about equal access.

Record total elapsed time, model service time, queue delay, retries, preemptions,
cache hits, failed and interrupted work, token counts, CPU and GPU utilization,
peak host and device memory, checkpoint bytes, disk growth and replay cost.
Count first replies separately from total attempts. Do not sum overlapping
worker times as elapsed time.

Fifty years at 365 days per year allows **43,200 / 18,250 = 2.367 seconds per
simulated day** on average for the entire history. At constant 60 residents
that is 39.45 ms per resident-day before accounting for shared costs. This
is budget arithmetic, not measured performance or an individual quota.

For each quiet or crisis window, estimate total elapsed time from observed
simulation and storage work plus the additional elapsed cost of inference
under contention. Include starts, recovery, pauses attributable to the job
and uncertainty. Compare predictions against the next checkpoint. Report
the forecast for mixed conditions, a prolonged crisis and a larger population
within the permitted scale. Stop when the conservative projection reaches
twelve hours, instrumentation fails or a private boundary or replay breaks.
If the needed reasoning cannot fit, report the supported scale and the
remaining gap. Never hide the shortfall by suppressing difficult decisions.
