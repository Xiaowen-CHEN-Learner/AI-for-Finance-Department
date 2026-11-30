# HARBOR-SYNTHETIC: close for 2027-09, submission 1

**Status: Draft — incomplete**

All data is synthetic. Nothing here has been reviewed by a finance professional.

| | |
| --- | --- |
| Mode | management consolidation |
| Basis | Unaudited management accounts, P&L to EBITDA. No balance sheet or cash flow. |
| Group currency | USD |
| Controls applied | extended |
| Source rows | 103 read, 100 accepted, 3 rejected |
| Exception log | 1 blocking, 3 rejected rows, 5 for review, 4 warnings |
| Release controls | 6 pass, 5 fail, 2 not applicable |
| Revenue | 645,644.64 |
| EBITDA | -36,270.61 |

Controls that failed: Completeness, Mapping, Period and scenario, Currency, Intercompany.

The figures above are a draft of what could be read. They are not for use.
No variance analysis, forecast or board pack was produced from this version.

## Where to look

| File | What it holds |
| --- | --- |
| `01_Source_Register.csv` | Files expected and received, with hashes |
| `02_Config.csv`, `03_Mappings.csv`, `04_FX_Rates.csv` | The configuration, mappings and rates this run used |
| `05_Combined_Data.csv` | The aligned ledger: one row per accepted source row, with its origin |
| `06_Adjustments.csv`, `07_Intercompany.csv` | Intercompany matching and the elimination journals |
| `08_Group_Summary.csv` | Statement lines by entity, eliminations and the consolidated amount |
| `09_Reconciliations.csv` | Rows and amounts per file: source = accepted + rejected, and source totals |
| `10_Exceptions.csv`, `rejected_rows.csv` | Every issue raised, and every row kept out |
| `11_Change_Log.csv` | What moved since the previous version |
| `release_controls.csv` | The thirteen release controls, each with its evidence |
| `traceability.csv`, `transformation_log.csv`, `run_manifest.json` | Row-level lineage, parsing rules, input and output hashes |
| `review_record.md` | The checks run, the open exceptions and the reviewer decision, which is pending |
