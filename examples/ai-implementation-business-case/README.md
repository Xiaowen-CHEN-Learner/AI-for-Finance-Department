# Consulting Case — Should a Small Finance Team Invest in AI?

[Project overview](../../README.md) · [Assumptions](assumptions.json) · [Calculation model](model.py)

**Synthetic case.** Harbor Business Services is fictional. All volumes, rates, costs, and benefits below are illustrative planning assumptions, not client results, vendor quotes, or market benchmarks. Amounts are USD.

**Recommendation:** pilot **B, a connected workflow with an approval queue**, within its $18,000 implementation budget. The base case produces $2,500 monthly net cash benefit and pays back **10.5 months from kickoff**. Proceed only if the pilot supports the assumed supplier-hour reductions; staff time released alone does not fund the investment.

## 1. Current workflow and business problem

Harbor is a fictional $8 million B2B services company with three finance staff, an external bookkeeper, three bank accounts, and six departmental spreadsheets. Its 900 monthly supplier documents pass through email, spreadsheet mapping, reconciliation, commentary, and slides. Manual handoffs delay management reporting until working day 10.

| Current activity | Hours / month | Business problem |
| --- | ---: | --- |
| Collect and clean exports and documents | 50 | Inconsistent formats and late submissions |
| Map accounts and reconcile transactions | 95 | Duplicate records and manual matching |
| Prepare variance commentary and reporting | 55 | Repeated copying between spreadsheets and slides |
| Correct errors and rework the pack | 40 | Conflicting versions and weak traceability |
| **Total** | **240** | **Capacity constrained during close** |

The baseline includes **80 cancellable supplier hours at $60/hour** and **160 salaried hours valued at $45/hour**, including existing review. Additional review is deducted from automation benefits. Faster close and fewer errors are potential operational benefits; revenue uplift and avoided-error savings are excluded from the cash case.

## 2. Three implementation approaches

| Option | Proposed design | Delivery time | Main trade-off |
| --- | --- | --- | --- |
| **A — Analyst copilot** | Manual uploads; AI proposes mappings and commentary; spreadsheet rules reconcile figures | 1 month | Cheapest and fastest; manual handoffs remain |
| **B — Connected workflow** | Scheduled exports, document extraction, approved mappings, rule-based checks, AI commentary, and an approval queue | 2 months | Repeatable processing; needs reliable schemas and owners |
| **C — Custom finance platform** | Custom integrations, shared data store, retrieval, tailored AI services, monitoring, and approval screens | 4 months | Most flexible; highest build and maintenance cost |

All options require human release approval and rule-based calculations. B connects the [format alignment](../../Version_2/Format_alignment_Skill.md), [board reporting](../../Version_2/Strategic_reporting_board_Skill.md), and [PowerPoint refresh](../../Version_2/PowerPoint_Template_Data_Update_SKILL.md) playbooks. These are proposed designs, not deployed integrations.

## 3. Implementation costs and potential benefits

Implementation assumes **$100/hour external delivery plus 20% contingency**. Staff participation uses existing salaries; its opportunity cost is excluded from cash payback. Recurring fees cover tools/API usage and external support; extra review reduces hours saved.

| Cash implementation cost | A | B | C |
| --- | ---: | ---: | ---: |
| Setup / integration | 3,000 | 8,000 | 26,000 |
| Data cleanup / mapping | 1,200 | 3,000 | 6,000 |
| Testing / training delivery | 800 | 4,000 | 8,000 |
| Contingency | 1,000 | 3,000 | 8,000 |
| **Total upfront** | **6,000** | **18,000** | **48,000** |
| Monthly tools/API + support | 150 + 200 | 300 + 500 | 700 + 1,000 |

Assume **50% of net released hours reduce supplier invoices**, capped at 80 hours; the rest releases salaried capacity. Supplier reductions require a contract/billing change. A, B, and C are alternatives; their benefits are not additive.

| Steady monthly measure | A | B | C |
| --- | ---: | ---: | ---: |
| Gross hours removed | 75 | 140 | 200 |
| Less additional human-review hours | (15) | (30) | (50) |
| **Net hours saved** | **60** | **110** | **150** |
| Supplier hours avoided | 30 | 55 | 75 |
| Gross cash savings at $60/hour | 1,800 | 3,300 | 4,500 |
| Less recurring cash cost | (350) | (800) | (1,700) |
| **Net cash benefit** | **1,450** | **2,500** | **2,800** |
| Salaried capacity value at $45/hour; **non-cash** | 1,350 | 2,475 | 3,375 |
| Steady annual net cash benefit | 17,400 | 30,000 | 33,600 |

Capacity value is excluded from cash savings. Reviewers must match saved tasks to the supplier or staff population credited.

