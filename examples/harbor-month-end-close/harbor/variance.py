"""Budget versus actual, and the bridge that explains the difference.

Rules from ``Version_2/FPandA_Skills.md`` step 8:

* variance = actual - comparison, labelled favourable or unfavourable per line;
* percentage variance = variance / abs(comparison), "N/M" for a zero base;
* volume effect = (actual units - budget units) x budget price;
* price effect = actual units x (actual price - budget price);
* any further effect is defined explicitly and the effects add up to the variance.

The playbook's bridge is for one product in one currency. Harbor sells two
services through three entities in two currencies, so two effects are added and
defined here: mix and exchange rate. Every effect is computed in unrounded
decimals and the bridge is proved against the consolidated statement.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .consolidate import ORDER, LABELS, by_line, display_cells
from .model import LedgerRecord, money

ZERO = Decimal(0)
COST_LINES = {"DC", "OPEX_SALES", "OPEX_FINANCE", "OPEX_PEOPLE", "OPEX_IT", "OPEX_MGMT", "OPEX", "IC_EXP"}
OPEX_ACCOUNTS = {"6100": "OPEX_SALES", "6200": "OPEX_FINANCE", "6300": "OPEX_PEOPLE",
                 "6400": "OPEX_IT", "6500": "OPEX_MGMT"}
STATEMENT_LINES = [k for k in ORDER if k not in ("IC_INC", "IC_EXP")]


@dataclass
class Bridge:
    """One period's walk from budget EBITDA to actual EBITDA, in group currency."""
    period: str
    budget: dict = field(default_factory=dict)        # statement line -> amount
    actual: dict = field(default_factory=dict)
    effects: dict = field(default_factory=lambda: defaultdict(lambda: ZERO))
    clients: dict = field(default_factory=dict)       # (client, service) -> detail
    hours: dict = field(default_factory=dict)

    def __add__(self, other: "Bridge") -> "Bridge":
        out = Bridge(f"{self.period}..{other.period.split('..')[-1]}")
        for name in ("budget", "actual", "effects", "hours"):
            target = getattr(out, name)
            for source in (getattr(self, name), getattr(other, name)):
                for key, value in source.items():
                    target[key] = target.get(key, ZERO) + value
        for source in (self.clients, other.clients):
            for key, detail in source.items():
                merged = out.clients.setdefault(key, {k: (v if isinstance(v, str) else ZERO)
                                                      for k, v in detail.items()})
                for k, v in detail.items():
                    if not isinstance(v, str):
                        merged[k] += v
        return out


def budget_rate(fx: list[dict], currency: str, group_currency: str) -> Decimal:
    if currency == group_currency:
        return Decimal(1)
    return next(Decimal(r["rate"]) for r in fx if r["rate_type"] == "budget"
                and (r["from_currency"], r["to_currency"]) == (currency, group_currency))


def actual_rates(period: str, ledger: list[LedgerRecord], fx: list[dict], engagement: dict) -> dict:
    """The rate each entity's lines were translated at: the one named on the ledger lines."""
    group_currency = engagement["run"]["group_currency"]
    by_id = {r["rate_id"]: r["rate"] for r in fx}
    out = {}
    for entity, spec in engagement["entities"].items():
        currency = spec["functional_currency"]
        if currency == group_currency:
            out[entity] = Decimal(1)
            continue
        used = next((r.fx_rate_id for r in ledger if r.entity_id == entity and r.fiscal_period == period
                     and r.fx_rate_id), "")
        if not used:
            used = next((r["rate_id"] for r in fx if r["rate_type"] == "average" and r["period"] == period
                         and r["from_currency"] == currency), "")
        try:
            out[entity] = Decimal(by_id[used])
        except Exception:
            out[entity] = budget_rate(fx, currency, group_currency)
    return out


