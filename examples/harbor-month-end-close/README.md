# Worked Example: A Month-End Close, Run End to End and Measured

[Project overview](../../README.md) · [Workflow catalog](../../Version_2/README.md) · [Results](RESULTS.md) · [Product note](docs/PRD.md) · [Method](docs/METHOD.md)

**Everything here is synthetic.** Harbor Business Services, its clients, vendors and amounts are invented. No finance professional has reviewed the method or the output, and no person has yet used the workflow.

This example takes one fictional services group through the September 2027 close using four of the repository's playbooks: format alignment, group consolidation, the variance step of FP&A, and board reporting. Code does the numbers. An AI model writes the commentary, and only the commentary. Then the example measures how well that works: errors are planted and counted, the commentary is checked against the ledger and broken on purpose, and the reforecast is scored against what happened next.

## What it found

| Question | Result |
| --- | --- |
| Do the controls in the playbooks catch planted errors? | 368 of 550 runs (67%). 7 of 22 kinds of error are never caught |
| With five checks added by this example? | 485 of 550 (88%). One kind is still never caught: next month's invoice dated into this month |
| What do the added checks cost? | They also raise an item on 84% of legitimate unusual documents. The playbook controls do so on 12% |
| How wrong is the finished pack? | $4,501 of EBITDA, with every release control passing |
| Does every figure in the commentary come from the ledger? | 87 figures, none typed by the writer. The 60 facts behind them were recomputed by separate code: 53 from the ledger, 7 tied to the forecast schedule, none in disagreement |
| Does the checker notice broken commentary? | 421 of 429 mechanical breaks. 4 of 12 sentences that are wrong in meaning |
| Is the reforecast better than the budget? | No: 14.8% mean error on EBITDA against 11.3% |
| Version 1 or Version 2 of the playbooks? | Same controls on the data: 25 of 26 requirements are in both |
| Does the 10.5-month payback in the business case hold? | Not tested. Nobody has been timed |

The full tables, and what they do not show, are in [RESULTS.md](RESULTS.md). One caution applies to all of it: the same author wrote the workflow, the planted errors and the tests.

## Run it

Python 3.11 or later. No packages to install.

```bash
cd examples/harbor-month-end-close
python run_close.py                # both submissions: writes outputs/
python verify_facts.py             # recompute the fact list without the pipeline's code
python run_evaluation.py           # the whole evaluation: writes evaluation/ and RESULTS.md
python -m unittest discover tests  # the checks
python pilot/compare_to_business_case.py   # what a pilot would have to show
```

`python run_close.py --check` and `python run_evaluation.py --check` rerun everything in a temporary folder and compare it with the committed files, byte for byte. The same checks run on every pull request.

If you edit a playbook in `Version_1/` or `Version_2/`, rerun `python run_evaluation.py`: the comparison table cites the playbooks by line number.

## The company

Harbor has three entities, each with its own export:

| Entity | Currency | What its month-end file looks like |
| --- | --- | --- |
| HBS-US, the parent | USD | Two comma-separated files. Dates as month/day/year. Amounts as `$1,234.56`, credits in brackets. A total line at the foot |
| HBS-AN, analytics | USD | One spreadsheet saved as text. Title lines, section rows and subtotals among the data. Revenue shown negative. Hours as `300 hrs` |
| HBS-EU, Europe | EUR | Two semicolon-separated files with Dutch headers. Dates as day-month-year. Decimal commas. Separate debit and credit columns. No totals |

Clients are spelled several ways. Each entity has its own chart of accounts. The parent charges both subsidiaries a management fee in dollars. The budget is in local currency at a fixed rate. Twelve months of budget and actuals come from one generator (`harbor/company.py`), so the truth is known and every test can be scored.

## What the workflow does

| Step | Playbook | Code | Output |
| --- | --- | --- | --- |
| Read each file by its approved profile; reject what fails; reconcile | [Format alignment](../../Version_2/Format_alignment_Skill.md) | `harbor/ingest.py` | Aligned ledger, rejected rows, exception log, reconciliation |
| Translate, match intercompany, eliminate, prove | [Group consolidation](../../Version_2/Consolidation_group_finance_Skill.md) | `harbor/consolidate.py`, `harbor/close.py` | Group statement, elimination journals, thirteen release controls |
| Budget against actual, with a bridge | [FP&A, step 8](../../Version_2/FPandA_Skills.md) | `harbor/variance.py` | Variances; volume, mix, rate and exchange-rate effects that add up exactly |
| Carry the last three months forward | [FP&A](../../Version_2/FPandA_Skills.md) | `harbor/forecast.py` | Outlook for the year, against budget and the margin target |
| List every figure a writer may use | [Board reporting](../../Version_2/Strategic_reporting_board_Skill.md) | `harbor/facts.py` | 309 facts, each with a source |
| Check and render the commentary; build the pack | Board reporting | `harbor/commentary.py`, `harbor/pack.py` | [The board pack](outputs/2027-09/submission-2/pack/board_pack.md) |

The commentary is in [commentary/2027-09.md](commentary/2027-09.md). It contains no figures. Each one is a reference such as `{m.ebitda.var|abs}`, and code fills it in. A cause is stated only where a note from the business supports it ([data/business_notes.csv](data/business_notes.csv)). If the text fails a check, no pack is written.

## The worked example: one close, delivered twice

**Submission 1** carries ten planted errors, including an invoice exported twice and an exchange rate entered upside down. The run stops: [status and summary](outputs/2027-09/submission-1/00_Read_Me.md), [exception log](outputs/2027-09/submission-1/10_Exceptions.csv). It catches eight.

**Submission 2** is what comes back when every raised item is corrected at source. It is built by that rule, not by hand. The run passes every release control and produces the pack. [What changed between the two](outputs/2027-09/submission-2/11_Change_Log.csv) is listed line by line.

Two errors are still in it. One moves EBITDA by $4,501. The pack cannot know that, and its commentary does the next best thing: it says part of the Sales variance has no explanation and asks for one. The answer key is in [evaluation/worked_example.csv](evaluation/worked_example.csv).

## Where things are

| Path | Contents |
| --- | --- |
| `config/` | The configuration pack: source profiles, account map, client crosswalk, rate card, tolerances. The code holds none of it |
| `data/` | Budget, closed periods, business notes, and the two submissions |
| `commentary/` | The AI-written commentary, as references to facts |
| `outputs/2027-09/` | Everything the two runs wrote. File names follow the playbook's workbook tabs, `00` to `11` |
| `evaluation/` | Run-by-run results behind `RESULTS.md`, and the [Version 1 against Version 2 table](evaluation/playbook_control_coverage.md) |
| `pilot/` | [Protocol](pilot/PROTOCOL.md), timing sheet and calculator for the test that has not been run |
| `docs/` | [Product note](docs/PRD.md), [method](docs/METHOD.md), [what changed and why](docs/CHANGELOG.md), [demo script](docs/DEMO_SCRIPT.md) |
| `harbor/`, `tests/` | The code and its tests |
| [ENGAGEMENT_BRIEF.md](ENGAGEMENT_BRIEF.md) | The repository's engagement template, filled in for this run |

## What is not done

- **The pilot.** Timing a person closing the month by hand and with the workflow needs people. The instrument is ready and the pass marks are set.
- **Professional review.** The accounting method, the bridge and the pack need a qualified reviewer before anyone relies on them.
- **A blind comparison of the two playbook versions.** The comparison here reads the text. It does not run an AI agent on each version.
- **Real data.** The company is small and regular. A real ledger is neither.
- **Scope.** Income statement to EBITDA. No balance sheet, cash flow, tax, or presentation refresh.
