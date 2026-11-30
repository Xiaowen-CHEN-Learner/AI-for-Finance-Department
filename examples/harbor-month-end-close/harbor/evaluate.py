"""Measure the workflow: what it catches, what it raises wrongly, how far its forecast lands.

Three control sets are compared on the same planted errors:

* ``none``      every delivered row taken at face value: what a stack-and-sum would report;
* ``playbook``  the controls the Version 2 playbooks specify;
* ``extended``  those plus the five analytic checks in ``checks.py``.

Each error is planted alone in an otherwise clean month, so its effect and its
detection can be attributed to it.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from statistics import mean, median

from . import company as co
from . import dataset as ds
from . import errors as er
from .close import PREPARED, run_close
from .consolidate import by_line, display_cells
from .forecast import reforecast
from .variance import STATEMENT_LINES, month_bridge

ZERO = Decimal(0)
MODES = ("playbook", "extended")


def _run(scenario: er.Scenario, mode: str, closed):
    return run_close(ds.memory_inputs(scenario.books, scenario.month, mode, tables=scenario.tables,
                                      fx=scenario.fx, budget_version=scenario.budget_version, closed=closed))


def _budget_ebitda(result) -> Decimal:
    inputs = result.inputs
    period = inputs.engagement["run"]["reporting_period"]
    return month_bridge(period, [], inputs.budget, inputs.fx, inputs.engagement).budget["EBITDA"]


def detection(seeds, month: int = 9, progress=None) -> tuple[list[dict], list[dict]]:
    """One row per seed and error, and one row per item raised on clean data."""
    rows, alarms = [], []
    for seed in seeds:
        books = co.Books(seed)
        closed = ds.truth_ledger(books, range(1, month))
        clean = er.Scenario.clean(books, month)
        truth = _run(clean, "none", closed)
        truth_lines = {r["line_id"]: r["consolidated"] for r in truth.consolidation.statement}
        truth_budget = _budget_ebitda(truth)
        for mode in MODES:
            result = _run(clean, mode, closed)
            if result.status != PREPARED or result.consolidation.totals["EBITDA"] != truth_lines["EBITDA"]:
                raise AssertionError(f"seed {seed}: the clean month does not close cleanly under {mode}")
            for e in result.exceptions:
                alarms.append({"seed": seed, "controls": mode, "code": e.code, "severity": e.severity,
                               "where": e.business_key or e.source_id, "reason": e.reason})
        for error_id in er.CATALOG:
            scenario = clean.copy()
            planted = er.plant(scenario, error_id, seed)
            naive = _run(scenario, "none", closed)
            lines = {r["line_id"]: r["consolidated"] for r in naive.consolidation.statement}
            row = {"seed": seed, "error_id": error_id, "name": planted.name, "origin": planted.origin,
                   "variant": planted.variant, "where": planted.source_id, "detail": planted.detail,
                   "ebitda_effect_usd": lines["EBITDA"] - truth_lines["EBITDA"],
                   "budget_ebitda_effect_usd": (_budget_ebitda(naive) - truth_budget).quantize(Decimal("0.01")),
                   "largest_line_effect_usd": max(abs(lines[k] - truth_lines[k]) for k in STATEMENT_LINES)}
            for mode in MODES:
                verdict, codes = er.outcome(planted, _run(scenario, mode, closed).exceptions)
                row[f"{mode}_outcome"], row[f"{mode}_codes"] = verdict, " ".join(codes)
            rows.append(row)
        if progress:
            progress(seed)
    return rows, alarms


def clean_months(seeds, months=(7, 8, 9, 10, 11, 12)) -> tuple[list[dict], dict]:
    """Everything the controls raise on months with nothing planted: the reviewer's wasted effort."""
    items, closes = [], 0
    for seed in seeds:
        books = co.Books(seed)
        for month in months:
            closed = ds.truth_ledger(books, range(1, month))
            clean = er.Scenario.clean(books, month)
            closes += 1
            for mode in MODES:
                result = _run(clean, mode, closed)
                if result.status != PREPARED:
                    raise AssertionError(f"seed {seed}, month {month}: a clean month did not close under {mode}")
                for e in result.exceptions:
                    items.append({"seed": seed, "period": co.period_label(month), "controls": mode,
                                  "code": e.code, "severity": e.severity,
                                  "where": e.business_key or e.source_id, "reason": e.reason})
    summary = {"closes": closes}
    for mode in MODES:
        mine = [i for i in items if i["controls"] == mode]
        summary[mode] = {"items": len(mine), "items_per_close": len(mine) / closes,
                         "by_code": dict(Counter(i["code"] for i in mine))}
    return items, summary


