# Engagement Brief: Harbor September 2027 Close (synthetic)

[Example overview](README.md) · [Template](../../templates/ENGAGEMENT_BRIEF.md)

The repository's engagement template, filled in for this run. Every name and value is invented.

## Objective and scope

| Field | Value |
| --- | --- |
| Engagement / run ID | HARBOR-2027-09 (submissions S1 and S2) |
| Business objective | Close September 2027 for the group and report it to the board against budget |
| Deliverable and audience | Group income statement to EBITDA, variance analysis and a board finance pack in Markdown, for the CFO |
| Selected workflow | `Version_2/Format_alignment_Skill.md`, `Version_2/Consolidation_group_finance_Skill.md` (management consolidation), `Version_2/FPandA_Skills.md` step 8, `Version_2/Strategic_reporting_board_Skill.md` |
| Internal version / repository commit | Example version 0.2.0; commit as recorded in git for this folder |
| Detailed module configuration | `config/engagement.json`, `config/source_profiles.json` |
| Entity / department scope | HBS-US, HBS-AN, HBS-EU. Income statement to EBITDA. Balance sheet, cash flow, tax and presentation refresh are excluded |
| Process owner / reviewer | Not assigned. No person has reviewed this run |
| Review deadline | None set |

## Reporting context

| Field | Value |
| --- | --- |
| Reporting period / period basis | September 2027, monthly; year to date January to September 2027 |
| Source as-of date | The second submission of the entities |
| Forecast horizon / scenario | October to December 2027; run-rate calculation, not a management forecast |
| Accounting framework / jurisdiction | None claimed. Unaudited management accounts |
| Tax year / preparation date | Not applicable |
| Currency / units / signs | USD, units, two decimals. Ledger: debit positive, credit negative. Reports: revenue and costs positive; variance is actual less budget |
| Mapping / policy / template version | `config/account_map.csv`, `config/client_crosswalk.csv`, `config/rate_card.csv`; source profiles US-1, AN-1, EU-1; budget v2 |
| Materiality / reconciliation tolerance | Commentary above USD 7,500 for the month and USD 25,000 year to date. Source control totals: zero difference. Intercompany: USD 1.00 before an item is raised. Set by the author, approved by nobody |

## Source register

| Source ID | File and version | Sheet / table / range | Owner | Period and scope | Control total / record count | Role |
| --- | --- | --- | --- | --- | --- | --- |
| SRC-001 | `HBS-US_sales_2027-09.csv` | Whole file | HBS-US finance | September revenue and fee income | Total line in the file | Authoritative |
| SRC-002 | `HBS-US_costs_2027-09.csv` | Whole file | HBS-US finance | September costs | Total line in the file | Authoritative |
| SRC-003 | `HBS-AN_month_end_2027-09.csv` | Rows under the header | HBS-AN finance | September revenue and costs | Subtotal per section | Authoritative |
| SRC-004 | `HBS-EU_verkopen_2027-09.csv` | Whole file | HBS-EU finance | September revenue | None in the file | Authoritative |
| SRC-005 | `HBS-EU_kosten_2027-09.csv` | Whole file | HBS-EU finance | September costs | None in the file | Authoritative |
| SRC-006 | `budget_FY2027.csv`, v2 | Whole file | FP&A | FY2027 by month | 432 rows | Authoritative |
| SRC-007 | `fx_rates.csv` | Whole file | Group finance | 2027 to date | One average and one closing rate a month | Authoritative |
| SRC-008 | `closed_periods.csv` | Whole file | Group finance | January to August 2027 | One row per document | Authoritative for prior periods |
| SRC-009 | `business_notes.csv` | Whole file | Account owners and department heads | 2027 to date | 12 notes | Supporting; not verified by Finance |

Hashes and row counts for each submission are in `outputs/2027-09/submission-*/01_Source_Register.csv`.

## Deliverables and acceptance

| Deliverable | Required contents / target specification | Acceptance check | Reviewer |
| --- | --- | --- | --- |
| Aligned ledger | One row per accepted source row, with its origin | Rows and amounts per file: source = accepted + rejected | Not assigned |
| Group statement | Lines by entity, eliminations, consolidated | Thirteen release controls pass or are not applicable with a reason | Not assigned |
| Variance analysis | Actual, budget, variance; bridge to EBITDA | Bridge steps add up to actual EBITDA exactly | Not assigned |
| Board pack | Template of the board reporting playbook | Commentary passes its checks; every figure traced | Not assigned |

## Open questions and assumptions

| ID | Question or assumption | Affected output | Evidence / basis | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| OPEN-001 | Income and expenses translate at the monthly average rate | Group statement | `config/engagement.json` | Not assigned | Assumed by the author |
| OPEN-002 | The mix and exchange-rate effects are defined by this example, not by the playbook | Variance bridge | `docs/METHOD.md` | Not assigned | Needs review |
| OPEN-003 | Part of the September Sales variance has no note | Board pack, section 3 | Commentary | Head of Sales (proposed) | Open |
| OPEN-004 | Cause of the September delivery overrun | Board pack, section 6 | Note N10 | Delivery lead, North America | Open |

## Execution context

- Approved workspace and AI/tool environment: this repository; Python standard library; commentary drafted by an AI model.
- Required capabilities and known limitations: reads CSV files only. No connection to any accounting system.
- Original input preservation and output location: inputs in `data/`, unchanged; outputs in `outputs/`, with hashes in each `run_manifest.json`.
- Authorized action for this run: preparation of a synthetic demonstration. Nothing may be posted, filed or distributed.
- Next handoff and approval requirement: review by a finance professional before any part of the method is used on real data.
