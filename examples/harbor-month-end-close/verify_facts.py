"""Recompute the fact list from the ledger, without using the pipeline's code.

    python verify_facts.py            check outputs/2027-09/submission-2 and write the result
    python verify_facts.py --quiet    print the summary line only

This script imports nothing from ``harbor``. It reads the files a reviewer
would read: the aligned ledger, the closed periods, the budget and the rate
table. It works out each fact a second time, row by row, with its own
formulas, and compares the result with ``pack/facts.json``.

Two kinds of agreement are reported, and they are not the same:

* "recomputed"   derived here from ledger, budget and rates only;
* "tied"         depends on the reforecast schedule, which is taken as given
                 and only checked for arithmetic (outlook = actual + forecast).

A match shows the pipeline's arithmetic is right. It does not show that the
ledger is right: a document dated into the wrong month matches perfectly.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
PERIOD = "2027-09"
RUN = HERE / "outputs" / PERIOD / "submission-2"
ZERO = D(0)
LINE = {"4000": "rev_adv", "4010": "rev_anl", "5000": "dc", "6100": "opex_sales", "6200": "opex_finance",
        "6300": "opex_people", "6400": "opex_it", "6500": "opex_mgmt", "4900": "ic_inc", "6900": "ic_exp"}
DEPARTMENTS = ["opex_sales", "opex_finance", "opex_people", "opex_it", "opex_mgmt"]
TOLERANCE = {"usd": D("0.01"), "pct": D("0.01"), "points": D("0.01"), "hours": ZERO, "rate": D("0.01"),
             "ratio": D("0.0001"), "fx": ZERO, "count": ZERO}


def read(path) -> list[dict]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def cents(value: D) -> D:
    return value.quantize(D("0.01"), ROUND_HALF_UP)


def num(text: str) -> D:
    return D(text) if text not in ("", None) else ZERO


def subtotals(lines: dict) -> dict:
    out = defaultdict(lambda: ZERO, lines)
    out["rev"] = out["rev_adv"] + out["rev_anl"]
    out["gm"] = out["rev"] - out["dc"]
    out["opex"] = sum((out[d] for d in DEPARTMENTS), ZERO)
    out["ebitda"] = out["gm"] - out["opex"] + out["ic_inc"] - out["ic_exp"]
    return out


def recompute(run: Path = RUN, data: Path = HERE / "data", config: Path = HERE / "config") -> dict:
    """Every fact this script can work out, by name."""
    month_rows = read(run / "05_Combined_Data.csv")
    closed = read(data / "closed_periods.csv")
    budget = read(data / "budget_FY2027.csv")
    fx = {r["rate_id"]: D(r["rate"]) for r in read(data / PERIOD / "submission-2" / "fx_rates.csv")}
    budget_fx = fx["FX-EURUSD-2027-BUD"]
    engagement = json.loads((config / "engagement.json").read_text(encoding="utf-8"))
    periods = sorted({r["fiscal_period"] for r in closed} | {PERIOD})
    ledger = {p: [r for r in closed if r["fiscal_period"] == p] for p in periods}
    ledger[PERIOD] = month_rows

    def fb(currency: str) -> D:
        return budget_fx if currency == "EUR" else D(1)

    def fa(row: dict) -> D:
        return D(1) if row["fx_rate_id"] == "USD-PAR" else fx[row["fx_rate_id"]]

    def shown(row: dict, column: str = "group_amount") -> D:
        amount = num(row[column])
        return -amount if row["group_account"].startswith("4") else amount

    def actual_lines(rows) -> dict:
        out: dict = defaultdict(lambda: ZERO)
        for r in rows:
            out[LINE[r["group_account"]]] += shown(r)
        return subtotals(out)

    def budget_lines(months) -> dict:
        out: dict = defaultdict(lambda: ZERO)
        for r in budget:
            if r["period"] in months:
                out[LINE[r["group_account"]]] += D(r["amount"]) * fb(r["currency"])
        return subtotals(out)

    def effects(period: str) -> dict:
        """The budget-to-actual effects for one month, worked out from the rows."""
        rows = ledger[period]
        plan = [r for r in budget if r["period"] == period]
        plan_revenue = [r for r in plan if r["line"] == "revenue"]
        plan_rate = {(r["client_id"], r["service_type"]): D(r["rate"]) for r in plan_revenue}
        revenue = [r for r in rows if r["report_line"] == "revenue"]
        planned_hours = sum((D(r["hours"]) for r in plan_revenue), ZERO)
        planned_usd = sum((D(r["amount"]) * fb(r["currency"]) for r in plan_revenue), ZERO)
        hours = sum((num(r["quantity"]) for r in revenue), ZERO)
        e: dict = defaultdict(lambda: ZERO)
        e["volume"] = (hours - planned_hours) * planned_usd / planned_hours
        at_budget_rates = ZERO
        for r in revenue:
            rate = plan_rate.get((r["client_id"], r["service_type"]), num(r["unit_price"]))
            local, to_usd = shown(r, "functional_amount"), fb(r["functional_currency"])
            at_budget_rates += num(r["quantity"]) * rate * to_usd
            e["price"] += (local - num(r["quantity"]) * rate) * to_usd
            e["rev_fx"] += local * (fa(r) - to_usd)
        e["mix"] = at_budget_rates - planned_usd - e["volume"]
        cost_fx = ZERO
        for entity in sorted({r["entity_id"] for r in plan}):
            line = next(r for r in plan if r["line"] == "direct_cost" and r["entity_id"] == entity)
            to_usd, cost_rate = fb(line["currency"]), D(line["rate"])
            sold_plan = sum((D(r["hours"]) for r in plan_revenue if r["entity_id"] == entity), ZERO)
            per_hour = D(line["hours"]) / sold_plan
            sold = sum((num(r["quantity"]) for r in revenue if r["entity_id"] == entity), ZERO)
            delivery = [r for r in rows if r["report_line"] == "direct_cost" and r["entity_id"] == entity]
            used = sum((num(r["quantity"]) for r in delivery), ZERO)
            cost = sum((num(r["functional_amount"]) for r in delivery), ZERO)
            e["del_volume"] -= (sold - sold_plan) * per_hour * cost_rate * to_usd
            e["del_efficiency"] -= (used - sold * per_hour) * cost_rate * to_usd
            e["del_rate"] -= (cost - used * cost_rate) * to_usd
            cost_fx += sum((num(r["functional_amount"]) * (fa(r) - to_usd) for r in delivery), ZERO)
        for r in rows:
            if r["report_line"] == "opex":
                to_usd = fb(r["functional_currency"])
                e["spend_" + LINE[r["group_account"]][5:]] -= num(r["functional_amount"]) * to_usd
                cost_fx += num(r["functional_amount"]) * (fa(r) - to_usd)
        for r in plan:
            if r["line"] == "opex":
                e["spend_" + LINE[r["group_account"]][5:]] += D(r["amount"]) * fb(r["currency"])
        e["fx"] = e.pop("rev_fx") - cost_fx
        actual, planned = actual_lines(rows), budget_lines([period])
        e["ic_residual"] = (actual["ic_inc"] - actual["ic_exp"]) - (planned["ic_inc"] - planned["ic_exp"])
        return e

    out: dict = {}
    scopes = {"m": [PERIOD], "ytd": [p for p in periods if p <= PERIOD]}
    for prefix, months in scopes.items():
        rows = [r for p in months for r in ledger[p]]
        actual, planned = actual_lines(rows), budget_lines(months)
        for line in ["rev_adv", "rev_anl", "rev", "dc", "gm", *DEPARTMENTS, "opex", "ebitda"]:
            variance = cents(actual[line]) - cents(planned[line])
            out[f"{prefix}.{line}.actual"], out[f"{prefix}.{line}.budget"] = actual[line], planned[line]
            out[f"{prefix}.{line}.var"] = variance
            out[f"{prefix}.{line}.var_pct"] = variance / abs(planned[line]) * 100
        for line in ("gm", "ebitda"):
            a, b = actual[line] / actual["rev"] * 100, planned[line] / planned["rev"] * 100
            out[f"{prefix}.{line}_pct.actual"], out[f"{prefix}.{line}_pct.budget"] = a, b
            out[f"{prefix}.{line}_pct.var"] = a - b
        total: dict = defaultdict(lambda: ZERO)
        for p in months:
            for name, value in effects(p).items():
                total[name] += value
        for name, value in total.items():
            out[f"{prefix}.bridge.{name}"] = cents(value)

        revenue = [r for r in rows if r["report_line"] == "revenue"]
        plan_revenue = [r for r in budget if r["period"] in months and r["line"] == "revenue"]
        hours = sum((num(r["quantity"]) for r in revenue), ZERO)
        planned_hours = sum((D(r["hours"]) for r in plan_revenue), ZERO)
        out[f"{prefix}.hours.actual"], out[f"{prefix}.hours.budget"] = hours, planned_hours
        out[f"{prefix}.hours.var"] = hours - planned_hours
        out[f"{prefix}.rate.actual"], out[f"{prefix}.rate.budget"] = actual["rev"] / hours, planned["rev"] / planned_hours
        for entity in sorted({r["entity_id"] for r in rows}):
            used = sum((num(r["quantity"]) for r in rows if r["report_line"] == "direct_cost" and r["entity_id"] == entity), ZERO)
            sold = sum((num(r["quantity"]) for r in revenue if r["entity_id"] == entity), ZERO)
            out[f"{prefix}.efficiency.{entity.lower()}"] = used / sold
        plan_rate = {(r["client_id"], r["service_type"], r["period"]): D(r["rate"]) for r in plan_revenue}
        for client in sorted({r["client_id"] for r in revenue} | {r["client_id"] for r in plan_revenue}):
            mine = [r for r in revenue if r["client_id"] == client]
            theirs = [r for r in plan_revenue if r["client_id"] == client]
            got = want = ZERO                     # a client's revenue is shown per service, then added up
            for service in sorted({r["service_type"] for r in mine + theirs}):
                got += cents(sum((shown(r, "functional_amount") * fa(r) for r in mine
                                  if r["service_type"] == service), ZERO))
                want += cents(sum((D(r["amount"]) * fb(r["currency"]) for r in theirs
                                   if r["service_type"] == service), ZERO))
            key = f"{prefix}.client.{client.lower()}"
            out[f"{key}.actual"], out[f"{key}.var"] = got, got - want
            out[f"{key}.hours_var"] = sum((num(r["quantity"]) for r in mine), ZERO) - sum((D(r["hours"]) for r in theirs), ZERO)
            out[f"{key}.rate_effect"] = sum(
                ((num(r["unit_price"]) - plan_rate.get((client, r["service_type"], r["fiscal_period"]), num(r["unit_price"])))
                 * num(r["quantity"]) * fb(r["functional_currency"]) for r in mine), ZERO)

    european = next(r for r in month_rows if r["functional_currency"] == "EUR")
    out["m.fx.actual"], out["m.fx.budget"] = fa(european), budget_fx

    # Outlook: the forecast schedule is taken as given; everything around it is recomputed.
    forecast = read(run / "forecast" / "reforecast.csv")
    ahead = sorted({r["period"] for r in forecast})
    names = {"REV": "rev", "DC": "dc", "GM": "gm", "OPEX": "opex", "EBITDA": "ebitda"}
    year = budget_lines(sorted({r["period"] for r in budget}))
    to_go_plan = budget_lines(ahead)
    for line_id, line in names.items():
        to_go = sum((D(r["forecast_usd"]) for r in forecast if r["line_id"] == line_id), ZERO)
        full = cents(out[f"ytd.{line}.actual"]) + to_go
        out[f"q4.{line}.forecast"], out[f"q4.{line}.budget"] = to_go, to_go_plan[line]
        out[f"q4.{line}.var"] = to_go - cents(to_go_plan[line])
        out[f"fy.{line}.outlook"], out[f"fy.{line}.budget"] = full, year[line]
        out[f"fy.{line}.var"] = full - cents(year[line])
    target = D(engagement["target_ebitda_margin"])
    out["fy.ebitda_pct.outlook"] = out["fy.ebitda.outlook"] / out["fy.rev.outlook"] * 100
    out["fy.ebitda_pct.budget"] = year["ebitda"] / year["rev"] * 100
    out["fy.ebitda_pct.target"] = target * 100
    out["fy.gap_to_target"] = out["fy.ebitda.outlook"] - cents(out["fy.rev.outlook"] * target)

    register = read(run / "01_Source_Register.csv")
    log, controls = read(run / "10_Exceptions.csv"), read(run / "release_controls.csv")
    out["run.files"] = D(sum(1 for r in register if r["status"] == "read"))
    out["run.rows_read"] = D(sum(int(r["data_rows"]) for r in register))
    out["run.rows_accepted"], out["run.rows_rejected"] = D(len(month_rows)), D(len(read(run / "rejected_rows.csv")))
    out["run.exceptions"] = D(len(log))
    out["run.review_items"] = D(sum(1 for r in log if r["severity"] in ("review", "warning")))
    for name, status in (("pass", "PASS"), ("fail", "FAIL"), ("na", "NOT APPLICABLE")):
        out[f"run.controls_{name}"] = D(sum(1 for r in controls if r["status"] == status))
    by_record = {r["record_id"]: r for r in month_rows}
    out["_documents"] = {record: num(row["group_amount"]) for record, row in by_record.items()}
    return out


def verify(run: Path = RUN) -> tuple[list[dict], dict]:
    facts = json.loads((run / "pack" / "facts.json").read_text(encoding="utf-8"))
    again = recompute(run)
    documents = again.pop("_documents")
    commentary = (HERE / "commentary" / f"{PERIOD}.md").read_text(encoding="utf-8")
    rows = []
    for fact in facts:
        name, value = fact["name"], D(fact["value"])
        used = ("{" + name + "}") in commentary or ("{" + name + "|") in commentary
        if name.startswith("m.document."):
            mine = documents.get(fact["source"].split("#")[1])
        else:
            mine = again.get(name)
        if mine is None:
            basis, difference, ok = "not recomputed", "", ""
        else:
            basis = "tied" if name.startswith(("q4.", "fy.")) and ".budget" not in name and "target" not in name \
                else "recomputed"
            difference = abs(mine - value)
            ok = "yes" if difference <= TOLERANCE[fact["unit"]] + D("0.005") else "NO"
        rows.append({"id": fact["id"], "name": name, "in_facts": fact["value"],
                     "recomputed": "" if mine is None else str(mine.quantize(D("0.0001"))),
                     "difference": "" if difference == "" else str(difference.quantize(D("0.0001"))),
                     "basis": basis, "used_in_commentary": "yes" if used else "no", "agrees": ok})
    used_rows = [r for r in rows if r["used_in_commentary"] == "yes"]
    summary = {
        "facts": len(rows),
        "recomputed": sum(1 for r in rows if r["basis"] == "recomputed"),
        "tied_to_forecast_schedule": sum(1 for r in rows if r["basis"] == "tied"),
        "not_recomputed": [r["name"] for r in rows if r["basis"] == "not recomputed"],
        "disagreements": [r["name"] for r in rows if r["agrees"] == "NO"],
        "used_in_commentary": len(used_rows),
        "used_and_recomputed": sum(1 for r in used_rows if r["basis"] == "recomputed" and r["agrees"] == "yes"),
        "used_and_tied": sum(1 for r in used_rows if r["basis"] == "tied" and r["agrees"] == "yes"),
        "used_and_unchecked": [r["name"] for r in used_rows if r["agrees"] != "yes"],
    }
    return rows, summary


def main() -> int:
    rows, summary = verify()
    target = HERE / "evaluation" / "facts_verification.csv"
    target.parent.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{summary['facts']} facts: {summary['recomputed']} recomputed from the ledger, "
          f"{summary['tied_to_forecast_schedule']} tied to the forecast schedule, "
          f"{len(summary['not_recomputed'])} not recomputed, {len(summary['disagreements'])} disagree")
    print(f"{summary['used_in_commentary']} facts are used in the commentary: "
          f"{summary['used_and_recomputed']} recomputed, {summary['used_and_tied']} tied, "
          f"{len(summary['used_and_unchecked'])} unchecked")
    if "--quiet" not in sys.argv:
        for name in summary["disagreements"]:
            row = next(r for r in rows if r["name"] == name)
            print(f"  DISAGREE {name}: facts {row['in_facts']}, recomputed {row['recomputed']}")
        for name in summary["not_recomputed"]:
            print(f"  not recomputed: {name}")
    return 1 if summary["disagreements"] or summary["used_and_unchecked"] else 0


if __name__ == "__main__":
    sys.exit(main())
