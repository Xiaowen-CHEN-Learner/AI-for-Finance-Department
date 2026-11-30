"""Turn pilot timings into the terms of the business case, and say what would confirm it.

    python pilot/compare_to_business_case.py                      what the pilot has to show
    python pilot/compare_to_business_case.py pilot/timing_log.csv with timings: what they imply

The business case (``examples/ai-implementation-business-case``) says option B
saves 110 net hours a month and pays back 10.5 months from kickoff. Nothing in
this repository has measured that. This script does two things:

1. Without a timing log it prints the thresholds: how many net hours a month
   option B must save for a given payback, worked out with the business case's
   own model. Set these before the pilot, not after.
2. With a timing log it converts minutes per activity into a saving share per
   activity, applies each share to that activity's baseline hours, and reruns
   the business case with the result.

The second step rests on one assumption that the pilot cannot test: that the
share of time saved on a small synthetic close carries over to a real month.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASE = HERE.parents[1] / "ai-implementation-business-case"


def load_case():
    spec = importlib.util.spec_from_file_location("business_case_model", CASE / "model.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = json.loads((CASE / "assumptions.json").read_text(encoding="utf-8"))
    return module, config


def baseline() -> dict:
    with (HERE / "activity_baseline.csv").open(encoding="utf-8", newline="") as handle:
        return {r["activity_id"]: r for r in csv.DictReader(handle)}


def hours_for_payback(module, config, months: int, option: str = "B") -> Decimal | None:
    """The smallest net hours saved a month that pays back within ``months`` from kickoff."""
    base = module.evaluate(config, option)["net_hours_saved"]
    total = Decimal(str(config["baseline"]["monthly_workflow_hours"]))
    low, high = Decimal("0"), (total / base).quantize(Decimal("0.0001"), rounding="ROUND_DOWN")

    def pays(multiplier):
        try:
            result = module.evaluate(config, option, time_multiplier=multiplier)
        except ValueError:
            return False
        payback = result["kickoff_payback_months"]
        return payback is not None and payback <= months

    if not pays(high):
        return None
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (low, middle) if pays(middle) else (middle, high)
    return (base * high).quantize(Decimal("0.1"))


def thresholds(module, config) -> list[dict]:
    total = Decimal(str(config["baseline"]["monthly_workflow_hours"]))
    base = module.evaluate(config, "B")
    rows = [{"payback_within_months": "business case as written",
             "net_hours_saved_per_month": base["net_hours_saved"],
             "share_of_baseline_hours": base["net_hours_saved"] / total * 100,
             "payback_months": base["kickoff_payback_months"]}]
    for months in (12, 18, 24, 36):
        needed = hours_for_payback(module, config, months)
        rows.append({"payback_within_months": months, "net_hours_saved_per_month": needed,
                     "share_of_baseline_hours": None if needed is None else needed / total * 100,
                     "payback_months": months})
    return rows


def from_timings(path: Path, module, config) -> dict:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    minutes: dict = defaultdict(lambda: defaultdict(list))
    review: dict = defaultdict(list)
    for r in rows:
        minutes[r["activity_id"]][r["arm"]].append(Decimal(r["minutes"]))
        if r["arm"] == "assisted":
            review[r["activity_id"]].append(Decimal(r["of_which_review_minutes"] or 0))
    activities, implied, review_hours = [], Decimal(0), Decimal(0)
    for activity, spec in baseline().items():
        manual, assisted = minutes[activity]["manual"], minutes[activity]["assisted"]
        if not manual or not assisted:
            raise SystemExit(f"{activity}: the log needs both a manual and an assisted timing")
        m, a = sum(manual) / len(manual), sum(assisted) / len(assisted)
        share = 1 - a / m
        hours = Decimal(spec["baseline_hours_per_month"])
        implied += hours * share
        review_hours += hours * (sum(review[activity]) / len(review[activity])) / m
        activities.append({"activity_id": activity, "activity": spec["activity"],
                           "manual_minutes": m, "assisted_minutes": a, "time_saved_share": share * 100,
                           "baseline_hours": hours, "implied_hours_saved": hours * share})
    base = module.evaluate(config, "B")
    multiplier = implied / base["net_hours_saved"]
    result = module.evaluate(config, "B", time_multiplier=multiplier) if implied > 0 else None
    participants = sorted({r["participant_id"] for r in rows})
    return {"participants": participants, "activities": activities, "implied_net_hours": implied,
            "implied_review_hours": review_hours, "multiplier": multiplier,
            "payback_months": None if result is None else result["kickoff_payback_months"],
            "business_case_hours": base["net_hours_saved"],
            "business_case_payback": base["kickoff_payback_months"],
            "illustration": any(p.startswith("ILLUSTRATION") for p in participants)}


def main() -> int:
    module, config = load_case()
    print("What the pilot has to show (option B, from the business case's own model)\n")
    print("| Payback from kickoff | Net hours saved a month | Share of the 240 baseline hours |")
    print("| --- | ---: | ---: |")
    for row in thresholds(module, config):
        label = row["payback_within_months"]
        label = f"within {label} months" if isinstance(label, int) else f"{label}: {row['payback_months']:.1f} months"
        if row["net_hours_saved_per_month"] is None:
            print(f"| {label} | not reachable | |")
        else:
            print(f"| {label} | {row['net_hours_saved_per_month']:.1f} | {row['share_of_baseline_hours']:.0f}% |")
    if len(sys.argv) < 2:
        print("\nNo timing log given. Nothing has been measured yet.")
        return 0
    found = from_timings(Path(sys.argv[1]), module, config)
    if found["illustration"]:
        print("\n*** ILLUSTRATION ONLY. These timings are invented to show the arithmetic. ***")
    print(f"\nTimings from {len(found['participants'])} participant(s)\n")
    print("| Activity | Manual, min | Assisted, min | Time saved | Baseline hours | Implied hours saved |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for a in found["activities"]:
        print(f"| {a['activity']} | {a['manual_minutes']:.0f} | {a['assisted_minutes']:.0f} | "
              f"{a['time_saved_share']:.0f}% | {a['baseline_hours']:.0f} | {a['implied_hours_saved']:.1f} |")
    payback = "no payback" if found["payback_months"] is None else f"{found['payback_months']:.1f} months"
    print(f"\nImplied net hours saved a month: {found['implied_net_hours']:.1f} "
          f"(business case: {found['business_case_hours']:.0f}).")
    print(f"Of the assisted time, review would take about {found['implied_review_hours']:.1f} hours a month "
          f"(business case: {config['options']['B']['additional_review_hours']}).")
    print(f"Payback from kickoff at that saving: {payback} (business case: {found['business_case_payback']:.1f}).")
    if len(found["participants"]) < 5:
        print("Fewer than five participants: treat this as a reading, not a result.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
