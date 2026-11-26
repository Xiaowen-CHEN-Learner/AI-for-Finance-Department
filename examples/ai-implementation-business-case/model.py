"""Reproduce the synthetic case's cash payback and sensitivity tables.

Run with Python 3 and the standard library only. No network or client data.
All prices and productivity assumptions come from assumptions.json.
"""

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path


def decimal(value):
    return Decimal(str(value))


def evaluate(config, option_id, *, time_multiplier=1, cash_share=None,
             recurring_multiplier=1, upfront_multiplier=1, delay_months=0):
    """Return undiscounted cash flows; salaried capacity is reported separately."""
    baseline = config["baseline"]
    economics = config["economics"]
    option = config["options"][option_id]
    zero, one = Decimal(0), Decimal(1)
    total_hours = decimal(baseline["monthly_workflow_hours"])
    vendor_hours = decimal(baseline["monthly_vendor_hours"])
    staff_hours = decimal(baseline["monthly_salaried_hours"])
    if total_hours != vendor_hours + staff_hours:
        raise ValueError("Baseline hours must reconcile")

    gross_removed = decimal(option["gross_hours_removed"])
    added_review = decimal(option["additional_review_hours"])
    if not zero <= added_review <= gross_removed <= total_hours:
        raise ValueError("Review and removal hours must fit the baseline")
    saved_hours = (gross_removed - added_review) * decimal(time_multiplier)
    share = decimal(economics["cash_realization_share"] if cash_share is None else cash_share)
    if not zero <= share <= one or not zero <= saved_hours <= total_hours:
        raise ValueError("Cash share or net saved hours is outside its feasible range")

    # Only genuinely cancellable supplier hours generate avoided cash expense.
    avoided_vendor_hours = min(saved_hours * share, vendor_hours)
    released_staff_hours = saved_hours - avoided_vendor_hours
    if released_staff_hours > staff_hours:
        raise ValueError("Released salaried hours exceed the salaried baseline")
    gross_cash = avoided_vendor_hours * decimal(baseline["vendor_hourly_cash_rate"])
    capacity_value = released_staff_hours * decimal(baseline["salaried_hourly_capacity_value"])

    build_hours = sum(decimal(option[k]) for k in
                      ("setup_hours", "data_cleanup_hours", "testing_training_hours"))
    contingency = decimal(economics["implementation_contingency"])
    upfront = (build_hours * decimal(economics["implementation_hourly_cash_rate"])
               * (one + contingency) * decimal(upfront_multiplier))
    recurring = ((decimal(option["monthly_tools_cost"]) + decimal(option["monthly_support_cost"]))
                 * decimal(recurring_multiplier))
    if upfront <= zero or recurring < zero or contingency < zero:
        raise ValueError("Cash costs must be nonnegative, with positive upfront cost")

    implementation_months = option["implementation_months"] + delay_months
    horizon = economics["evaluation_horizon_months"]
    if (not isinstance(implementation_months, int) or not isinstance(horizon, int)
            or not 0 <= implementation_months < horizon or horizon < 12):
        raise ValueError("Use whole months and an evaluation horizon of at least 12 months")
    ramp = [decimal(x) for x in economics["first_live_month_benefit_factors"]]
    if any(x < zero or x > one for x in ramp):
        raise ValueError("Benefit ramp factors must be between zero and one")

    # Full upfront outlay at kickoff. Fees begin at go-live, even during ramp.
    cumulative = -upfront
    payback = None
    cash_flows = [{"month": 0, "cash_flow": -upfront, "cumulative_cash": cumulative}]
    for month in range(1, horizon + 1):
        if month <= implementation_months:
            flow = zero
        else:
            live_index = month - implementation_months - 1
            benefit_factor = ramp[live_index] if live_index < len(ramp) else one
            flow = gross_cash * benefit_factor - recurring
        before = cumulative
        cumulative += flow
        # Interpolate within the crossing month assuming cash accrues evenly.
        if payback is None and before < zero <= cumulative and flow > zero:
            payback = decimal(month - 1) + (-before / flow)
        cash_flows.append({"month": month, "cash_flow": flow, "cumulative_cash": cumulative})

    net_cash = gross_cash - recurring
    return {
        "option": option_id,
        "name": option["name"],
        "upfront_cost": upfront,
        "implementation_months": implementation_months,
        "net_hours_saved": saved_hours,
        "avoided_vendor_hours": avoided_vendor_hours,
        "released_staff_hours": released_staff_hours,
        "monthly_capacity_value": capacity_value,
        "monthly_gross_cash_savings": gross_cash,
        "monthly_recurring_cost": recurring,
        "monthly_net_cash_benefit": net_cash,
        "annual_steady_net_cash_benefit": 12 * net_cash,
        "steady_payback_months": upfront / net_cash if net_cash > zero else None,
        "kickoff_payback_months": payback,
        "year_one_net_cash": sum(x["cash_flow"] for x in cash_flows if x["month"] <= 12),
        "horizon_months": horizon,
        "monthly_cash_flows": cash_flows,
    }


