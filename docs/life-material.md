# Work, property and public accounts

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

The D experiment starts from a fresh opening. Its physical and financial records live in
`World.material`. The clock calls the functions in `life/material.py`. They share the
world's people, inventories, titles, offices and signed employment terms. The other files
in `life/` separate workmanship (`assets.py`), production and commerce (`economy.py`),
money and authority (`finance.py`), evidence and custody (`justice.py`) and persisted
records (`material_types.py`).

## What happens without a new decision

* Every completed four hours of work settles a shift. Shorter periods accumulate.
  A missing crew, unusable equipment, illness, weather or an absent input can cost
  a shift. The event records the individual result. Boats need a crew, working gear
  and non-storm conditions. Crops need seed, land and time in season. The mill and
  kitchens draw down grain, flour, fuel or fish. Farm work follows the inherited
  90-day season, so the first month exercises sowing and cultivation.
* At 05:00 standing buyers request enough food to reach four portions, subject to
  personal limits, stock, funds and the local seller's mandate. The starting position
  in the queue rotates by day. A funded shared purse may pay for a member. Some
  dependents have a named supporter. This abstracts routine delivery within a town.
  A new trade between two residents requires agreement and attendance.
* At midnight weather and use wear components, excess food and fish spoil, and
  merchants publish the next local quotes. Low supply, unfilled demand and new
  circulating money affect price. Office spending limits reset, levies fall due,
  wages in arrears can clear, support is paid where funds allow, members contribute
  according to their arrangements and weekly leases come due. Unpaid rent creates
  a personal claim. No one decides to desert, steal or borrow on a timer.
* Real cargo travels in lots. The payer is debited and the sender parts with the
  goods at dispatch. Only the remainder of the lot enters stock at arrival.
  The named merchants' standing weekly orders have volume and spending limits.
  Pending lots count toward supply. Orders can fail when outside stores run out.
  Private spot purchases recheck the posted price, available units and funds at
  completion. They can partially fill. Agreed exchanges require exact terms.

## How to trace a lasting change

The inn begins with a leak. Compare the same roof repaired by two differently trained
workers. Access and a spare part are necessary. The outcome records the draw, repairer,
scrap, quality, remaining defect and change in condition. A sufficiently complete repair
seals the leak and restores a usable room. The component with the lowest condition
limits the asset. Later wear can reopen the leak. A person away from the inn retains
their dated observation until new evidence arrives.

Skill has familiarity, understanding and judgment. A sourced challenge supports at
most three diminishing gains in a given context. The person's relevant aptitudes
limit progress. Mastery requires high values on all three measures, at least five
contexts and two techniques. A demonstration is bounded by the teacher's competence.
Only actual practice supplies judgment. The social appointment resolver supplies
the time and agreement of both participants.

An experiment costs a sample even on failure. A confirmed technique can affect later
work and pass to a sufficiently prepared pupil. The field-notes test lets a grower
verify wool mulch, record the method and die. The heir gets the notebook. Only a
legible reading conveys the method. A damaged copy retains provenance and incomplete
testimony. The demonstration compares a damaged branch with the intact original.

## Public money, hardship and danger

Every pay claim names a payer and creditor. Authorization, quorum, spending limit
and actual cash constrain payment. Assuming a merchant’s viewpoint suspends personal
routines while existing signed public and commercial mandates continue until withdrawn.
Withheld wages survive a departure. A named
officer can divert funds. A separate member must inspect the account to uncover a
discrepancy. Minting and counterfeiting each consume iron. Retiring currency takes
coins out of treasury holdings up to the outstanding lawful issue. Covert forgery
can contribute to later price pressure without appearing as an authorized issue.

Theft draws from food stocks. An ambush needs an arriving lot on the appropriate
route. Each witness has their own information path. An official can investigate
first-hand evidence, corroborating reports or documentary evidence. Arrest requires
a verified case, physical presence and a resolved attempt. Brief detention can
interrupt work. Unobserved loss alone supplies no suspect to an official.

Death transfers personal goods, money, outstanding claims, titles, incoming deliveries
and records to the first living household claimant. An estate without a claimant
remains held. The next eligible adult member can act as office chair. Authority
personally granted to someone who died lapses. Their knowledge remains historical.

For controlled experiments, `material.shock(w, kind, days)` applies a finite
`war`, `rebellion`, `blight` or `blockade`. War delays new shipments and removes
visitor receipts. Rebellion leaves taxes in arrears and interrupts appropriations.
Blight prevents new crop or dairy output. A blockade prevents new shipments.
The ordinary calendar introduces none of these events.

## Evidence and limits

Run `.venv/bin/python -m pytest -q tests/test_life_material.py` from `v4/`.
The tests construct specific pressures and exercise the resolvers offline. They
cover balanced stock including freight, cash including issuance, unpaid wages,
consent boundaries, interruption, recovery, damaged records and invalid snapshots.
They demonstrate reachable consequences. They do not measure how often an autonomous
person chooses these actions or the quality of private reasoning.

The opening uses two named towns, a finite outside counterparty and simplified
service contracts. Daily posted prices and weekly purchasing approximate bargaining.
There are five candidate technique experiments. Discovery remains limited to those
operations. The archery insight can be learned and transmitted. An archery encounter
that uses it remains future work. Drill mastery, long-term growth and unusual applications need further
field trials. The justice model ends at temporary detention. It does not simulate
a court hearing. Succession uses household and office order without contested wills.