def legitimate(seeds, month: int = 9) -> tuple[list[dict], dict]:
    """Plant each legitimate but unusual document alone and see which controls point at it."""
    from . import legit
    rows = []
    for seed in seeds:
        books = co.Books(seed)
        closed = ds.truth_ledger(books, range(1, month))
        clean = er.Scenario.clean(books, month)
        baseline = {mode: {(e.code, e.business_key) for e in _run(clean, mode, closed).exceptions} for mode in MODES}
        for item_id in legit.CATALOG:
            scenario = clean.copy()
            planted = legit.plant(scenario, item_id, seed)
            row = {"seed": seed, "item_id": item_id, "name": planted.name, "where": planted.source_id,
                   "detail": planted.detail}
            for mode in MODES:
                found = [e for e in _run(scenario, mode, closed).exceptions
                         if (e.code, e.business_key) not in baseline[mode]]
                verdict, codes = legit.raised(planted, found)
                row[f"{mode}_outcome"], row[f"{mode}_codes"] = verdict, " ".join(codes)
            rows.append(row)
    table = []
    for item_id in sorted({r["item_id"] for r in rows}):
        group = [r for r in rows if r["item_id"] == item_id]
        entry = {"item_id": item_id, "name": group[0]["name"], "runs": len(group)}
        for mode in MODES:
            counts = Counter(r[f"{mode}_outcome"] for r in group)
            for verdict in ("quiet", "flagged", "stopped"):
                entry[f"{mode}_{verdict}"] = counts.get(verdict, 0)
        table.append(entry)
    summary = {"runs": len(rows), "kinds": len(table), "by_item": table}
    for mode in MODES:
        noisy = sum(1 for r in rows if r[f"{mode}_outcome"] != "quiet")
        summary[mode] = {"raised_runs": noisy, "raised_share": noisy / len(rows),
                         "kinds_never_raised": [e["item_id"] for e in table if e[f"{mode}_quiet"] == e["runs"]]}
    return rows, summary


def summarise_detection(rows: list[dict], alarms: list[dict], seeds: int) -> dict:
    by_error: dict = defaultdict(list)
    for row in rows:
        by_error[row["error_id"]].append(row)
    table = []
    for error_id, group in sorted(by_error.items()):
        entry = {"error_id": error_id, "name": group[0]["name"], "origin": group[0]["origin"], "runs": len(group),
                 "median_abs_ebitda_effect_usd": median(abs(r["ebitda_effect_usd"]) for r in group),
                 "median_largest_line_effect_usd": median(r["largest_line_effect_usd"] for r in group)}
        for mode in MODES:
            counts = Counter(r[f"{mode}_outcome"] for r in group)
            for verdict in ("stopped", "flagged", "missed"):
                entry[f"{mode}_{verdict}"] = counts.get(verdict, 0)
        table.append(entry)
    out = {"runs": len(rows), "seeds": seeds, "error_types": len(by_error), "by_error": table}
    exposure = sum((abs(r["ebitda_effect_usd"]) for r in rows), ZERO)
    for mode in MODES:
        caught = [r for r in rows if r[f"{mode}_outcome"] != "missed"]
        always = [e["error_id"] for e in table if e[f"{mode}_missed"] == 0]
        never = [e["error_id"] for e in table if e[f"{mode}_missed"] == e["runs"]]
        clean = [a for a in alarms if a["controls"] == mode]
        out[mode] = {
            "caught_runs": len(caught), "caught_share": len(caught) / len(rows),
            "stopped_runs": sum(1 for r in rows if r[f"{mode}_outcome"] == "stopped"),
            "flagged_runs": sum(1 for r in rows if r[f"{mode}_outcome"] == "flagged"),
            "missed_runs": len(rows) - len(caught),
            "types_always_caught": always, "types_never_caught": never,
            "types_sometimes_caught": [e["error_id"] for e in table
                                       if e["error_id"] not in always and e["error_id"] not in never],
            "ebitda_exposure_usd": exposure,
            "ebitda_exposure_caught_usd": sum((abs(r["ebitda_effect_usd"]) for r in caught), ZERO),
            "ebitda_exposure_caught_share": float(sum((abs(r["ebitda_effect_usd"]) for r in caught), ZERO) / exposure),
            "items_on_clean_month_mean": len(clean) / seeds,
            "items_on_clean_month_by_code": dict(Counter(a["code"] for a in clean)),
        }
    return out


