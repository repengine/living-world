# Three generations in one history

**One craft passed from parent to child twice. Two young heirs took possession of money and moved in with a guardian, yet both died of deprivation within eight days.** These histories establish continuity across generations. They also expose the limits of household support during a prolonged shortage.

The local seed-42 founding line `e-generations` reached day 18,250 at revision 611 with 484,733 events. Its checkpoint hash is `e5ea1dcb8baff5bf8a110975c72cf0f5a1646f76c9ef9d827a46f948ea1e732d`. The audit found 98 family apprenticeship paths, 30 teaching paths linking two successive lessons, 14 family succession paths and one path linking two successive estate transfers. It selected three distinct recipients.

## Luz taught Edri, who later taught Evan

On day 5,075, Luz spent an hour teaching Edri to mill grain. Luz had level 3 proficiency. Edri reached level 2. On day 11,918, Edri spent an hour teaching Evan, who reached level 1. The family records identify Luz as Edri’s parent and Edri as Evan’s parent. Both learners were twelve at their respective lessons.

Events 91189–91191 and 266030–266032 record both participants’ time and the gains in `grind`. **Event 266032 directly cites 91191**, linking the second teacher’s earlier learning to the new result. Evan’s last recorded proficiency was 2. The demonstrated lesson accounts for the first level only.

## Elri’s estate passed through Evri to Isva on one day

Elri and Evri both died of deprivation on day 17,329. Evri inherited one coin from Elri. When Evri died later in the same day’s event order, two-year-old Isva inherited two coins. Both estates passed without outstanding debt. The three family members belonged to generations 1, 2 and 3.

Events 471888–471889 and 471894–471895 record the deaths and transfers. **The second inheritance cites the first.** Pip then took responsibility for Isva and brought the child to Pip’s lodging in Greyhaven (471896–471897). Isva died of deprivation on day 17,337 (472893). The ledger tracks balances, so it cannot identify whether a specific coin passed through both estates. The order of deaths within one day also matters to this result.

## Gret’s grandchild Berren inherited from Delly

Gret gave birth to Delly in Alderwick on day 1,718 (21055). Delly died of deprivation on day 17,331 (472159), and sixteen-year-old Berren inherited 30 coins with no unpaid debt (472160). The family records identify Delly as Berren’s parent. The death cites the birth, and the inheritance cites the death.

Pip took responsibility for Berren and brought the teenager to the same lodging as Isva (472161–472162). Berren subsequently inherited nine coins from Delren and eight from Tama (472379 and 472539). On day 17,335 Berren died of deprivation, leaving 27 coins to Pip (472684–472685). These transfers show how property and care obligations changed hands. They do not explain why food remained out of reach.

## How much the three cases establish

The paths overlap. Evan and Evri were siblings, and Pip became guardian to both young heirs. The two estate cases occurred within two days of each other during a cluster of deaths. They provide one demanding example of succession under pressure. They cannot estimate survival after inheritance across independent crises or establish that a particular guardian could have prevented these deaths.

## Selection and verification

Run the following from `v4/` against the completed founding line. Add `--home` if the journal lives outside the default lab directory.

```sh
PYTHONPATH=src .venv/bin/python scripts/community_lineage.py --line e-generations
```

A read-only SQLite connection to the original location failed in the sandbox. The audit ran against a temporary copy taken while the database was stable and had no outstanding write-ahead log. The script opens the journal read-only. It checks the final checkpoint and the checkpoints containing selected events against their recorded hashes. Every event must be numbered in sequence, carry a nondecreasing timestamp and cite only earlier events. The separate replay check covers the full simulation. The selected source revisions were 60, 172, 400 and 580. A separate check verified revision 581 for Isva’s subsequent death. Day numbers count elapsed days from zero.

Each candidate names three distinct people with increasing generation numbers. A teaching sequence requires a former student to teach the same skill to someone in a later generation. A family apprenticeship requires two documented births followed by a skill gain for the grandchild. The instructor may come from another family. Each gain needs an instructor, a lesson, a matching proficiency change and a result consistent with the recipient's final skills. Estate paths require a recorded death, named heir and matching probate terms, with coin or outstanding debt changing hands.

Selection favors different kinds of evidence, then fewer shared names. Among ties it prefers consecutive teaching, consecutive estates, family succession, family apprenticeship and inheritance followed by teaching, in that order. The earliest completion wins remaining ties, followed by path length and names. A recipient appears at most once. Candidate counts include overlapping paths.

A source link shows what the journal carries forward. It cannot establish what would have happened without an earlier event, how well a lesson was understood, or whether the family relationship mattered more than access to a particular instructor. A teacher's later proficiency may reflect other experience as well.