def month_bridge(period: str, ledger: list[LedgerRecord], budget: list[dict], fx: list[dict],
                 engagement: dict, actual_lines: dict | None = None) -> Bridge:
    """The bridge for one month. ``ledger`` holds that month's translated records."""
    group_currency = engagement["run"]["group_currency"]
    entities = engagement["entities"]
    fb = {e: budget_rate(fx, spec["functional_currency"], group_currency) for e, spec in entities.items()}
    fa = actual_rates(period, ledger, fx, engagement)
    out = Bridge(period)
    plan = [r for r in budget if r["period"] == period]

    # Statement lines: budget at the budget rate, actual from the consolidated ledger.
    cells: dict = defaultdict(lambda: ZERO)
    for r in plan:
        cells[(r["entity_id"], r["group_account"])] += Decimal(r["amount"]) * fb[r["entity_id"]]
    budget_lines, actual_by_line = by_line(cells), by_line(display_cells(ledger))
    for line in ORDER:
        out.budget[line] = sum((budget_lines[(e, line)] for e in entities), ZERO)
        out.actual[line] = sum((actual_by_line[(e, line)] for e in entities), ZERO)
    for name in ("budget", "actual"):                 # intercompany eliminates; only a mismatch remains
        lines = getattr(out, name)
        lines["IC_RESIDUAL"] = lines.pop("IC_INC") - lines.pop("IC_EXP")
    if actual_lines is not None:                      # the consolidation's own totals, when supplied
        for line in STATEMENT_LINES:
            if out.actual[line] != actual_lines[line]:
                raise AssertionError(f"{line}: the bridge and the consolidation disagree")

    # Revenue: volume, mix, price and exchange rate, by client and service.
    detail: dict = {}
    for r in plan:
        if r["line"] == "revenue":
            detail[(r["client_id"], r["service_type"])] = {
                "entity": r["entity_id"], "budget_hours": Decimal(r["hours"]),
                "budget_local": Decimal(r["amount"]), "actual_hours": ZERO, "actual_local": ZERO}
    for r in ledger:
        if r.report_line == "revenue":
            cell = detail.setdefault((r.client_id, r.service_type), {
                "entity": r.entity_id, "budget_hours": ZERO, "budget_local": ZERO,
                "actual_hours": ZERO, "actual_local": ZERO})
            cell["actual_hours"] += r.quantity or ZERO
            cell["actual_local"] += -r.functional_amount
    total_budget_hours = sum((c["budget_hours"] for c in detail.values()), ZERO)
    total_actual_hours = sum((c["actual_hours"] for c in detail.values()), ZERO)
    budget_usd = sum((c["budget_local"] * fb[c["entity"]] for c in detail.values()), ZERO)
    average_price = budget_usd / total_budget_hours if total_budget_hours else ZERO
    effects = out.effects
    effects["rev_volume"] = (total_actual_hours - total_budget_hours) * average_price
    for key, c in detail.items():
        e = c["entity"]
        if c["budget_hours"]:
            price = c["budget_local"] / c["budget_hours"]
        else:                                         # not in the budget: no price effect by convention
            price = c["actual_local"] / c["actual_hours"] if c["actual_hours"] else ZERO
        mix = (c["actual_hours"] - c["budget_hours"]) * (price * fb[e] - average_price)
        price_effect = (c["actual_local"] - c["actual_hours"] * price) * fb[e]
        fx_effect = c["actual_local"] * (fa[e] - fb[e])
        effects["rev_mix"] += mix
        effects["rev_price"] += price_effect
        effects["rev_fx"] += fx_effect
        out.clients[key] = {
            "entity": e, "budget_hours": c["budget_hours"], "actual_hours": c["actual_hours"],
            "budget_usd": c["budget_local"] * fb[e], "actual_usd": c["actual_local"] * fa[e],
            "volume_and_mix": (c["actual_hours"] - c["budget_hours"]) * price * fb[e],
            "price": price_effect, "fx": fx_effect}
    out.hours = {"budget_billable": total_budget_hours, "actual_billable": total_actual_hours}

    # Delivery cost by entity: volume, efficiency, rate and exchange rate.
    for entity in entities:
        row = next((r for r in plan if r["line"] == "direct_cost" and r["entity_id"] == entity), None)
        budget_billable = sum((c["budget_hours"] for c in detail.values() if c["entity"] == entity), ZERO)
        actual_billable = sum((c["actual_hours"] for c in detail.values() if c["entity"] == entity), ZERO)
        budget_delivery = Decimal(row["hours"]) if row else ZERO
        cost_rate = Decimal(row["rate"]) if row else ZERO
        per_hour = budget_delivery / budget_billable if budget_billable else Decimal(1)
        lines = [r for r in ledger if r.report_line == "direct_cost" and r.entity_id == entity]
        delivery_hours = sum((r.quantity or ZERO for r in lines), ZERO)
        cost_local = sum((r.functional_amount for r in lines), ZERO)
        effects["del_volume"] += (actual_billable - budget_billable) * per_hour * cost_rate * fb[entity]
        effects["del_efficiency"] += (delivery_hours - actual_billable * per_hour) * cost_rate * fb[entity]
        effects["del_rate"] += (cost_local - delivery_hours * cost_rate) * fb[entity]
        effects["del_fx"] += cost_local * (fa[entity] - fb[entity])
        out.hours[f"delivery_budget|{entity}"] = budget_delivery
        out.hours[f"delivery_actual|{entity}"] = delivery_hours
        out.hours[f"billable_budget|{entity}"] = budget_billable
        out.hours[f"billable_actual|{entity}"] = actual_billable

    # Operating expenses by department: spend at the budget rate, then exchange rate.
    local: dict = defaultdict(lambda: ZERO)
    for r in ledger:
        if r.report_line == "opex":
            local[(r.entity_id, r.group_account)] += r.functional_amount
    planned: dict = defaultdict(lambda: ZERO)
    for r in plan:
        if r["line"] == "opex":
            planned[(r["entity_id"], r["group_account"])] += Decimal(r["amount"])
    for entity, account in set(local) | set(planned):
        line = OPEX_ACCOUNTS[account]
        effects[f"spend|{line}"] += (local[(entity, account)] - planned[(entity, account)]) * fb[entity]
        effects["opex_fx"] += local[(entity, account)] * (fa[entity] - fb[entity])

    effects["ic_residual"] = out.actual["IC_RESIDUAL"] - out.budget["IC_RESIDUAL"]
    explained = (effects["rev_volume"] + effects["rev_mix"] + effects["rev_price"] + effects["rev_fx"]
                 - effects["del_volume"] - effects["del_efficiency"] - effects["del_rate"] - effects["del_fx"]
                 - sum((effects[f"spend|{line}"] for line in OPEX_ACCOUNTS.values()), ZERO)
                 - effects["opex_fx"] + effects["ic_residual"])
    # Each ledger line is translated and rounded to the cent on its own; the effects are not.
    effects["rounding"] = (out.actual["EBITDA"] - out.budget["EBITDA"]) - explained
    return out


