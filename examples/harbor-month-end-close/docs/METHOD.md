# Method

[Example overview](../README.md) · [Results](../RESULTS.md) · [Product note](PRD.md)

How each number is produced and how each test is scored. The definitions are the author's reading of the playbooks plus a few additions, which are marked. None of it has been reviewed by a finance professional.

## Scope and basis

- Management consolidation of three entities, income statement to EBITDA. Unaudited management accounts.
- One row per document: sales invoices, credit notes, vendor invoices and payroll journals. No trial balance, so no balance sheet, cash flow, equity or translation reserve. The release controls for those are marked not applicable.
- Money is held in decimal, never binary floating point. Rounding is half up, to the cent, at the points named below.

## Signs

| Where | Convention |
| --- | --- |
| Source files | Each file's own, declared in its profile. HBS-AN shows revenue negative; the other two show it positive |
| Aligned ledger | Debit positive, credit negative. Revenue is negative. This is the consolidation playbook's internal convention |
| Reports, facts, commentary | Revenue and costs both positive. Variance = actual less budget. A cost above budget is a positive, unfavourable variance |
| EBITDA bridge | Each step is its effect on EBITDA. Positive raises EBITDA against budget |

## Format alignment

Each file is read by its profile in `config/source_profiles.json`: encoding, delimiter, date formats, number notation, sign convention, and where totals sit. A row passes only if every field parses in the approved notation and maps through an approved lookup. A row that fails is rejected whole and listed with its code. It is not repaired.

Two things follow from the playbook and are easy to get wrong:

- **Totals are not data.** Title lines, section rows, subtotals and total lines are inventoried and kept out of the rows. Where the source prints a total, the parsed rows must agree with it exactly.
- **Unknown is not zero.** An amount that cannot be read is counted as unknown, the file's reconciliation is marked incomplete, and the run is blocked.

Duplicates follow the playbook's four cases: an identical copy is excluded and listed; the same number with different content holds every version; a number already in a closed period is held; a different number with the same counterparty and amount within three days is flagged and stays in.

For every file: source rows = accepted + rejected, and the same for absolute amounts.

### Exception codes

| Code | What happens | From |
| --- | --- | --- |
| `SCHEMA_MISMATCH` | File blocked; nothing read from it | Playbook |
| `REQUIRED_MISSING`, `DATE_AMBIGUOUS`, `AMOUNT_INVALID`, `LENGTH_OR_PRECISION` | Row rejected | Playbook |
| `ACCOUNT_UNMAPPED`, `DIMENSION_INVALID`, `PERIOD_INELIGIBLE` | Row rejected | Playbook |
| `DUPLICATE_EXACT`, `DUPLICATE_CONFLICT`, `DUPLICATE_PRIOR_IMPORT` | Row rejected or held | Playbook |
| `DUPLICATE_POSSIBLE` | Warning; row stays in | Playbook |
| `RECON_INCOMPLETE` | Run blocked | Playbook |
| `SIGN_CONVENTION` | Row rejected: the sign does not fit the document type | Local name for the playbook's amount control |
| `SOURCE_MISSING`, `FX_RATE_INVALID`, `BUDGET_VERSION` | Run blocked | Local names for consolidation controls |
| `IC_MISMATCH` | For review; blocking at or above monthly materiality | Local name for the intercompany control |
| `BRIDGE_BREAK` | Run blocked: one of the workflow's own totals does not tie | Local |
| `LINE_ARITHMETIC`, `OUTLIER_AMOUNT`, `RECURRING_MISSING`, `RATE_CARD_DEVIATION`, `FX_RATE_STALE` | For review | Added by this example |
| `FX_RATE_IMPLAUSIBLE` | Run blocked until the rate is confirmed | Added by this example |

"Local name" means the playbook requires the control and gives it no code.

## Consolidation

1. **Translate.** Group amount = functional amount x rate, where the rate is group currency per one unit of functional currency, the monthly average, approved, and quoted in the configured direction. Each line is rounded to the cent. A rate of 1 is accepted only for the same currency. With no valid rate the entity is left untranslated and the run is blocked.
2. **Match intercompany.** The parent's fee income is compared with each subsidiary's fee expense, in group currency. A difference above USD 1.00 is raised. If the difference disappears at the closing rate or at last month's average, it is classed as an exchange-rate difference; if one side is absent, as a missing entry.
3. **Eliminate what matches.** The elimination journal removes the smaller of the two sides from both. Any difference stays in the group result as "unmatched intercompany" until someone resolves it. Nothing is plugged.
4. **Prove.** Entities add up to the pre-elimination amount; that plus eliminations gives the consolidated amount, line by line; elimination journals balance; and EBITDA equals the signed total of every translated ledger line, a second route to the same number.

Status is "Draft — incomplete" if anything is blocking or any row was rejected, because the configuration does not allow a partial batch. Otherwise it is "Prepared — awaiting finance review". It is never "Reviewed": no reviewer exists.

## Budget against actual

Variance = actual less budget. Percentage = variance / absolute budget, or "N/M" for a zero budget. These are the playbook's rules.

The playbook's bridge covers one product in one currency: volume = (actual units − budget units) x budget price, and price = actual units x (actual price − budget price). Harbor has two services, three entities and two currencies, so the bridge here adds two effects. **The mix and exchange-rate definitions below are this example's, not the playbook's.**

