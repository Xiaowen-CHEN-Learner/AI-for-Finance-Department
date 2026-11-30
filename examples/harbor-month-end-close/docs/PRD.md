# Product Note: An Assisted Month-End Close

[Example overview](../README.md) · [Results](../RESULTS.md) · [Method](METHOD.md) · [What changed](CHANGELOG.md)

One page. Version 0.2 of a prototype on synthetic data. Not a released product.

## Problem

A finance team of three closes a three-entity group each month. The business case in this repository puts the work at 240 hours a month. Most of it is not analysis. It is reading exports that disagree on format, mapping and matching them, and copying figures into a pack. Errors enter at each handoff and are found late, if they are found.

## Who it is for

| User | Needs | Does not need |
| --- | --- | --- |
| The analyst who prepares the close | A group statement that ties to the source files, and a list of what to chase | A tool that fixes rows without saying so |
| The controller who reviews it | To see every row that was kept out, every difference, and where each figure came from | A longer review than the one done today |
| The CFO who signs the pack | Figures that cannot drift between the ledger and the text | Commentary whose causes nobody has checked |

## What it does

1. Reads each entity's export by an approved profile. A row that fails is rejected with a code and listed. Nothing is repaired or guessed.
2. Consolidates: translates at the approved rate, matches intercompany, eliminates only what matches, and tests the result against thirteen release controls.
3. Explains the gap to budget with a bridge that adds up to the cent.
4. Lets an AI model write the commentary from a list of facts. The model never types a figure. A cause needs a note from the business.
5. Stops at each gate: no pack from a draft, no pack from commentary that fails its checks.

## What it will not do

Post to a ledger. Decide a cut-off, a mapping or a cause. Sign anything. Each of those stays with a named person.

## Measures

| Measure | Target for a pilot | Now | Source |
| --- | --- | --- | --- |
| Planted errors caught | 90% of runs | 88% (67% with the playbook controls alone) | `RESULTS.md` section 1 |
| Kinds of error never caught | 0 | 1: an invoice dated into the wrong month | section 1 |
| Legitimate unusual documents raised for review | Under 50% | 84% | section 2 |
| Error left in EBITDA after a clean run | Under the $7,500 materiality line | $4,501 in the worked example | section 3 |
| Commentary figures traced to the ledger | 100% | 100% (87 figures) | section 4 |
| Wrong-in-meaning sentences caught | Not a target for code: the reviewer's job | 4 of 12 | section 4 |
| Time saved on the close | 46% of baseline hours, the business case | Not measured | `pilot/PROTOCOL.md` |
| Reviewer minutes per close | To be set from the pilot | Not measured | `pilot/PROTOCOL.md` |

The targets are the author's proposals. Nobody has agreed them.

## What the evaluation changed

- **Five checks were added.** The playbook controls prove that what arrived was read and added up correctly. They cannot see a row that is wrong but well formed, or a row that never arrived. That took the catch rate from 67% to 88%.
- **The cost of those checks became the main open question.** They fire on the legitimate twin of every error they look for. So the pilot now measures review time, not only preparation time.
- **The reforecast was demoted.** It does not beat the budget on this data. The pack calls it a run-rate calculation and keeps it apart from anything management has said.
- **Causes were tied to notes.** The first commentary could state any cause. Now a sentence that gives a reason must cite a note from the business, and must be about that note's subject.

## Open risks

- The catch rates come from errors the author thought of, on a company the author built. They are an upper bound.
- A reviewer who clears 84% false flags a month will stop reading them. Thresholds per client, and a way to mark a pattern as known, are the next work.
- The business case is untested. If the pilot shows under 40% of hours saved, payback takes more than a year.

## Next

1. Run the pilot with five or more people who have closed a real month.
2. Have a finance professional review the method and the pack.
3. Add a check for a recurring document that arrives once too often. It is the one way this data offers to catch the wrong-month invoice.
4. Run Version 1 and Version 2 of the playbooks blind, with an AI agent on each, on the same files.
