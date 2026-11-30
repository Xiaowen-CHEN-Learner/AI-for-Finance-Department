# What Changed, and What Made It Change

[Example overview](../README.md) · [Results](../RESULTS.md) · [Product note](PRD.md)

Each entry gives the measurement that caused the change. Changes after the pilot are not here, because the pilot has not run.

## 0.2: after the evaluation

| What the measurement showed | What changed |
| --- | --- |
| With the controls the playbooks specify, 7 of 22 kinds of planted error were never caught: 368 of 550 runs caught | Five analytic checks added in `harbor/checks.py`: line arithmetic, amount against history, recurring document absent, rate card, exchange rate against last month. 485 of 550 caught |
| On 150 clean months the five checks raised nothing. That was not believable for a real ledger | A second catalogue was built: nine legitimate but unusual documents (`harbor/legit.py`). The checks raise an item on 84% of them. The result is reported next to the catch rate |
| One planted error changed nothing in the file and was scored as a miss | A guard now fails the run if a planted item leaves the files unchanged. One error was rewritten |
| A wrong exchange rate was caught by the intercompany match before any rate check existed | The scoring records indirect catches, and the result is reported as a property of the playbook's own controls |
| The first set of commentary rules caught 407 of 429 generated breaks. The survivors were budget and actual figures swapped inside one sentence, and a month figure in a year-to-date sentence that named another month | Two rules tightened: a budget or target figure must sit next to its word, and a month figure in a wider sentence needs the reporting month by name. 421 of 429 caught |
| Sentences could state any cause | A sentence that gives a reason must cite a business note, and must be about that note's subject. A sentence that says something moved must carry a figure or a note. Six sentences of the commentary were rewritten to pass |
| The commentary named the two largest drivers of the month. With the second submission's figures a third item was larger than one of them | The sentence was rewritten to list three items with their figures. Rankings are not checked by code; this is recorded as a limit |
| The reforecast was no better than the budget: 14.8% mean error on EBITDA against 11.3% | Nothing in the rule. The pack labels the outlook a run-rate calculation, and the result is reported as it is |

## 0.1: first end-to-end run

Generator for a three-entity group, the format alignment and consolidation controls from the Version 2 playbooks, the variance bridge, the fact list, and a board pack with AI-written commentary.

## After the pilot

Empty. To be filled from measured timings and reviewer feedback, with the measurement that caused each change.
