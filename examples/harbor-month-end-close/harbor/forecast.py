"""A run-rate reforecast of the months that are still open.

This is a mechanical baseline, not management's forecast. It carries the last
three months forward against the shape of the budget:

* billable hours: budget hours for the month x (actual / budget hours, last 3 months),
  held between 0.5 and 1.5;
* billing rate, delivery efficiency: the last 3 months' actual averages;
* delivery cost per hour: the latest month's;
* each department's spend: the median of the last 3 months, so one large
  document does not become a run rate;
* exchange rate: the latest month's average, held flat.

Outlook = actual to date + this forecast (``Version_2/FPandA_Skills.md``).
What it cannot know: anything that has not yet shown up in the ledger.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from statistics import median

from .consolidate import LABELS
from .model import LedgerRecord, money
from .variance import OPEX_ACCOUNTS, actual_rates

ZERO = Decimal(0)
LOW, HIGH = Decimal("0.5"), Decimal("1.5")
FORECAST_LINES = ["REV", "DC", "GM", *OPEX_ACCOUNTS.values(), "OPEX", "EBITDA"]


def _months(period: str, back: int = 0, forward: int = 0) -> list[str]:
    year, month = (int(x) for x in period.split("-"))
    if back:
        return [f"{year}-{m:02d}" for m in range(max(1, month - back + 1), month + 1)]
    return [f"{year}-{m:02d}" for m in range(month + 1, min(12, month + forward) + 1)]


def reforecast(period: str, ledger: list[LedgerRecord], budget: list[dict], fx: list[dict],
               engagement: dict) -> list[dict]:
    """One row per open month and statement line, in group currency."""
    entities = engagement["entities"]
    recent, ahead = _months(period, back=3), _months(period, forward=12)
    rate = actual_rates(period, ledger, fx, engagement)

    plan_hours: dict = defaultdict(lambda: ZERO)          # (client, service, period) -> hours
    cell_entity: dict = {}
    entity_plan: dict = defaultdict(lambda: ZERO)         # (entity, period) -> hours
    for r in budget:
        if r["line"] == "revenue":
            key = (r["client_id"], r["service_type"])
            plan_hours[key + (r["period"],)] += Decimal(r["hours"])
            entity_plan[(r["entity_id"], r["period"])] += Decimal(r["hours"])
            cell_entity[key] = r["entity_id"]
    hours: dict = defaultdict(lambda: ZERO)
    revenue: dict = defaultdict(lambda: ZERO)
    delivery_hours: dict = defaultdict(lambda: ZERO)
    billable: dict = defaultdict(lambda: ZERO)
    latest_cost: dict = defaultdict(lambda: ZERO)
    latest_hours: dict = defaultdict(lambda: ZERO)
    spend: dict = defaultdict(lambda: defaultdict(lambda: ZERO))
    for r in ledger:
        if r.fiscal_period not in recent:
            continue
        if r.report_line == "revenue":
            key = (r.client_id, r.service_type)
            cell_entity.setdefault(key, r.entity_id)
            hours[key] += r.quantity or ZERO
            revenue[key] += -r.functional_amount
            billable[r.entity_id] += r.quantity or ZERO
        elif r.report_line == "direct_cost":
            delivery_hours[r.entity_id] += r.quantity or ZERO
            if r.fiscal_period == period:
                latest_cost[r.entity_id] += r.functional_amount
                latest_hours[r.entity_id] += r.quantity or ZERO
        elif r.report_line == "opex":
            spend[(r.entity_id, r.group_account)][r.fiscal_period] += r.functional_amount

    out = []
    for month in ahead:
        lines: dict = defaultdict(lambda: ZERO)
        forecast_billable: dict = defaultdict(lambda: ZERO)
        for key, entity in sorted(cell_entity.items()):
            planned_recent = sum((plan_hours[key + (m,)] for m in recent), ZERO)
            if planned_recent and plan_hours[key + (month,)]:
                ratio = min(max(hours[key] / planned_recent, LOW), HIGH)
                volume = plan_hours[key + (month,)] * ratio
            else:                                          # not in the budget: follow the entity's season
                base = sum((entity_plan[(entity, m)] for m in recent), ZERO) / len(recent)
                season = entity_plan[(entity, month)] / base if base else Decimal(1)
                volume = hours[key] / len(recent) * season
            price = revenue[key] / hours[key] if hours[key] else ZERO
            lines["REV"] += volume * price * rate[entity]
            forecast_billable[entity] += volume
        for entity in entities:
            efficiency = delivery_hours[entity] / billable[entity] if billable[entity] else Decimal(1)
            cost_rate = latest_cost[entity] / latest_hours[entity] if latest_hours[entity] else ZERO
            lines["DC"] += forecast_billable[entity] * efficiency * cost_rate * rate[entity]
        for (entity, account), by_month in sorted(spend.items()):
            typical = Decimal(str(median(by_month.get(m, ZERO) for m in recent)))
            lines[OPEX_ACCOUNTS[account]] += typical * rate[entity]
        lines["OPEX"] = sum((lines[k] for k in OPEX_ACCOUNTS.values()), ZERO)
        lines["GM"] = lines["REV"] - lines["DC"]
        lines["EBITDA"] = lines["GM"] - lines["OPEX"]
        for line in FORECAST_LINES:
            out.append({"period": month, "line_id": line, "line": LABELS[line],
                        "forecast_usd": money(lines[line]), "basis": "run-rate reforecast"})
    return out


def outlook(period: str, forecast: list[dict], ytd_actual: dict, budget_by_month: dict,
            target_margin: Decimal) -> list[dict]:
    """Full year = actual to date + forecast, against the full-year budget and the margin target."""
    ahead = sorted({row["period"] for row in forecast})
    rows = []
    for line in FORECAST_LINES:
        to_go = sum((r["forecast_usd"] for r in forecast if r["line_id"] == line), ZERO)
        budget_to_go = sum((budget_by_month[m][line] for m in ahead), ZERO)
        full_budget = sum((b[line] for b in budget_by_month.values()), ZERO)
        actual = money(ytd_actual[line])
        rows.append({"line_id": line, "line": LABELS[line], "ytd_actual_usd": actual,
                     "forecast_to_go_usd": to_go, "budget_to_go_usd": money(budget_to_go),
                     "fy_outlook_usd": actual + to_go, "fy_budget_usd": money(full_budget),
                     "outlook_vs_budget_usd": actual + to_go - money(full_budget)})
    by_id = {r["line_id"]: r for r in rows}
    revenue, ebitda = by_id["REV"]["fy_outlook_usd"], by_id["EBITDA"]["fy_outlook_usd"]
    rows.append({"line_id": "TARGET", "line": f"EBITDA needed for the {target_margin * 100:.0f}% margin target",
                 "ytd_actual_usd": "", "forecast_to_go_usd": "", "budget_to_go_usd": "",
                 "fy_outlook_usd": money(revenue * target_margin), "fy_budget_usd": "",
                 "outlook_vs_budget_usd": ""})
    rows.append({"line_id": "GAP", "line": "Outlook EBITDA less the target", "ytd_actual_usd": "",
                 "forecast_to_go_usd": "", "budget_to_go_usd": "",
                 "fy_outlook_usd": ebitda - money(revenue * target_margin), "fy_budget_usd": "",
                 "outlook_vs_budget_usd": ""})
    return rows
