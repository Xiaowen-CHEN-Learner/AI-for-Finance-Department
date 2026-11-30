# HARBOR-SYNTHETIC: close for 2027-09, submission 2

**Status: Prepared — awaiting finance review**

All data is synthetic. Nothing here has been reviewed by a finance professional.

| | |
| --- | --- |
| Mode | management consolidation |
| Basis | Unaudited management accounts, P&L to EBITDA. No balance sheet or cash flow. |
| Group currency | USD |
| Controls applied | extended |
| Source rows | 101 read, 101 accepted, 0 rejected |
| Exception log | 0 blocking, 0 rejected rows, 0 for review, 2 warnings |
| Release controls | 11 pass, 0 fail, 2 not applicable |
| Revenue | 664,986.62 |
| EBITDA | 88,753.14 |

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
