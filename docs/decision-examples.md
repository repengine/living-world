# What a person can do, remember and reconsider

These references suggest ways to test the [roadmap](../ROADMAP.md).
Each comparison changes a circumstance or channel that a person can experience.
Record what they learned before judging their choice. The historical examples
provide no evidence that The Living World meets a requirement.

## Sources and their limits

**RimWorld.** I inspected the Steam Core definitions in 1.7.5041 rev1065,
build 27448281. Paths below start at `RimWorld/Data/Core/Defs/`.
These are data declarations. Timing and outcomes in live play require a separate
observation. Ludeon's [description of the storyteller](https://rimworldgame.com/index.php?lang=en)
explains its role in choosing incidents. In The Living World, a dramatic result earns no
extra weight in the decision about who gets to think.

| Source | What the file distinguishes |
| --- | --- |
| R1 · `ThinkTreeDefs/Humanlike.xml` lines 246–278, 361–369 and `ThinkTreeDefs/SubTrees_Misc.xml` lines 7–40 | Emergency work and starvation have dedicated checks. Eating, resting, recreation and ordinary work also appear in a priority comparison. |
| R2 · `WorkGiverDefs/WorkGivers.xml` lines 689–736 and `JobDefs/Jobs_Work.xml` lines 263–268, 362–391 | Supplying construction and finishing it are different jobs. Food delivery and feeding a patient have distinct drivers. |
| R3 · `RecipeDefs/Recipes_Production.xml` lines 356–388 and the community [bill reference](https://rimworldwiki.com/wiki/Bill) | A recipe specifies inputs, unfinished work, skill and output. The reference describes when a different worker can be ineligible to continue. |
| R4 · `ThoughtDefs/Thoughts_Memory_Social.xml` lines 67–100 | One insult has distinct effects on opinion and mood, lasting twenty and two days respectively. Those durations belong to this game. |
| R5 · `JobDefs/Jobs_Joy.xml` lines 4–66 and `JobDefs/Jobs_Work.xml` lines 60–66, 369–376 | Recreation occupies time. Rescue and treatment have separate interruption and work rules. |

**Dwarf Fortress.** Steam build 27449225 ships `release notes.txt` headed
53.18 at line 39. Individual data packs have their own versions. Paths below
start at `Dwarf Fortress/`. Development logs describe dated examples and bugs.
No compiled code, saves or live play were needed for this comparison.

| Source | Observation |
| --- | --- |
| D1 · [Bay 12, 28 October 2015](https://www.bay12games.com/dwarves/dev_2015.html) and `release notes.txt` lines 79–87 | An argument can satisfy one participant and displease another. The 53.16 notes describe separate decisions by a patron and server. |
| D2 · [Bay 12, 19 December 2016](https://www.bay12games.com/dwarves/dev_2016.html) | A supposed friend cultivated an informant. Each person interpreted the same relationship differently. |
| D3 · [Bay 12, 21 October 2017](https://www.bay12games.com/dwarves/dev_2017.html) | A private handover revealed a recognition bug masked by bystanders in a busy hall. |
| D4 · [Bay 12, 18 May 2018](https://www.bay12games.com/dwarves/dev_2018.html) and `release notes.txt` lines 1340–1347, 1362 | Grouping similar memories helps preserve other experiences. Revisiting an experience can affect values and personality. |
| D5 · `data/vanilla/vanilla_entities/objects/entity_default.txt` lines 369–435, 608–617, 663–671 | Ethics and values are data. In this example a monarch inherits, a mayor is elected and an appointed broker has trade responsibilities. |
| D6 · `data/vanilla/vanilla_reactions/objects/reaction_other.txt` lines 138–181 and `release notes.txt` lines 49–56 | Several objects can receive a glaze through material constraints. The December notes distinguish workshop load and describe a worker repeatedly trying the same plant. |

## Comparisons to carry into the existing phases

| Phase and source | What to vary and what to observe |
| --- | --- |
| 3 · R2, D3 | Stop after taking an order, during travel, after production, and after delivery. Contrast no stock, revoked access and successful delivery on credit. A successful prerequisite cannot complete a larger purpose. Repeat with no bystander. |
| 4 · 4C, 4D, 4E · R1, R2, D1 | A guardian collects food. Move the recipient or let another carer feed them first. Compare delivery, actual intake, displaced work and the next response. Transfer to a shelter offer that a host can withdraw. |
| 5 · 5A, 5B, 5C · D3, D4 | Hold both parties' direct evidence constant in private and public. Send a later report to an absent creditor. Retract it, keeping a second independent source. Check who trusts which account and when, including after consolidation of memories. |
| 6 · 6A, 6B, 6D, 6E · R1, R4, D4 | Vary evidence of missed pay, settlement and repetition. A worker may be calm and still demand a deposit. Compare an informed preference for stability with a never-seen alternative, including when all existing aims are occupied. |
| 7 · 7B, 7C, 7E · R3, D6 | Have a person infer a possible use of a material, then test a different object and an incompatible one. Transfer the reasoning to a nonmaterial undertaking needing permission. A proposal earns no goods or assent. |
| 8 · 8B, 8C, 8E · D1, D3 | Let a buyer reconsider, a provider refuse and a witness report inaccurately. Check whether terms ever existed and whether a partial delivery meets them. Transfer to a mutual service agreement. |
| 9 · 9A, 9B, 9E · R4, D1, D2 | One participant enjoys an argument, the other feels used. Vary an apology and later trustworthy action independently. Check a subsequent recommendation and disclosure. Keep each party's assessment private. |
| 10 · 10A, 10B, 10C · R2, R3, D6 | A worker leaves a half-finished item. Another notices it. Change permission, transferable skill and access to the tool one at a time. Preserve credit, prior labor, title and waste even if completion fails. |
| 11 · 11A, 11B, 11E · R3, D6 | A backlog may lead the boatmaker to inquire about transferable skills. The tailor might counter, decline or set up independently. Test a kiln with competing orders and a broken mold. Do not supply the partner or preferred solution. |
| 12 · 12A, 12B, 12E · R5, D1 | Compare enjoyable solitary work, an argument, an unwanted invitation and a chosen gathering that displaces paid work. Follow a skill or relationship after the group disperses. |
| 13 · 13B, 13C, 13E · D2, D5 | An officer can be informed yet lack authority. Revoke a delegation before signature, replace a delegate and check what the successor can learn from actual records. Retain dissent by people who lost a vote. |
| 14 · 14B, 14C, 14D · R5, D3 | A witness sees a rescue but misses the injury. Check aid, access to treatment, testimony and return to work separately. Contrast a false accusation with a witnessed assault. |
| 15 · 15C, 15D, 15E · D4, D5 | Inherit the workshop without inheriting a public appointment, technique or private grudge. Contrast training before death, a surviving record and no channel. Trace consequences for creditors and workers. |
| 16 · 16A–16E · R1, D2, D4 | Urgency, ambiguity and life impact can vary independently. Compare an obvious emergency, a difficult but minor purchase, a high-stakes near-certain choice and a consequential situation with no apparent solution. |
| 17 · 17D, 17E, 17F · D2, D3, R4 | Return after winter. Learn through visible work, correspondence, disagreement or absence. Repeat with a newcomer and an uninvolved history. An inspector's explanation cannot stand in for a conversation the player can have. |
| 18 · 18A, 18B, 18D · D5, D6 | Change which office can authorize spending and which materials the method accepts in setting data. Check the same rules across authored and generated worlds. |
| 19 · 19A, 19B, 19F · R1, D6 | Check persistent repeated attempts, work delayed by competition, and people whose opportunities expire unseen. Distinguish a legitimate renewed attempt after a change from wasting every review on an unchanged barrier. |