def sensitivity(config):
    """One-way changes to B; all unmentioned assumptions stay at base."""
    changes = [
        ("Base", {}),
        ("Net time saved -25%", {"time_multiplier": "0.75"}),
        ("Cash realization 25%", {"cash_share": "0.25"}),
        ("Recurring cost +50%", {"recurring_multiplier": "1.5"}),
        ("Upfront cost +25%", {"upfront_multiplier": "1.25"}),
        ("Go-live delay +2 months", {"delay_months": 2}),
        ("Net time saved +25%", {"time_multiplier": "1.25"}),
        ("No cash realization", {"cash_share": "0"}),
    ]
    return [{"scenario": label, **evaluate(config, "B", **kwargs)} for label, kwargs in changes]


def number(value, places=0):
    if value is None:
        return "N/A"
    step = Decimal(1).scaleb(-places)
    return f"{value.quantize(step, rounding=ROUND_HALF_UP):,.{places}f}"


def payback_label(result):
    if result["monthly_net_cash_benefit"] <= 0:
        return "No payback"
    if result["kickoff_payback_months"] is None:
        return f"Not reached within {result['horizon_months']} months"
    return number(result["kickoff_payback_months"], 1)


def print_report(results, sensitivities):
    print("SYNTHETIC CASE | USD | illustrative assumptions, not vendor quotes\n")
    print("| Metric | A | B | C |\n| --- | ---: | ---: | ---: |")
    rows = [
        ("Upfront cost", "upfront_cost", 0),
        ("Net hours saved / month", "net_hours_saved", 0),
        ("Cash-reducing supplier hours / month", "avoided_vendor_hours", 0),
        ("Gross cash savings / month", "monthly_gross_cash_savings", 0),
        ("Recurring cost / month", "monthly_recurring_cost", 0),
        ("Net cash benefit / month", "monthly_net_cash_benefit", 0),
        ("Steady annual net cash benefit", "annual_steady_net_cash_benefit", 0),
        ("Salaried capacity value / month (non-cash)", "monthly_capacity_value", 0),
        ("Steady payback (months; excludes rollout/ramp)", "steady_payback_months", 1),
        ("Year-one net cash from kickoff", "year_one_net_cash", 0),
    ]
    for label, key, places in rows:
        print("| " + " | ".join([label] + [number(r[key], places) for r in results]) + " |")
    print("| Cash payback from kickoff (months) | " + " | ".join(payback_label(r) for r in results) + " |")
    print("\n| B sensitivity | Net cash / month | Payback from kickoff (months) | Year-one net cash |")
    print("| --- | ---: | ---: | ---: |")
    for r in sensitivities:
        print(f"| {r['scenario']} | {number(r['monthly_net_cash_benefit'])} | "
              f"{payback_label(r)} | {number(r['year_one_net_cash'])} |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Include all monthly cash flows as JSON")
    args = parser.parse_args()
    with Path(__file__).with_name("assumptions.json").open(encoding="utf-8") as source:
        config = json.load(source, parse_float=Decimal)
    results = [evaluate(config, key) for key in ("A", "B", "C")]
    sensitivities = sensitivity(config)
    if args.json:
        print(json.dumps({"synthetic": True, "currency": config["currency"],
                          "options": results, "sensitivity": sensitivities}, default=str, indent=2))
    else:
        print_report(results, sensitivities)


if __name__ == "__main__":
    main()
