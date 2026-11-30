# Pilot protocol: timing the close by hand against the assisted close

[Example overview](../README.md) · [Business case](../../ai-implementation-business-case/README.md)

**Status: not run.** No person has been timed. This file says how to run the pilot and what result would confirm or contradict the business case. The only timing file in this folder, `illustration_not_measured.csv`, is invented to show the arithmetic.

## The question

The business case says option B saves 110 net hours a month out of 240 and pays back 10.5 months from kickoff. The pilot asks one thing: when the same person closes the same kind of month by hand and with the workflow, how much time does the workflow save on each of the four activities in the business case, and how much of the saved time goes back into review?

## Thresholds, set before any timing

From `python pilot/compare_to_business_case.py`, using the business case's own model:

| Payback from kickoff | Net hours saved a month | Share of the 240 baseline hours |
| --- | ---: | ---: |
| Business case as written: 10.5 months | 110.0 | 46% |
| Within 12 months | 96.3 | 40% |
| Within 18 months | 68.4 | 28% |
| Within 24 months | 56.5 | 24% |
| Within 36 months | 45.7 | 19% |

Read the result against these lines:

- **Confirms the case:** the implied saving is 46% of baseline hours or more.
- **Weakens it:** between 40% and 46%. Payback still falls inside a year, with no margin.
- **Contradicts it:** below 40%. Payback takes more than a year, and the business case needs rewriting before anyone spends the implementation budget.

## Who and what

- **Participants.** People who have closed a month for a real company. Five or more gives a result. Fewer gives a reading. Record role and years of close experience.
- **Material.** Two September closes from the generator with different seeds, so that nobody sees the same errors twice. Each has ten planted errors. Participants do not see the answer key.
- **Design.** Each participant does one close by hand and one with the workflow. Half start with the manual arm and half with the assisted arm, so that learning the company does not favour one arm.
- **Manual arm.** A spreadsheet, the five export files, the budget, the rate table and the configuration tables. No workflow code and no AI assistant.
- **Assisted arm.** `python run_close.py` on the same kind of files, then review of everything it produces: the exception log, the rejected rows, the reconciliations and the pack.

Build the material for a participant with a seed of your choice:

```bash
python -c "from harbor import example; example.SEED = 3031; example.build('pilot/run-3031')"
```

## What to time

One row per participant, arm and activity in `timing_log_template.csv`. Stop the clock between activities.

| Id | Activity in the business case | Task in the pilot | Done when |
| --- | --- | --- | --- |
| A1 | Collect and clean exports and documents | Get the five files into one table with consistent columns, dates and signs | Row count and total per file agree with the file |
| A2 | Map accounts and reconcile transactions | Map accounts and clients, deal with duplicates, match intercompany, translate to USD | A group income statement to EBITDA exists and the participant would sign it |
| A3 | Prepare variance commentary and reporting | Budget against actual, the reasons, and a one-page summary | The summary is ready to send |
| A4 | Correct errors and rework the pack | Receive the second submission and reissue everything | The reissued summary is ready to send |

In the assisted arm, also record how many of the minutes went on reviewing what the workflow produced. That is the pilot's measure of review effort.

After A4, record how many planted errors the participant found and how many findings were not errors. Score them against the answer key afterwards.

## What comes out

```bash
python pilot/compare_to_business_case.py pilot/timing_log.csv
```

The script averages minutes per activity and arm, turns them into a share of time saved per activity, applies each share to that activity's baseline hours, and reruns the business case with the total.

Report these together, never the time saving alone:

| Measure from the roadmap | Source |
| --- | --- |
| Preparation time | Minutes for A1 to A3, by arm |
| Review effort | Review minutes in the assisted arm; correction cycles |
| Completeness | Rows accepted and rejected against rows delivered (`09_Reconciliations.csv`) |
| Reconciliation | Unexplained differences, by count and value (`release_controls.csv`) |
| Traceability | Share of commentary figures recomputed from the ledger (`verify_facts.py`) |
| Refresh reliability | Second submission: controls pass again and every change is explained (`11_Change_Log.csv`) |

Add the errors found and missed in each arm. A faster close that misses more is not a saving.

## Limits to state with any result

- The close is synthetic and small: about a hundred rows. A real month has thousands and far more irregular items.
- The scaling from minutes in the pilot to hours a month assumes the share of time saved carries over. The pilot cannot test that.
- Participants know they are being timed.
- The person who built the workflow should not be a participant.
