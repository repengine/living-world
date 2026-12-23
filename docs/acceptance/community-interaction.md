# Can a player change what happened?

**Nine of twelve opportunities still differed from inaction after ninety days.**
Two estates changed hands in part. A proposed partnership and a decision about
having a child went ahead only with agreement. Three public votes made no
difference beyond the testimony itself. Casual encounters mostly affected the
relationship between the two people. This was a test of agency and persistence.
It does not establish the quality of extended free-form play.

## Enter a moment yourself

This section contains spoilers. On the local founding line `e-generations`, use
**Choose a different date**, enter the elapsed day and choose the resident in
the table. Choose a new story name. If you want the comparison conditions,
use **Standing order** and enter `authorize routines`. The character can then
eat and work while you wait. To follow the alternative history do nothing about
the event, or try your own response.

| Day | Resident | Situation | First response | Alternative | Difference still observed at day 90 |
| ---: | --- | --- | --- | --- | --- |
| 1 | Ada | Ewan’s nomination | support Ewan | oppose Ewan | None in measured outcomes |
| 1,715 | Ada | Vera’s visit | accept Vera | decline Vera | Relationship |
| 8,725 | Alle | Torle’s gathering | accept Torle | decline Torle | Relationship |
| 11,515 | Ari | Evly’s road hearing | support Evly | oppose Evly | None in measured outcomes |
| 4,615 | Pip | Vera’s estate | contest Vera | give 1 coins Ada | Ruling, cash and relationship |
| 7,225 | Tamsa | Toren’s offer | accept Toren | decline Toren | Partnership, finances and relationship |
| 330 | Sol | Anya’s family plans | accept Anya | decline Anya | Pregnancy and relationship |
| 1,655 | Piers | Gret’s proposal | accept Gret | decline Gret | Relationship after unfulfilled work |
| 5,185 | Rosa | Levin’s visit | accept Levin | decline Levin | Relationship |
| 485 | Levin | Clare’s gathering | accept Clare | decline Clare | Relationship |
| 11,695 | Ari | A later road hearing | support Evly | oppose Evly | None in measured outcomes |
| 2,185 | Kit | Iona’s estate | contest Iona | give 1 coins Ewan | Ruling, cash and relationship |

### Three consequences worth inspecting

- Pip's challenge to Vera's settlement resulted in an adjusted ruling. Ninety
  days later Pip held 184 coins after the challenge, 144 after helping Ada
  and 145 after staying out of it. The difference in the purse includes all
  subsequent activity.
- Sol's decision to accept Anya's proposal resulted in a pregnancy. Declining
  left six points of resentment in Anya's view of Sol. Inaction left none.
  The observation window ends before a child could be born.
- Piers agreed to a project without following through. By day 90 Gret's trust
  in him was 34 and resentment was 24. Refusal left trust at 55 and resentment
  at zero. Inaction left trust at 58. Accepting a proposal does not fulfill it.

## Reproduce the matched test

```sh
PYTHONPATH=src .venv/bin/python scripts/community_branches.py --through 441 --list
PYTHONPATH=src .venv/bin/python scripts/community_branches.py --through 441 --prefix another-study
```

Revision 441 was the last saved checkpoint when sampling started. This
freezes the eligible period through elapsed day 13,165. The sampled cases
are open at checkpoints. The script spaces its search by 29 revisions and
takes one of each kind before repeating. It checks adult availability,
earlier witness records and local access. It discards no response based on
the outcome. This favors longer deadlines and situations involving adults.
The first fifteen-year development control found only eleven opportunities
under the original three-per-kind limit. Adding witnessed probate, an
explicit sampling horizon and round-robin selection made the resulting
sample reproducible. Repeated road hearings are retained.

For each opportunity, three resident branches start from exactly the same
revision. All authorize familiar routines, then try the named responses or
wait without intervening. A matched observation at two hours accommodates
the different action durations. The later observations are seven and ninety
days from entry. All 36 reached the last observation and replayed. All 24
active attempts produced the expected type of response. None was blocked.
At two hours all twelve had at least one difference. After seven and ninety
days nine still did. The votes were recorded even where there was no lasting
difference.

The comparison tracks trust, resentment, affection, obligations, holdings,
health, roof condition, residence, kin, pregnancy, livelihood, life, active
business, rulings, local rights and public totals. A new event number, an
extra line of dialogue and a different digest are insufficient. Changes in
unrelated public totals may reflect later random stream differences. All
nine positive cases have at least one difference for the two people involved.

Identical private situations in one matched test reuse their saved decisions.
The key binds the model, complete prompt, grammar, clock and seed. Changed
questions go to the local model. The 36 records contain 119 decisions,
including 13 new submissions totaling 2,528 input and 78 output tokens.
Receipts carry original timing, so summing replayed receipt costs would
overstate the new work. Each arm saves its own copy for independent replay.

Use `make community ARGS="--line e-intervention-5-timely inspect"` to follow
a source in the local study. The matching comparison suffixes are
`different` and `ignore`. These branches contain private research evidence.
