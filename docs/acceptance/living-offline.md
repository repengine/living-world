# C19 readiness

All evidence below uses local simulation and deterministic replies. No subscription was used in these checks.

## Controlled situations

| Situation | Observable discriminator |
|---|---|
| Survey loss | Giles misses meals. Restoring the two strips removes the early deficit. |
| Secure farmer | Ari works for three months without a missed meal. No imposed ambition change. |
| Missing oak | Bess can do maintenance, but the hull waits on a paid delivery and a shift. |
| Tool failure | Hal loses output until he can obtain a replacement part. |
| Inn | Fara's patch releases a room only at completion. A guest then takes capacity. |
| Family | Kit and Ewan retain separate impressions. Iona hears only the public remark. |
| Conversation | Separate calls alternate at two-minute intervals, and a closed reply ends the exchange. |
| Learning | Bran can decline Bess's lesson and later propose help. Shared work and withdrawal are recorded. |
| Exchange | A second attempt to sell the same boards fails. Loans create debt and lending preserves title. |
| Migration | Sol travels to the Keep, faces Piers's independent acceptance or refusal, and can return. |
| Rumour | A delayed report about a fire reaches Bess without changing the mill or informing Bran. |
| Withdrawn offer | Alys sees the same terms before setting off. Only a still-open order pays for her cargo at the Arcade. |

Additional tests cover transfers of use rights, an order and a decision to accept it, expired terms, personal review, plans and conflicting evidence. The three controls hold ordinary scheduling constant. One, two and four workers and an interrupted provider reproduce the same final state. Corrupt intermediate hashes fail replay. The previous A9 and B15 live heads replayed offline at revision 25 each.

Two independent twenty-command branches after a playerless day cover a newcomer and Kit. Both replay, preserve the source and contain no character decisions for their player. A separate 90-day absence exercises accumulated material pressure. Offline interactions include fixture responses. The live sample is playerless.

## Endurance

Run `PYTHONPATH=src .venv/bin/python scripts/living_soak.py` from v4. Each run checks state, event audiences, material conservation, causal order and serialized restoration. These long calendar tests release events after checking each day. Journal replay is tested separately.

| Population | Horizon | Observations |
|---|---|---|
| Greyhaven alone, seed 42 | 365 days | 3,749 private decisions, 298 cargo arrivals, no missed meals |
| Both, seed 42 | Day 1 | 38 decisions, 1,452 events, 209 coastal and 216 inland portions |
| Both, seed 42 | Day 30 | 648 decisions, 125 arrivals, no missed meals |
| Both, seeds 42–46 | 90 days under stress | Damaged vessel, low coastal stores and three extra days of import delay. 140–177 missed work events. |
| Both, seeds 42–46 | 365 days | 7,913–8,282 decisions. Giles missed 334–346 meals. |
| Both, seed 42 | 1,825 days | 2,484,691 events and 7,736 arrivals. The two markets had 399 and 418 portions left. Bran missed 114 meals, Giles 1,795 and Ivo 360. |

Early iterations revealed double provisioning, crew settlement order dependence and a collapse after iron depletion. Partial orders, spare parts, scrap recovery, maintenance and rest now allow recovery. Chronic hunger remains possible under an unchanging work policy. No claim of social adaptation follows from these fixtures.

## Forecast before C20

> **Historical reference.** The C20 instructions and budget below expired
> with the [recorded trial](living-day1.md). The [current design](../../DESIGN.md)
> permits local inference only for private simulation and research.

At B15's observed average of 16,035 tokens per submission including cache, the 38-decision offline day would imply about 609,000 tokens. One new exchange and one follow-up per decision could raise that to 114 requests or 1.83 million tokens. The 150-attempt ceiling would be about 2.41 million at that prior average. Neither the count nor the weekly percentage is predictable from token totals. The 648-decision quiet month would be roughly 10.4 million tokens before meaningful exchanges. No live month is approved.

Use one GPT-6 Luna worker at low effort, standard speed and subscription access. Count all submissions including rejected ones. Stop on missing usage, a changed window, failed reconciliation, two additional weekly points, 150 submissions or hour 24. Preserve accepted but unpublished decisions. Use the exact same history if a subsequent cap is agreed.

V4 CI passed 120 tests with 97% overall coverage. Each nonempty new runtime module reached at least 94%. Both inspector viewport sizes passed alongside the existing release browser and soak checks. The installed project context skill validated. The repository-wide guard passed in a clean checkout of the index. A pre-existing removal of the root SKILL.md still prevents the same guard passing in the working directory.