def forecast_accuracy(seeds, months=(6, 7, 8, 9, 10)) -> tuple[list[dict], dict]:
    """The run-rate reforecast against what then happened, and against two simpler guesses."""
    rows = []
    engagement = ds.engagement("2027-01")
    entities = list(co.ENTITIES)
    budget, fx = co.budget_rows(), co.fx_rows(12)
    for seed in seeds:
        books = co.Books(seed)
        ledger = ds.truth_ledger(books, range(1, 13))
        actual = {}
        for m in range(1, 13):
            lines = by_line(display_cells([r for r in ledger if r.fiscal_period == co.period_label(m)]))
            actual[m] = {k: sum((lines[(e, k)] for e in entities), ZERO) for k in ("REV", "EBITDA")}
        plan = {m: month_bridge(co.period_label(m), [], budget, fx, engagement).budget for m in range(1, 13)}
        for month in months:
            period = co.period_label(month)
            known = [r for r in ledger if r.fiscal_period <= period]
            forecast = reforecast(period, known, budget, co.fx_rows(month), engagement)
            ahead = range(month + 1, 13)
            for line in ("REV", "EBITDA"):
                truth = sum((actual[m][line] for m in ahead), ZERO)
                guess = {"reforecast": sum((r["forecast_usd"] for r in forecast if r["line_id"] == line), ZERO),
                         "budget": sum((plan[m][line] for m in ahead), ZERO),
                         "latest_month_repeated": actual[month][line] * len(ahead),
                         "average_month_repeated": sum((actual[m][line] for m in range(1, month + 1)), ZERO)
                         / month * len(ahead)}
                for method, value in guess.items():
                    rows.append({"seed": seed, "after_month": period, "line_id": line, "method": method,
                                 "months_forecast": len(ahead), "forecast_usd": value.quantize(Decimal("0.01")),
                                 "actual_usd": truth, "error_usd": (value - truth).quantize(Decimal("0.01")),
                                 "abs_error_pct": float(abs(value - truth) / abs(truth) * 100)})
    summary: dict = {}
    for line in ("REV", "EBITDA"):
        for method in ("reforecast", "budget", "latest_month_repeated", "average_month_repeated"):
            for scope, pick in (("all", lambda r: True), ("after_2027-09", lambda r: r["after_month"] == "2027-09")):
                errors = [r["abs_error_pct"] for r in rows if r["line_id"] == line and r["method"] == method and pick(r)]
                summary.setdefault(scope, {}).setdefault(line, {})[method] = mean(errors)
            signed = [float(r["error_usd"]) for r in rows if r["line_id"] == line and r["method"] == method
                      and r["after_month"] == "2027-09"]
            summary.setdefault("mean_error_usd_after_2027-09", {}).setdefault(line, {})[method] = mean(signed)
    return rows, summary


def worked_example() -> tuple[list[dict], dict]:
    """Score the ten errors of the worked example, and what is left after the second submission."""
    from . import example
    books, clean, first = example.scenarios()
    closed = ds.truth_ledger(books, range(1, example.MONTH))
    truth = _run(clean, "none", closed).consolidation.totals["EBITDA"]
    results = {mode: _run(first, mode, closed) for mode in ("none",) + MODES}
    rows = []
    for planted in first.planted:
        alone = er.replant(clean, [planted])
        effect = _run(alone, "none", closed).consolidation.totals["EBITDA"] - truth
        row = dict(planted.as_row(), ebitda_effect_alone_usd=effect)
        for mode in MODES:
            verdict, codes = er.outcome(planted, results[mode].exceptions)
            row[f"{mode}_outcome"], row[f"{mode}_codes"] = verdict, " ".join(codes)
        rows.append(row)
    summary = {"planted": len(rows), "true_ebitda_usd": truth,
               "first_submission_at_face_value_ebitda_usd": results["none"].consolidation.totals["EBITDA"]}
    for mode in MODES:
        missed = [p for p in first.planted if er.outcome(p, results[mode].exceptions)[0] == "missed"]
        second = _run(er.replant(clean, missed), mode, closed)
        summary[mode] = {
            "caught": len(rows) - len(missed), "missed": [p.error_id for p in missed],
            "second_submission_status": second.status,
            "second_submission_ebitda_usd": second.consolidation.totals["EBITDA"],
            "left_in_ebitda_usd": second.consolidation.totals["EBITDA"] - truth}
    return rows, summary
