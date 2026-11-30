# Three-Minute Demo

[Example overview](../README.md)

A script for a screen recording. It has not been recorded. About 400 spoken words. Run `python run_close.py` once beforehand so the folders exist.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | `data/2027-09/submission-1/exports/`, three files side by side | "Three entities, three export formats. Dollars with brackets for credits. Dutch headers and decimal commas. A spreadsheet with subtotals in the data. All of it is invented. This is the September close for a fictional services group." |
| 0:20 | Terminal: `python run_close.py`, first line of output | "First submission. A hundred and three rows. The run stops. Draft, incomplete." |
| 0:35 | `outputs/2027-09/submission-1/10_Exceptions.csv` | "Thirteen items. An invoice exported twice: one copy kept, one listed. An account with no mapping: rejected, not guessed. And the exchange rate is ten percent away from last month's, because someone entered it upside down. I planted ten errors in these files. It found eight." |
| 1:05 | `rejected_rows.csv`, then `09_Reconciliations.csv` | "Nothing is dropped silently. Every source row is either in the ledger or on this list, and the two add back to the file, per file." |
| 1:20 | Terminal: second line of output. Then `release_controls.csv` | "Second submission, after the entities fixed what was raised. Thirteen release controls. Eleven pass and two do not apply, because there is no balance sheet." |
| 1:40 | `pack/board_pack.md`, section 3 table and the bridge | "EBITDA is fifty-four thousand below budget. The bridge says why and adds up to the cent: a licence invoiced in one month, delivery hours over the ratio, a weaker euro." |
| 2:00 | `commentary/2027-09.md` next to the rendered pack | "The commentary was written by an AI model. Look at the source. There is not one number in it. Each figure is a reference, and code fills it in. A cause needs a note from the business. Break either rule and no pack is written." |
| 2:25 | `RESULTS.md`, the short version table | "Now the part most demos leave out. Across five hundred and fifty runs it catches eighty-eight percent of planted errors. It also flags eighty-four percent of legitimate unusual documents, so a reviewer pays for that catch rate. And this pack is still wrong by forty-five hundred dollars: an October invoice dated the thirtieth of September. Every control passes. The commentary only says that part of the Sales variance has no explanation." |
| 2:50 | `pilot/PROTOCOL.md`, the threshold table | "What I have not shown is that it saves time. Nobody has been timed. The business case needs forty-six percent of the hours back. That is the next test, and the pass mark is written down before it runs." |