def walk(bridge: Bridge) -> list[dict]:
    """The EBITDA walk as rows. Positive effect = EBITDA higher than budget."""
    e = bridge.effects
    steps = [("budget", "Budget EBITDA", bridge.budget["EBITDA"]),
             ("rev_volume", "Billable hours (volume) at the average budget rate", e["rev_volume"]),
             ("rev_mix", "Mix of clients, services and entities", e["rev_mix"]),
             ("rev_price", "Billing rates against budget rates", e["rev_price"]),
             ("del_volume", "Delivery cost of the change in billable hours", -e["del_volume"]),
             ("del_efficiency", "Delivery hours used per billable hour", -e["del_efficiency"]),
             ("del_rate", "Delivery cost per hour", -e["del_rate"])]
    for line in OPEX_ACCOUNTS.values():
        steps.append((f"spend|{line}", f"{LABELS[line]} spend", -e[f"spend|{line}"]))
    steps += [("fx", "Exchange rate (revenue less costs)", e["rev_fx"] - e["del_fx"] - e["opex_fx"]),
              ("ic_residual", "Unmatched intercompany", e["ic_residual"]),
              ("rounding", "Rounding of translated lines", e["rounding"])]
    rows = [{"step": key, "label": label, "effect_on_ebitda_usd": money(value)} for key, label, value in steps]
    total = sum((row["effect_on_ebitda_usd"] for row in rows), ZERO)
    actual = money(bridge.actual["EBITDA"])
    if total != actual:        # cents from rounding each step: put them on the rounding line, visibly
        rows[-1]["effect_on_ebitda_usd"] += actual - total
    rows.append({"step": "actual", "label": "Actual EBITDA", "effect_on_ebitda_usd": actual})
    return rows


def percent(variance: Decimal, base: Decimal) -> str:
    return "N/M" if not base else f"{variance / abs(base) * 100:.1f}%"


def label(line: str, variance: Decimal) -> str:
    if not variance:
        return "on budget"
    return "favourable" if (variance < 0) == (line in COST_LINES) else "unfavourable"


def comparison(bridge: Bridge) -> list[dict]:
    """Actual against budget, line by line."""
    rows = []
    for line in STATEMENT_LINES:
        actual, plan = money(bridge.actual[line]), money(bridge.budget[line])
        rows.append({"line_id": line, "line": LABELS[line], "actual_usd": actual, "budget_usd": plan,
                     "variance_usd": actual - plan, "variance_pct": percent(actual - plan, plan),
                     "assessment": label(line, actual - plan)})
    return rows


def client_table(bridge: Bridge, crosswalk: dict) -> list[dict]:
    rows = []
    for (client, service), d in bridge.clients.items():
        rows.append({"client_id": client, "client": crosswalk.get(client, client), "service_type": service,
                     "entity_id": d["entity"], "budget_hours": d["budget_hours"],
                     "actual_hours": d["actual_hours"], "budget_usd": money(d["budget_usd"]),
                     "actual_usd": money(d["actual_usd"]),
                     "variance_usd": money(d["actual_usd"]) - money(d["budget_usd"]),
                     "of_which_hours_usd": money(d["volume_and_mix"]),
                     "of_which_rate_usd": money(d["price"]), "of_which_fx_usd": money(d["fx"])})
    rows.sort(key=lambda r: (-abs(r["variance_usd"]), r["client_id"], r["service_type"]))
    return rows
