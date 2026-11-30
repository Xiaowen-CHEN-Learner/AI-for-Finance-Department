"""Variance analysis, reforecast, fact list and the board pack.

The pack follows the template in ``Version_2/Strategic_reporting_board_Skill.md``.
Code builds every table. The commentary comes from a separate file, written
against the fact list, and is only merged in if it passes the checks in
``commentary.py``. Sections the run has no evidence for say so; they are not
filled with invented content.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median

from . import commentary as cm
from .checks import pattern_key, shown
from .close import CloseResult
from .consolidate import LABELS
from .facts import FactBook, build_facts
from .forecast import outlook, reforecast
from .outputs import write_table
from .variance import (STATEMENT_LINES, Bridge, budget_rate, actual_rates, client_table, comparison,
                       month_bridge, walk)

ZERO = Decimal(0)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
SECTIONS = ["Cover memo", "Executive summary", "Financial performance", "Outlook", "Risks and controls",
            "Decisions required"]


@dataclass
class Analysis:
    period: str
    period_name: str
    month: Bridge
    ytd: Bridge
    clients_month: list
    clients_ytd: list
    forecast: list
    outlook: list
    budget_by_month: dict
    large_documents: list
    book: FactBook


def analyse(result: CloseResult) -> Analysis:
    inputs = result.inputs
    engagement = inputs.engagement
    period = engagement["run"]["reporting_period"]
    year, month_no = (int(x) for x in period.split("-"))
    periods = [f"{year}-{m:02d}" for m in range(1, 13)]
    everything = inputs.closed + result.ledger
    month = month_bridge(period, result.ledger, inputs.budget, inputs.fx, engagement,
                         result.consolidation.totals)
    ytd = None
    for p in periods[:month_no]:
        ledger = result.ledger if p == period else [r for r in inputs.closed if r.fiscal_period == p]
        one = month if p == period else month_bridge(p, ledger, inputs.budget, inputs.fx, engagement)
        ytd = one if ytd is None else ytd + one
    budget_by_month = {p: month_bridge(p, [], inputs.budget, inputs.fx, engagement).budget for p in periods}
    names = {row["client_id"]: row["client_name"] for row in inputs.client_crosswalk}
    forecast = reforecast(period, everything, inputs.budget, inputs.fx, engagement)
    target = Decimal(engagement["target_ebitda_margin"])
    look = outlook(period, forecast, ytd.actual, budget_by_month, target)

    history: dict = {}
    for r in inputs.closed:
        history.setdefault(pattern_key(r), []).append(abs(shown(r)))
    threshold = Decimal(engagement["materiality"]["single_document_usd"])
    large = []
    for r in result.ledger:
        if r.report_line != "opex" or r.group_amount is None or abs(r.group_amount) < threshold:
            continue
        past = history.get(pattern_key(r), [])
        if not past or abs(shown(r)) >= Decimal("1.5") * Decimal(str(median(past))):
            large.append({"record_id": r.record_id, "doc_no": r.doc_no, "entity_id": r.entity_id,
                          "department": r.department, "counterparty": r.counterparty,
                          "description": r.description or r.counterparty, "amount_usd": r.group_amount})
    large.sort(key=lambda d: (-d["amount_usd"], d["doc_no"]))

    rates = actual_rates(period, result.ledger, inputs.fx, engagement)
    foreign = next(e for e, s in engagement["entities"].items()
                   if s["functional_currency"] != engagement["run"]["group_currency"])
    currency = engagement["entities"][foreign]["functional_currency"]
    counts = {s: sum(1 for e in result.exceptions if e.severity == s)
              for s in ("blocking", "reject", "review", "warning")}
    run = {"files": sum(1 for s in result.ingest.sources if s["status"] == "read"),
           "rows_read": sum(s["data_rows"] for s in result.ingest.sources),
           "rows_accepted": len(result.ledger), "rows_rejected": len(result.ingest.rejected),
           "exceptions": len(result.exceptions), "review_items": counts["review"] + counts["warning"],
           "controls_pass": sum(1 for c in result.controls if c["status"] == "PASS"),
           "controls_fail": sum(1 for c in result.controls if c["status"] == "FAIL"),
           "controls_na": sum(1 for c in result.controls if c["status"] == "NOT APPLICABLE")}
    period_name = f"{MONTHS[month_no - 1]} {year}"
    clients_month, clients_ytd = client_table(month, names), client_table(ytd, names)
    book = build_facts(period_name, month, ytd, clients_month, clients_ytd, look, forecast, budget_by_month,
                       {"actual": rates[foreign],
                        "budget": budget_rate(inputs.fx, currency, engagement["run"]["group_currency"])},
                       large, run, target)
    return Analysis(period, period_name, month, ytd, clients_month, clients_ytd, forecast, look,
                    budget_by_month, large, book)


def write_analysis(a: Analysis, folder) -> None:
    folder = Path(folder)
    write_table(comparison(a.month), folder / "variance" / "budget_vs_actual_month.csv")
    write_table(comparison(a.ytd), folder / "variance" / "budget_vs_actual_ytd.csv")
    write_table(walk(a.month), folder / "variance" / "ebitda_bridge_month.csv")
    write_table(walk(a.ytd), folder / "variance" / "ebitda_bridge_ytd.csv")
    write_table(a.clients_month, folder / "variance" / "revenue_by_client_month.csv")
    write_table(a.clients_ytd, folder / "variance" / "revenue_by_client_ytd.csv")
    write_table(a.forecast, folder / "forecast" / "reforecast.csv")
    write_table(a.outlook, folder / "forecast" / "outlook.csv")
    (folder / "pack").mkdir(parents=True, exist_ok=True)
    (folder / "pack" / "facts.json").write_text(
        json.dumps([f.as_row() for f in a.book.facts], indent=1) + "\n", encoding="utf-8")


# ------------------------------------------------------------- the pack

def _usd(value) -> str:
    if value == "" or value is None:
        return ""
    value = Decimal(value).quantize(Decimal(1), ROUND_HALF_UP)
    return f"{'-' if value < 0 else ''}{abs(value):,}"


def _table(header: list[str], rows: list[list], text: tuple = (0,)) -> list[str]:
    """A markdown table. Columns listed in ``text`` are left-aligned, the rest right-aligned."""
    rule = ["---" if i in text else "---:" for i in range(len(header))]
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(rule) + " |"]
    out += ["| " + " | ".join(str(c).replace("|", " / ") for c in row) + " |" for row in rows]
    return out + [""]


def cited_notes(text: str, notes: list[dict]) -> tuple[list[dict], list[str]]:
    """The business notes a text cites, and any cited id that does not exist."""
    by_id = {n["note_id"]: n for n in notes}
    ids = sorted(set(re.findall(r"\bN\d\d\b", text)))
    return [by_id[i] for i in ids if i in by_id], [i for i in ids if i not in by_id]


def board_pack(result: CloseResult, a: Analysis, text: str, author: str) -> str:
    engagement = result.inputs.engagement
    book, f = a.book, a.book.by_name
    month, ytd = {r["line_id"]: r for r in comparison(a.month)}, {r["line_id"]: r for r in comparison(a.ytd)}
    look = {r["line_id"]: r for r in a.outlook}
    year = a.period.split("-")[0]

    def part(name):
        return cm.render(cm.section(text, name), book)

    lines = [
        f"# Finance Report to the Board: Harbor Business Services (synthetic), {a.period_name}", "",
        f"Classification: synthetic example, not confidential | Pack version: {a.period}-v2 | "
        f"Status: Draft, pending Controller review and CFO sign-off",
        f"Reporting period: {a.period_name} | Year to date: January to {a.period_name} | "
        "Source cutoff: second submission of the entities",
        f"Basis of preparation: {engagement['run']['basis']} | Currency: USD, whole dollars",
        f"Versions: budget {engagement['approved_budget_version']}, actuals submission 2, "
        "outlook run-rate reforecast (mechanical; not a management forecast)",
        f"Prepared by: the close workflow (tables) and {author} (commentary) | Reviewed by: nobody yet | "
        "Approved by: nobody yet",
        "Sign convention: variances are actual less budget; a minus sign means below budget. "
        "Each figure in the text is followed by its evidence id.", "",
        "## 1. Cover memo", "", part("Cover memo"), "",
        "## 2. Executive summary", "", part("Executive summary"), "",
        "## 3. Financial performance", ""]
    rows = []
    for line in STATEMENT_LINES:
        m, y, o = month[line], ytd[line], look.get(line, {})
        rows.append([LABELS[line], _usd(m["actual_usd"]), _usd(m["budget_usd"]), _usd(m["variance_usd"]),
                     m["variance_pct"], _usd(y["actual_usd"]), _usd(y["budget_usd"]), _usd(y["variance_usd"]),
                     _usd(o.get("fy_budget_usd", "")), _usd(o.get("fy_outlook_usd", ""))])
    lines += _table(["USD", "Month actual", "Month budget", "Variance", "%", "YTD actual", "YTD budget",
                     "YTD variance", f"FY{year} budget", f"FY{year} outlook"], rows)
    lines += ["Prior-year figures are not available for this entity set, so that column of the template is omitted.", "",
              part("Financial performance"), "",
              f"### What moved EBITDA against budget, {a.period_name}", ""]
    ytd_walk = {r["step"]: r for r in walk(a.ytd)}
    lines += _table(["Step", "Month", "Year to date"],
                    [[r["label"], _usd(r["effect_on_ebitda_usd"]), _usd(ytd_walk[r["step"]]["effect_on_ebitda_usd"])]
                     for r in walk(a.month)])
    lines += ["A positive figure raised EBITDA against budget. The steps add up to actual EBITDA exactly; "
              "the method is in `docs/METHOD.md`.", "", "### Revenue by client, month", ""]
    lines += _table(["Client", "Service", "Budget hours", "Actual hours", "Budget", "Actual", "Variance",
                     "from hours", "from rates", "from exchange rate"],
                    [[r["client"], r["service_type"], r["budget_hours"], r["actual_hours"], _usd(r["budget_usd"]),
                      _usd(r["actual_usd"]), _usd(r["variance_usd"]), _usd(r["of_which_hours_usd"]),
                      _usd(r["of_which_rate_usd"]), _usd(r["of_which_fx_usd"])] for r in a.clients_month],
                    text=(0, 1))
    lines += ["### Outlook", "", part("Outlook"), ""]
    lines += _table(["USD", "Actual to date", "Forecast to go", "Budget to go", f"FY{year} outlook",
                     f"FY{year} budget", "Outlook less budget"],
                    [[r["line"], _usd(r["ytd_actual_usd"]), _usd(r["forecast_to_go_usd"]),
                      _usd(r["budget_to_go_usd"]), _usd(r["fy_outlook_usd"]), _usd(r["fy_budget_usd"]),
                      _usd(r["outlook_vs_budget_usd"])] for r in a.outlook])
    lines += ["Cash, liquidity and covenant headroom: not in the scope of this run. No balance sheet or cash data was supplied.", "",
              "## 4. KPI scorecard", ""]

    def kpi(name, actual, plan, gap, basis="Budget"):
        return [name, f[actual].show(), f[plan].show(), f[gap].show() if gap else "",
                f[gap].effect if gap else "", basis, " ".join(f[k].id for k in (actual, plan, gap) if k)]
    scorecard = [
        kpi("EBITDA margin, month", "m.ebitda_pct.actual", "m.ebitda_pct.budget", "m.ebitda_pct.var"),
        kpi("EBITDA margin, year to date", "ytd.ebitda_pct.actual", "ytd.ebitda_pct.budget", "ytd.ebitda_pct.var"),
        kpi("EBITDA margin, full-year outlook", "fy.ebitda_pct.outlook", "fy.ebitda_pct.target", "", "Target"),
        kpi("Gross margin, month", "m.gm_pct.actual", "m.gm_pct.budget", "m.gm_pct.var"),
        kpi("Gross margin, year to date", "ytd.gm_pct.actual", "ytd.gm_pct.budget", "ytd.gm_pct.var"),
        kpi("Billable hours, month", "m.hours.actual", "m.hours.budget", "m.hours.var"),
        kpi("Billable hours, year to date", "ytd.hours.actual", "ytd.hours.budget", "ytd.hours.var"),
        kpi("Average billing rate (USD), month", "m.rate.actual", "m.rate.budget", ""),
        kpi("EUR to USD rate", "m.fx.actual", "m.fx.budget", ""),
    ]
    for name in sorted(n for n in f if n.startswith("m.efficiency.")):
        scorecard.append([f"Delivery hours per billable hour, {name.rsplit('.', 1)[1].upper()}", f[name].show(),
                          "1.00", "", "", "Budget", f[name].id])
    lines += _table(["KPI", "Actual", "Budget or target", "Gap", "Assessment", "Against", "Evidence"], scorecard,
                    text=(0, 4, 5, 6))
    lines += ["No strategy map or KPI dictionary was supplied. These are the measures the ledger supports; "
              "they are not linked to board objectives.", "",
              "## 5. Strategic initiatives", "",
              "Not provided for this run. No initiative register was supplied, so none is shown.", "",
              "## 6. Risks and controls", "", part("Risks and controls"), ""]
    lines += _table(["Release control", "Result", "Evidence"],
                    [[c["control"], c["status"], c["evidence"]] for c in result.controls], text=(0, 1, 2))
    open_items = [e for e in result.exceptions]
    if open_items:
        lines += _table(["Open item", "Severity", "Code", "Where", "What", "Owner"],
                        [[e.exception_id, e.severity, e.code, e.business_key or e.source_id, e.reason, e.owner]
                         for e in open_items], text=(0, 1, 2, 3, 4, 5))
    lines += ["Risks shown are those identified in this run. They are not reconciled to a corporate risk register, "
              "because none was supplied.", "",
              "## 7. Decisions required", "", part("Decisions required"), "",
              "## 8. Prior board resolutions and actions", "",
              "None supplied. No minutes or action log were part of this run.", "",
              "## 9. Evidence, assumptions and limitations", "",
              "Every figure in the commentary is rendered from the fact list. The facts used are:", ""]
    lines += _table(["Id", "Fact", "Exact value", "Source"],
                    [[x.id, x.label, x.exact(), f"`{x.source}`"] for x in cm.used(text, book)], text=(0, 1, 3))
    notes, _missing = cited_notes(text, result.inputs.notes)
    if notes:
        lines += ["Causes are stated only where the business supplied a note. The notes cited are:", ""]
        lines += _table(["Note", "Given by", "Subject", "Note as received", "Status"],
                        [[n["note_id"], n["given_by"], n["subject"], n["note"], n["status"]] for n in notes],
                        text=(0, 1, 2, 3, 4))
    lines += ["Limitations:", "",
              "- All data is synthetic. The company, clients, vendors and amounts are invented.",
              "- Unaudited management accounts to EBITDA. No balance sheet, cash flow, tax or covenants.",
              "- The outlook is a run-rate calculation. It knows nothing that is not yet in the ledger.",
              f"- The commentary was drafted by {author} from the fact list and the business notes. "
              "Checks confirm the figures and what each sentence says about them. They do not confirm the stated causes.",
              "- The controls test what was delivered. A document that is wrong but plausible, or dated into the "
              "wrong month, can pass them; see `RESULTS.md`.", "",
              "## 10. Review and approval", ""]
    lines += _table(["Step", "Status", "Evidence"], [
        ["Automated checks", "Completed", f"{f['run.controls_pass'].show()} release controls passed, "
         f"{f['run.controls_fail'].show()} failed; commentary passed its checks"],
        ["Preparer check", "Not performed", ""],
        ["Controller review", "Not performed", ""],
        ["CFO sign-off", "Not performed", ""],
        ["Board Secretary acceptance", "Not performed", ""]], text=(0, 1, 2))
    lines += ["## Appendix: statement by entity, month", ""]
    lines += _table(["USD", "HBS-US", "HBS-AN", "HBS-EU", "Before eliminations", "Eliminations", "Consolidated"],
                    [[r["line"], _usd(r["HBS-US"]), _usd(r["HBS-AN"]), _usd(r["HBS-EU"]), _usd(r["pre_elimination"]),
                      _usd(r["eliminations"]), _usd(r["consolidated"])] for r in result.consolidation.statement])
    return "\n".join(lines).rstrip() + "\n"


def check_commentary(text: str, a: Analysis, notes: list[dict]) -> dict:
    findings = cm.check(text, a.book, notes, tuple(SECTIONS), a.period_name.split()[0])
    _cited, _missing = cited_notes(text, notes)
    references = cm.REFERENCE.findall(text)
    return {"references_to_facts": len(references), "distinct_facts_used": len(cm.used(text, a.book)),
            "facts_available": len(a.book.facts),
            "words_in_executive_summary": len(re.findall(r"\{[^}]+\}|[A-Za-z0-9][A-Za-z0-9'\-]*",
                                                         cm.section(text, "Executive summary"))),
            "business_notes_cited": len(_cited), "findings": [x.as_row() for x in findings]}