Let each cell be one client and service, with budget hours `Vb`, budget rate `Pb` in local currency, actual hours `Va`, actual revenue `Ra` in local currency, budget exchange rate `fb` and actual rate `fa`. Let `P` be the group's average budget rate in dollars: total budget revenue at the budget rate, divided by total budget hours.

| Effect | Definition |
| --- | --- |
| Volume | (total `Va` − total `Vb`) x `P` |
| Mix | sum of (`Va` − `Vb`) x (`Pb` x `fb` − `P`) |
| Rate | sum of (`Ra` − `Va` x `Pb`) x `fb` |
| Exchange rate | sum of `Ra` x (`fa` − `fb`) |

They add up to the revenue variance exactly. A client that is not in the budget has no rate effect by convention: its own rate stands in for the budget rate, so all of its revenue falls into volume and mix.

Delivery cost, by entity, with budget cost per hour `cb`, budget delivery hours per billable hour `eb` (1.00 in this budget), actual billable hours `Ha`, delivery hours used `Da` and actual cost `Ca`:

| Effect | Definition |
| --- | --- |
| Volume | (`Ha` − budget billable hours) x `eb` x `cb` x `fb` |
| Efficiency | (`Da` − `Ha` x `eb`) x `cb` x `fb` |
| Cost per hour | (`Ca` − `Da` x `cb`) x `fb` |
| Exchange rate | `Ca` x (`fa` − `fb`) |

Operating expenses, by department: spend = (actual − budget in local currency) x `fb`, and exchange rate = actual x (`fa` − `fb`).

Effects are computed unrounded. The walk rounds each step to the cent and shows any remainder on its own line. That line also carries the difference between translating each ledger line and translating a total. It is under a dollar in every month tested. Year to date is the sum of the monthly bridges.

`tests/test_consolidation_and_variance.py` checks every effect against a two-entity case worked out on paper.

## Reforecast

A run-rate calculation, labelled as such wherever it appears. For each month still open:

- billable hours per client and service = budget hours for that month x (actual hours / budget hours over the last three months), held between 0.5 and 1.5. A client outside the budget follows its entity's budget seasonality;
- billing rate = actual revenue / actual hours over the last three months;
- delivery hours = billable hours x (delivery hours / billable hours over the last three months), at the latest month's cost per hour;
- each department's spend, per entity = the median of the last three months;
- exchange rate = the latest month's average.

Outlook = actual to date + forecast. The margin target comes from the configuration and is kept apart from the outlook.

## Facts and commentary

`harbor/facts.py` computes every figure a writer may use and gives it a name, a source, the words a sentence about it must contain, and the way it points. The commentary refers to facts by name. `harbor/commentary.py` checks the text before any figure is filled in:

| Rule | A sentence fails if |
| --- | --- |
| R1 | it refers to a fact that does not exist |
| R2 | it contains a figure typed by hand |
| R3 | it does not mention what the fact is about, or a budget or target figure is not next to its word |
| R4 | the nearest direction word disagrees with the fact, an unsigned figure has no direction word, or a minus sign sits next to one |
| R5 | a figure for the month appears in a year-to-date or full-year sentence that does not name the month |
| R6 | it states a quantity in words: "half", "double" |
| R7 | the executive summary exceeds 250 words (whole text) |
| R8 | it cites a note that does not exist, or one about another subject |
| R9 | a section of the pack is missing (whole text) |
| R10 | it gives a reason and cites no note |
| R11 | it says something rose, fell, improved or worsened, with neither a figure nor a note |

`verify_facts.py` then recomputes the fact list from the ledger, the budget and the rate table with its own code. For the bridge it works row by row where the pipeline works cell by cell, so the two share formulas on paper and nothing in code.

## How the tests are scored

**Planted errors.** `harbor/errors.py` holds 22 kinds of error. Each run plants one in an otherwise clean September and records where. An error made in a source system refreshes that system's total line, because a system that exports a wrong row also adds it up. Rows lost in transit do not.

An error counts as caught only if an exception carries the planted item's key and one of the codes that fit the error. An exception on another row does not count. Two errors also count when a named second control trips: a wrong exchange rate breaks the intercompany match.

- **Stopped:** the row is rejected or the run is blocked.
- **Flagged:** the error stays in the numbers and is on the review list.
- **Missed:** nothing points at it.

The effect on EBITDA is measured by running the same files with every control off.

**Legitimate items.** `harbor/legit.py` holds nine correct but unusual documents, planted the same way. Any new exception on the item counts as raised.

**Seeds.** 25 versions of the company, seeds 101 to 125. A seed changes hours, amounts, one-off documents and name spellings. It does not change the story: the same clients gain and lose work in every version.

**Three control sets.** None: every readable row taken at face value. Playbook: the controls Version 2 specifies. Extended: those plus the five added checks.

## Limits of the method

- The errors, the controls and the tests have one author. An independent catalogue would find gaps this one cannot.
- Every cost in the company except the one-off documents recurs monthly. That flatters any check built on history.
- A flagged item is assumed to be reviewed and corrected. A reviewer who dismisses a true flag turns it into a miss.
- Only September is tested for planted errors; July to December for clean months.
