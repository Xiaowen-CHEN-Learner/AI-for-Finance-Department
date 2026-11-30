# Review Record

Follows `templates/REVIEW_RECORD.md`. Written by the workflow. No person has reviewed this run.

## Run identification

| Field | Value |
| --- | --- |
| Run ID / engagement brief | HARBOR-2027-09-S1 / `ENGAGEMENT_BRIEF.md` |
| Workflow / internal version | `examples/harbor-month-end-close`, version 0.2.0 |
| Entity, period, currency, scenario | HBS-US, HBS-AN, HBS-EU; 2027-09; USD; actual against budget v2 |
| Source versions / output versions | submission 1; hashes in `run_manifest.json` |
| Preparer / preparation date | The workflow; date not recorded so that the run can be reproduced |
| Tools used / execution limitations | Python standard library. Synthetic files only. No accounting system was read or written |
| Module status | Draft — incomplete |

## Checks performed

| Check ID | Requirement | Expected result / tolerance | Observed result | Evidence location | Status |
| --- | --- | --- | --- | --- | --- |
| CHK-001 | Completeness | Pass, or not applicable with a reason | 5 of 5 expected files read; 3 source rows rejected and listed | `release_controls.csv` | Fail |
| CHK-002 | Source integrity | Pass, or not applicable with a reason | 3 of 5 files carry a source control total; 0 file(s) do not reconcile | `release_controls.csv` | Pass |
| CHK-003 | Mapping | Pass, or not applicable with a reason | 1 unmapped account(s), 0 invalid dimension(s) | `release_controls.csv` | Fail |
| CHK-004 | Duplicate and join | Pass, or not applicable with a reason | 1 exact copy(ies) excluded, 0 conflict row(s) held, 4 possible duplicate row(s) flagged | `release_controls.csv` | Pass |
| CHK-005 | Period and scenario | Pass, or not applicable with a reason | 1 row(s) outside the period or undated; budget version is the approved one | `release_controls.csv` | Fail |
| CHK-006 | Currency | Pass, or not applicable with a reason | HBS-US USD at 1 (USD-PAR); HBS-AN USD at 1 (USD-PAR); HBS-EU EUR at 0.9506 (FX-EURUSD-2027-09-AVE) | `release_controls.csv` | Fail |
| CHK-007 | Entity reconciliation | Pass, or not applicable with a reason | Absolute amounts in the ledger equal the accepted amounts of each entity's files | `release_controls.csv` | Pass |
| CHK-008 | Accounting integrity | Pass, or not applicable with a reason | Document-level income statement only; no trial balance or journals in scope | `release_controls.csv` | Not applicable |
| CHK-009 | Intercompany | Pass, or not applicable with a reason | 2 pair(s) compared from both sides; 2 open; unresolved difference 1960.27 USD | `release_controls.csv` | Fail |
| CHK-010 | Consolidation bridge | Pass, or not applicable with a reason | Entities add to the pre-elimination amount, and that plus eliminations gives the consolidated amount, line by line | `release_controls.csv` | Pass |
| CHK-011 | Ownership and CTA | Pass, or not applicable with a reason | No balance sheet in scope | `release_controls.csv` | Not applicable |
| CHK-012 | Output quality | Pass, or not applicable with a reason | EBITDA recomputed by a second route from the translated ledger | `release_controls.csv` | Pass |
| CHK-013 | Repeatability | Pass, or not applicable with a reason | Run twice from the same files: identical ledger, exception log and statement (sha256 65510fdf74e2) | `release_controls.csv` | Pass |

Every check above was executed by code in this run. None is a written test that was not run.

## Exceptions and impact

| Exception ID | Description and cause | Affected records / amount / output | Owner | Resolution or next action | Status |
| --- | --- | --- | --- | --- | --- |
| EX-001 | FX_RATE_IMPLAUSIBLE: Rate 0.9506 is -10.3% from the previous month's 1.0600 | FX-EURUSD-2027-09-AVE 0.9506 | Group finance | Confirm the rate against its source before release | Open |
| EX-002 | ACCOUNT_UNMAPPED: Account has no approved mapping | HBS-AN / B2709004 MISC | Authorized accountant | Approve a mapping or correct the source | Open |
| EX-003 | PERIOD_INELIGIBLE: Posting date falls in 2027-10; this run covers 2027-09 | HBS-AN / B2709021 2027-10-05 | Controller | Decide which period the document belongs to | Open |
| EX-004 | DUPLICATE_EXACT: Identical copy of source row 5 | HBS-EU / F2709004 F2709004 | Finance reviewer | Confirm the retained copy | Open |
| EX-005 | RECURRING_MISSING: 2 document(s) in each of the last 6 months, typically 16808.00 each; 1 found this month | HBS-AN / DELIV / Vendor 32 Delivery 1 | Entity finance lead | Confirm whether the usual document is missing or late | Open |
| EX-006 | OUTLIER_AMOUNT: Amount is 98.6 times the typical 1489.12 for this kind of document | HBS-AN / B2709008 146805.00 | Finance reviewer | Compare with the document; the amount is far from its history | Open |
| EX-007 | RECURRING_MISSING: 1 document(s) in each of the last 6 months, typically 6000.00 each; 0 found this month | HBS-US / 64500 / Vendor 25 Cloud 0 | Entity finance lead | Confirm whether the usual document is missing or late | Open |
| EX-008 | IC_MISMATCH: HBS-US shows 9000.00 and HBS-AN shows 8100.00: difference 900.00 (unsupported) | HBS-US>HBS-AN 900.00 | Both entity finance leads | Agree the amount; do not post a plug | Open |
| EX-009 | IC_MISMATCH: HBS-US shows 11000.00 and HBS-EU shows 9939.73: difference 1060.27 (unsupported) | HBS-US>HBS-EU 1060.27 | Both entity finance leads | Agree the amount; do not post a plug | Open |
| EX-010 | DUPLICATE_POSSIBLE: Same counterparty and amount as B2709013 within 3 days | HBS-AN / B2709012 2000.00 | Finance reviewer | Acknowledge or reject | Open |
| EX-011 | DUPLICATE_POSSIBLE: Same counterparty and amount as B2709012 within 3 days | HBS-AN / B2709013 2000.00 | Finance reviewer | Acknowledge or reject | Open |
| EX-012 | DUPLICATE_POSSIBLE: Same counterparty and amount as K2709024 within 3 days | HBS-EU / K2709017 592.20 | Finance reviewer | Acknowledge or reject | Open |
| EX-013 | DUPLICATE_POSSIBLE: Same counterparty and amount as K2709017 within 3 days | HBS-EU / K2709024 592.20 | Finance reviewer | Acknowledge or reject | Open |

## Reviewer decision

| Reviewer | Role | Reviewed scope and evidence | Decision | Conditions / unresolved items | Date |
| --- | --- | --- | --- | --- | --- |
| None | | Not reviewed | Pending | Every exception above is open | |

Intended use covered by this review: none. The run is a synthetic demonstration.

Any approval for posting, filing, payment, or distribution: none sought, none given.

## Handoff and changes

- Files handed over and versions: this folder; hashes in `run_manifest.json`.
- Downstream workflow / owner: variance analysis and board pack, if the status allows.
- Changes from previous run: `11_Change_Log.csv`.
- Remaining limitations and next review: a finance professional has to review the method and the output before any of it is used.