## 4. Payback and sensitivity

Pay the full budget at kickoff, with no benefits during implementation. Gross savings reach 50% for the first two live months, then 100%; full recurring fees start at go-live. Pre-live trials are included upfront. The model excludes discounting, tax, financing, escalation, and growth. Fractional payback assumes even cash accrual within the crossing month.

```text
Net saved hours = gross hours removed − additional review hours
Avoided supplier hours = min(net saved hours × cash realization share, 80)
Monthly net cash benefit = avoided supplier hours × $60 − recurring cash cost
Steady payback = upfront cost / monthly net cash benefit
Cumulative cash = −upfront cost + sum(actual monthly net cash flows)
Kickoff payback = first time cumulative cash reaches zero
```

| Cash return measure | A | B | C |
| --- | ---: | ---: | ---: |
| Steady payback; excludes rollout and ramp, months | 4.1 | 7.2 | 17.1 |
| **Payback from kickoff, months** | **6.4** | **10.5** | **22.8** |
| **Year-one net cash from kickoff, including upfront cost** | **8,150** | **3,700** | **(30,100)** |

For B, months 1–2 produce no operating benefit, months 3–4 each produce $850 net cash, and months 5–12 each produce $2,500: `−18,000 + 2 × 850 + 8 × 2,500 = $3,700`.

**B sensitivity — change one assumption at a time; all others remain at base.**

| Assumption | Net cash / month | Kickoff payback, months | Year-one net cash |
| --- | ---: | ---: | ---: |
| Base | 2,500 | 10.5 | 3,700 |
| Net time saved −25%: 82.5 hours | 1,675 | 14.2 | (3,725) |
| Cash realization 25%, versus 50% | 850 | 25.1 | (11,150) |
| Recurring cost +50%: $1,200/month | 2,100 | 12.1 | (300) |
| Upfront cost +25%: $22,500 | 2,500 | 12.3 | (800) |
| Go-live delayed two months | 2,500 | 12.5 | (1,300) |
| Net time saved +25%: 137.5 hours | 3,325 | 8.7 | 11,125 |
| No supplier spending reduction | (800) | No payback | (26,000) |

B needs about **48.15 supplier hours avoided monthly**, or **44% of released hours**, for 12-month payback: nine equivalent benefit months must cover $18,000 upfront plus ten $800 fees. Without supplier spending reductions, released capacity does not produce cash payback. Combined adverse changes could be worse.

## 5. Data-quality risks and human-review controls

| Risk | Control and evidence | Accountable reviewer |
| --- | --- | --- |
| Duplicate, missing, or stale inputs | Source manifest, unique IDs, count/amount reconciliation, cutoff lock; gaps block release | Finance operations lead |
| Incorrect extracted amounts, dates, or currencies | Compare to originals; quarantine uncertain fields and invalid records | Accountant |
| Incorrect account / department mapping | Approved mapping version; review changes and every exception | Controller |
| Unsupported narrative or embedded instructions | Treat documents as data; require source references and review material claims | FP&A lead |
| Data exposure or inappropriate write-back | Private environment, least privilege, read-only connections, retention rules, audit log | IT owner / Controller |
| Model drift or overstated savings | Version models/prompts; replay samples after changes; measure review time and actual supplier invoices | Finance manager |

## 6. Implementation recommendation

Choose **B conditionally** for repeatable processing and $30,000 steady annual net cash benefit. A offers faster payback at lower cost. C's additional $300/month over B does not justify $30,000 more upfront in this case.

1. **Month 1 — pilot, up to $6,000 within B's $18,000:** map one document stream and bank account; clean data; replay a closed month with duplicate, missing-mapping, and incorrect-amount cases. This is B's first stage, not an additional A purchase.
2. **Month 2 — conditional rollout, remaining $12,000:** require reconciled totals, resolved critical exceptions, evidence supporting 110 net hours released, and a written plan to reduce supplier hours by 55/month. Otherwise revise the scope and economics before proceeding.
3. **First two live closes:** the Controller approves outputs; Finance records review time, fees, supplier invoices, and reporting dates in the [review record](../../templates/REVIEW_RECORD.md). Target working-day-7 reporting. Reforecast benefits after both closes; use the manual process for failed batches.

The cash model conservatively treats both implementation stages as paid at kickoff.

## Reproduce the figures

Run from the repository root with Python 3; no third-party packages are required:

```bash
python examples/ai-implementation-business-case/model.py
python examples/ai-implementation-business-case/model.py --json
```

JSON includes the 36-month cash schedule. Edit [assumptions.json](assumptions.json) to explore alternatives and update the narrative tables accordingly. Arithmetic checks do not establish achievable productivity, extraction accuracy, or client acceptance.
