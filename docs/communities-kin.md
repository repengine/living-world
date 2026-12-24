# Cooperation, family and succession

In the coast setting a relationship belongs to a particular person. Ruan can feel indebted to Alys while she distrusts him. A household can share provisions. Its members still decide separately whom to help and what to promise.

## Try it in play

Use a branch with a resident or a new arrival. The [execution rules](execution.md) use a shared local site and distinguish proposing a visit from spending time together. Both people have to be available for the visit itself. A proposal leaves a pending invitation. It expires after four days. Acceptance of a promise or joint project gives people three more days to deliver. Travel, illness, lack of supplies and a change of heart can intervene.

| Example action | What happens |
| --- | --- |
| `visit Ruan` or `gather Ruan` | Ask to meet. After agreement, other available residents may choose to join a gathering. |
| `pledge 2 food Ruan` | Offer two portions to Ruan. His acceptance records the promise. |
| `accept Alys`, `decline Alys` | Answer her pending proposal. An initiator can also withdraw a pending offer with `decline`. |
| `fulfill Ruan` | Deliver the exact promised quantity from your own supply. |
| `project supper Ruan` | Offer one grain if Ruan brings one fuel and cooks. |
| `contribute Ruan` | Supply your part of an accepted project. For supper, the grain donor goes first. |
| `aid 1 food Hale`, `care Meg`, `forgive Bran` | Transfer a portion, give an hour of care, or release a grudge while keeping the memory. |
| `accuse Bran Hale`, `gossip Bran Hale`, `correct Bran Hale` | Make an unsupported theft allegation about Bran to Hale, pass on an existing report, or withdraw your allegation with that listener. |
| `partner Ruan`, `family Ruan`, `separate Ruan` | Propose a partnership, propose having a child together, or end a partnership. |
| `adopt Effie Iona` | Ask Iona, the guardian, whether you can adopt Effie. |
| `will Kit`, `contest Iona` | Name a local successor or challenge the late Iona's estate as a competing claimant. |
| `travel Alderwick`, then `migrate` | Complete the journey before establishing your own local household. |
| `leave 30`, `return` | Depart for thirty days or return earlier if the outside route is open. |

## What changes a decision

Private bonds track trust, affection, familiarity, respect, resentment, gratitude and outstanding favors. Repeated care remains work. A run of routine care from the same person adds no new social debt for each day. A remembered injury can deter cooperation. A refusal, an unsuccessful attempt witnessed by both participants and a broken promise with no attempt carry different consequences.

Alys can offer to cook together when she has grain and lacks a way to eat. Her decision uses her own supplies, public food availability, the price she faces, access to pooled provisions, her hunger and her remembered ties. She cannot inspect Ruan's purse to predict his response. He weighs his own need against his feelings about her. The project draws from both people only when they are present and both have contributed. The ordinary hearth recipe produces the meal. Two contributions point back to one agreement. Neither participant automatically forgives the other.

If a named neighbor cannot supply food or water, the resident remembers
whom they asked. When the need is urgent, they can try a second person or
ask publicly the next day. Someone who has heard that their cash claim
went unfunded can seek a meal directly. They will reconsider the cash
claim after the next weekly levy. The treasury can still be empty.
Silence alone does not damage trust. A broken commitment can.

Reports preserve the speaker, original evidence, individual confidence and subsequent transmissions. A listener can act on a false claim. The claim has no authority over physical facts. A withdrawal travels through actual conversations. Private memory summaries retain ten recent experiences, twenty milestones and eight active reports. The journal keeps the underlying events and their causes.

## What passes between generations

- Founders have explicit prior kin and care arrangements. Sharing a house alone creates no parentage. Adults can form partnerships after independent agreement. Autonomous proposals ordinarily require four established contacts spread over at least 120 days. Guardianship remains relevant to kinship after majority.
- Planning a child is a second agreement. The simplified human model uses complementary reproductive capacities, a carrier aged 18 through 43, health checks, 280 days to birth, 56 days of recovery and at least 840 days between plans. This is a simulation convention. It does not model fertility treatment or obstetric complications.
- A newborn gets a distinct identity, family links and varied starting aptitudes and traits, with no inherited skill levels or newly minted goods. Daily care costs available work time. Children learn expectations from a particular caregiver. A pupil can seek a lesson. The teacher can decline. A lesson consumes one hour for each participant and does not select a career. Repetition, aptitude and the instructor's ability limit what can be learned.
- Serious illness and frailty carry a four-day warning before a seeded crisis check. Giving care can change the result. A caregiver can nurse someone in need with `care Meg`. A guardian or a parent living with a child can use `supervise 2 Effie` to spend two hours looking after them. The child is occupied and spends no work hours. Bereavement, future duties and the need for a replacement guardian outlast the death.
- Creditors receive available coin first. Outstanding claims and obligations pass to a successor when possible. A living named heir comes first, followed by a partner, children, parents, siblings and adult housemates. Unclaimed goods and money go to local public accounts. A competing claimant has thirty days to challenge. A ruling after three days may redistribute remaining inherited coins. The ruling does not divide land.
- Travel is distinct from settlement. A parent who controls a home can invite another parent to share childcare. Displaced people can settle elsewhere. Outside trips preserve the named traveler and possessions. Activities beyond the region are abstracted. A closed route can delay a return or a family notice.

## Paired offline checks

Run from `v4/` with `.venv/bin/python -m pytest tests/test_communities_kin.py tests/test_communities_social.py`.

1. In the supper fixture both neighbors resent each other. Both have missed four meals. Alys has one grain and Ruan one fuel. With no purchase available they cooperate, spend those inputs and receive one portion each. With enough coins for Ruan to buy one portion, the same offer is refused. Neither input is spent. Both branches retain the prior resentment.
2. In the correction fixture Hale's unsupported report costs Ruan a portion of assistance. With the same hunger, supplies and personalities, a direct retraction restores the offer. Neither history contains a theft.
3. Family tests follow a child into parenthood, a debt and creditor through succession, and inherited farmland through two transfers. The test that blocks the road checks both the absence of an immediate notice and later receipt.

These are deterministic comparisons. They establish that changing the given circumstances can change the outcome. Local model evaluations, long-run population stability and sustained player experience need separate evidence.

A gift and an offer of help with the same supplies require the same
minute and the recipient's participation. A parent can provide held
portions directly. If a purchase is needed, only the handoff at the end
of that hour occupies the recipient. A refusal, an occupied recipient and
a completed act have different consequences.
