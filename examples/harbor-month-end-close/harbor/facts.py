"""The numbers a writer is allowed to use.

Every figure that may appear in commentary is computed here, by code, from the
schedules of the run, and given an id and a name. Commentary refers to a fact
by name and contains no figures of its own, so a number in the pack cannot
differ from the schedule it came from.

A fact also says what it is about (``terms``) and which way it points
(``direction``, ``effect``), so that a sentence which attaches the right number
to the wrong subject, or calls a shortfall a gain, can be rejected.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .variance import STATEMENT_LINES, Bridge, label, walk
from .consolidate import LABELS

ZERO = Decimal(0)
BUDGET = ["budget", "budgeted", "plan", "planned"]
SUBJECT = {
    "REV_ADV": [["advisory"]], "REV_ANL": [["analytics"]], "REV": [["revenue"]],
    "DC": [["delivery"]], "GM": [["gross margin", "gross profit"]],
    "OPEX_SALES": [["sales"]], "OPEX_FINANCE": [["finance"]], "OPEX_PEOPLE": [["people"]],
    "OPEX_IT": [["=IT"]], "OPEX_MGMT": [["management"]],
    "OPEX": [["operating expenses", "operating costs", "overheads"]], "EBITDA": [["=EBITDA"]],
}
PERIOD_TERMS = {
    "month": [], "run": [],
    "ytd": [["year to date", "year-to-date", "=YTD"]],
    "fy": [["full year", "full-year", "outlook"]],
    "q4": [["fourth quarter", "=Q4", "remaining months", "last three months", "October to December"]],
}


@dataclass
class Fact:
    id: str
    name: str
    label: str
    value: Decimal
    unit: str                 # usd | pct | points | hours | rate | ratio | fx | count
    period: str               # month | ytd | fy | q4 | run
    direction: str = ""       # up | down | flat, for variances and effects
    effect: str = ""          # favourable | unfavourable | on budget
    terms: list = field(default_factory=list)
    source: str = ""

    @property
    def role(self) -> list[str]:
        """Words one of which must sit next to the figure: a budget figure next to "budget"."""
        if self.name.endswith(".budget"):
            return BUDGET
        return ["target"] if self.name.endswith(".target") else []

    def show(self, absolute: bool = False, bare: bool = False) -> str:
        """The figure as prose shows it. ``bare`` drops the unit word ("148", not "148 hours")."""
        value = abs(self.value) if absolute else self.value
        sign = "-" if value < 0 else ""
        value = abs(value)
        if self.unit == "usd":
            return f"{sign}${value.quantize(Decimal(1), ROUND_HALF_UP):,}"
        if self.unit == "pct":
            return f"{sign}{value:.1f}%"
        if self.unit == "points":
            return f"{sign}{value:.1f}" + ("" if bare else " points")
        if self.unit == "hours":
            whole = value.quantize(Decimal(1), ROUND_HALF_UP)
            return f"{sign}{whole:,}" + ("" if bare else f" hour{'' if whole == 1 else 's'}")
        if self.unit == "rate":
            return f"{sign}${value:,.2f}"
        if self.unit == "ratio":
            return f"{sign}{value:.2f}"
        if self.unit == "fx":
            return f"{sign}{value:.4f}"
        return f"{sign}{value.quantize(Decimal(1), ROUND_HALF_UP):,}"

    def exact(self) -> str:
        places = {"usd": "0.01", "pct": "0.01", "points": "0.01", "hours": "1", "rate": "0.01",
                  "ratio": "0.0001", "fx": "0.0001", "count": "1"}[self.unit]
        return str(self.value.quantize(Decimal(places), ROUND_HALF_UP))

    def as_row(self) -> dict:
        return {"id": self.id, "name": self.name, "label": self.label, "value": self.exact(),
                "unit": self.unit, "shown_as": self.show(), "period": self.period,
                "direction": self.direction, "effect": self.effect,
                "must_mention": [[t.lstrip("=") for t in group] for group in self.terms],
                "source": self.source}


class FactBook:
    def __init__(self):
        self.facts: list[Fact] = []
        self.by_name: dict[str, Fact] = {}

    def add(self, name, text, value, unit, period, source, terms=(), signed=False, effect=None) -> Fact:
        direction = ""
        if signed:
            direction = "up" if value > 0 else ("down" if value < 0 else "flat")
        fact = Fact(f"F{len(self.facts) + 1:03d}", name, text, Decimal(value), unit, period, direction,
                    effect or "", list(terms) + PERIOD_TERMS[period], source)
        if name in self.by_name:
            raise ValueError(f"duplicate fact {name}")
        self.facts.append(fact)
        self.by_name[name] = fact
        return fact


def _ratio(a: Decimal, b: Decimal) -> Decimal:
    return a / b * 100 if b else ZERO


def _good_when_positive(value) -> str:
    return "favourable" if value > 0 else ("unfavourable" if value < 0 else "on budget")


def _statement(book: FactBook, prefix: str, period: str, when: str, bridge: Bridge, source: str) -> None:
    for line in STATEMENT_LINES:
        key, name = f"{prefix}.{line.lower()}", LABELS[line]
        actual, plan = bridge.actual[line], bridge.budget[line]
        variance = (actual.quantize(Decimal("0.01"), ROUND_HALF_UP)
                    - plan.quantize(Decimal("0.01"), ROUND_HALF_UP))
        where = f"{source}#{line}"
        book.add(f"{key}.actual", f"{name}, actual, {when}", actual, "usd", period, where, SUBJECT[line])
        book.add(f"{key}.budget", f"{name}, budget, {when}", plan, "usd", period, where,
                 SUBJECT[line] + [BUDGET])
        book.add(f"{key}.var", f"{name}, actual less budget, {when}", variance, "usd", period, where,
                 SUBJECT[line] + [BUDGET], signed=True, effect=label(line, variance))
        book.add(f"{key}.var_pct", f"{name}, variance as a share of budget, {when}",
                 _ratio(variance, abs(plan)), "pct", period, where, SUBJECT[line] + [BUDGET],
                 signed=True, effect=label(line, variance))
    for line, name in (("GM", "Gross margin"), ("EBITDA", "EBITDA margin")):
        actual = _ratio(bridge.actual[line], bridge.actual["REV"])
        plan = _ratio(bridge.budget[line], bridge.budget["REV"])
        key = f"{prefix}.{line.lower()}_pct"
        terms = SUBJECT[line] + ([["margin"]] if line == "EBITDA" else [])
        book.add(f"{key}.actual", f"{name} as a share of revenue, actual, {when}", actual, "pct", period,
                 f"{source}#{line}/REV", terms)
        book.add(f"{key}.budget", f"{name} as a share of revenue, budget, {when}", plan, "pct", period,
                 f"{source}#{line}/REV", terms + [BUDGET])
        book.add(f"{key}.var", f"{name} as a share of revenue, actual less budget, {when}", actual - plan,
                 "points", period, f"{source}#{line}/REV", terms + [BUDGET], signed=True,
                 effect=label(line, actual - plan))


def _bridge(book: FactBook, prefix: str, period: str, when: str, bridge: Bridge, source: str) -> None:
    terms = {
        "rev_volume": [["hours", "volume"]], "rev_mix": [["mix"]],
        "rev_price": [["rate", "rates", "price", "prices", "pricing"]],
        "del_volume": [["delivery"], ["hours", "volume"]],
        "del_efficiency": [["delivery"], ["hours", "efficiency", "overrun"]],
        "del_rate": [["delivery"], ["rate", "rates", "per hour", "supplier"]],
        "fx": [["exchange rate", "exchange rates", "currency", "euro"]],
        "ic_residual": [["intercompany"]],
    }
    for row in walk(bridge):
        step = row["step"]
        if step in ("budget", "actual", "rounding"):
            continue
        name = step.replace("spend|OPEX_", "spend_").replace("rev_", "").lower()
        subject = terms.get(step) or SUBJECT[step.split("|")[1]]
        value = row["effect_on_ebitda_usd"]
        book.add(f"{prefix}.bridge.{name}", f"Effect on EBITDA against budget, {when}: {row['label']}",
                 value, "usd", period, f"{source}#{step}", subject, signed=True,
                 effect=_good_when_positive(value))


def build_facts(period_name: str, month: Bridge, ytd: Bridge, clients_month: list[dict],
                clients_ytd: list[dict], outlook_rows: list[dict], forecast_rows: list[dict],
                budget_by_month: dict, rates: dict, large_documents: list[dict], run: dict,
                target_margin: Decimal) -> FactBook:
    book = FactBook()
    _statement(book, "m", "month", period_name, month, "variance/budget_vs_actual_month.csv")
    _bridge(book, "m", "month", period_name, month, "variance/ebitda_bridge_month.csv")
    _statement(book, "ytd", "ytd", "year to date", ytd, "variance/budget_vs_actual_ytd.csv")
    _bridge(book, "ytd", "ytd", "year to date", ytd, "variance/ebitda_bridge_ytd.csv")

    hours = [["hours"]]
    for prefix, period, when, b in (("m", "month", period_name, month), ("ytd", "ytd", "year to date", ytd)):
        actual, plan = b.hours["actual_billable"], b.hours["budget_billable"]
        src = f"variance/revenue_by_client_{'month' if prefix == 'm' else 'ytd'}.csv"
        book.add(f"{prefix}.hours.actual", f"Billable hours, actual, {when}", actual, "hours", period, src, hours)
        book.add(f"{prefix}.hours.budget", f"Billable hours, budget, {when}", plan, "hours", period, src,
                 hours + [BUDGET])
        book.add(f"{prefix}.hours.var", f"Billable hours, actual less budget, {when}", actual - plan,
                 "hours", period, src, hours + [BUDGET], signed=True,
                 effect=_good_when_positive(actual - plan))
        rate = [["rate", "rates"]]
        book.add(f"{prefix}.rate.actual", f"Average billing rate in USD, actual, {when}",
                 b.actual["REV"] / actual if actual else ZERO, "rate", period, src, rate)
        book.add(f"{prefix}.rate.budget", f"Average billing rate in USD, budget, {when}",
                 b.budget["REV"] / plan if plan else ZERO, "rate", period, src, rate + [BUDGET])
        for entity in sorted(k.split("|")[1] for k in b.hours if k.startswith("delivery_actual|")):
            used, sold = b.hours[f"delivery_actual|{entity}"], b.hours[f"billable_actual|{entity}"]
            book.add(f"{prefix}.efficiency.{entity.lower()}",
                     f"Delivery hours used per billable hour, {entity}, {when} (budget: 1.00)",
                     used / sold if sold else ZERO, "ratio", period, "05_Combined_Data.csv",
                     [["delivery"], ["hours"], [f"={entity}"]])

    book.add("m.fx.actual", f"Average EUR to USD rate applied, {period_name}", rates["actual"], "fx", "month",
             "04_FX_Rates.csv", [["rate", "exchange"]])
    book.add("m.fx.budget", "EUR to USD rate in the budget", rates["budget"], "fx", "month",
             "data/fx_rates.csv#FX-EURUSD-2027-BUD", [["rate", "exchange"], BUDGET])

    for prefix, period, when, table in (("m", "month", period_name, clients_month),
                                        ("ytd", "ytd", "year to date", clients_ytd)):
        by_client: dict = {}
        for row in table:
            agg = by_client.setdefault(row["client_id"], {"name": row["client"], "a": ZERO, "b": ZERO,
                                                          "ha": ZERO, "hb": ZERO, "p": ZERO})
            agg["a"] += row["actual_usd"]
            agg["b"] += row["budget_usd"]
            agg["ha"] += row["actual_hours"]
            agg["hb"] += row["budget_hours"]
            agg["p"] += row["of_which_rate_usd"]
        src = f"variance/revenue_by_client_{'month' if prefix == 'm' else 'ytd'}.csv"
        for client, agg in sorted(by_client.items()):
            who = [[agg["name"].rsplit(" ", 2)[0]]]            # "Client 01"
            key = f"{prefix}.client.{client.lower()}"
            book.add(f"{key}.actual", f"Revenue from {agg['name']}, actual, {when}", agg["a"], "usd", period,
                     f"{src}#{client}", who + [["revenue"]])
            book.add(f"{key}.var", f"Revenue from {agg['name']}, actual less budget, {when}",
                     agg["a"] - agg["b"], "usd", period, f"{src}#{client}", who + [["revenue"], BUDGET],
                     signed=True, effect=_good_when_positive(agg["a"] - agg["b"]))
            book.add(f"{key}.hours_var", f"Billable hours for {agg['name']}, actual less budget, {when}",
                     agg["ha"] - agg["hb"], "hours", period, f"{src}#{client}", who + [["hours"], BUDGET],
                     signed=True, effect=_good_when_positive(agg["ha"] - agg["hb"]))
            book.add(f"{key}.rate_effect", f"Revenue effect of billing rates for {agg['name']}, {when}",
                     agg["p"], "usd", period, f"{src}#{client}",
                     who + [["rate", "rates", "price", "discount", "uplift"]], signed=True,
                     effect=_good_when_positive(agg["p"]))

    for n, doc in enumerate(large_documents, start=1):
        book.add(f"m.document.{n}", f"Single document: {doc['description']}, {doc['counterparty']} "
                 f"({doc['entity_id']}, {doc['department']}, {doc['doc_no']})", doc["amount_usd"], "usd",
                 "month", f"05_Combined_Data.csv#{doc['record_id']}",
                 [[doc["counterparty"], doc["description"].lower()]])

    by_id = {r["line_id"]: r for r in outlook_rows}
    ahead = sorted({r["period"] for r in forecast_rows})
    for line in ("REV", "DC", "GM", "OPEX", "EBITDA"):
        row, key = by_id[line], f"fy.{line.lower()}"
        src = f"forecast/outlook.csv#{line}"
        book.add(f"{key}.outlook", f"{LABELS[line]}, full-year outlook (actual to date plus run-rate forecast)",
                 row["fy_outlook_usd"], "usd", "fy", src, SUBJECT[line])
        book.add(f"{key}.budget", f"{LABELS[line]}, full-year budget", row["fy_budget_usd"], "usd", "fy", src,
                 SUBJECT[line] + [BUDGET])
        book.add(f"{key}.var", f"{LABELS[line]}, full-year outlook less budget", row["outlook_vs_budget_usd"],
                 "usd", "fy", src, SUBJECT[line] + [BUDGET], signed=True,
                 effect=label(line, row["outlook_vs_budget_usd"]))
        to_go, plan = row["forecast_to_go_usd"], row["budget_to_go_usd"]
        book.add(f"q4.{line.lower()}.forecast", f"{LABELS[line]}, run-rate forecast for {ahead[0]} to {ahead[-1]}",
                 to_go, "usd", "q4", src, SUBJECT[line])
        book.add(f"q4.{line.lower()}.budget", f"{LABELS[line]}, budget for {ahead[0]} to {ahead[-1]}",
                 plan, "usd", "q4", src, SUBJECT[line] + [BUDGET])
        book.add(f"q4.{line.lower()}.var", f"{LABELS[line]}, forecast less budget for {ahead[0]} to {ahead[-1]}",
                 to_go - plan, "usd", "q4", src, SUBJECT[line] + [BUDGET], signed=True,
                 effect=label(line, to_go - plan))
    margin = [["=EBITDA"], ["margin"]]
    revenue, ebitda = by_id["REV"], by_id["EBITDA"]
    book.add("fy.ebitda_pct.outlook", "EBITDA margin, full-year outlook",
             _ratio(ebitda["fy_outlook_usd"], revenue["fy_outlook_usd"]), "pct", "fy",
             "forecast/outlook.csv#EBITDA/REV", margin)
    book.add("fy.ebitda_pct.budget", "EBITDA margin, full-year budget",
             _ratio(ebitda["fy_budget_usd"], revenue["fy_budget_usd"]), "pct", "fy",
             "forecast/outlook.csv#EBITDA/REV", margin + [BUDGET])
    book.add("fy.ebitda_pct.target", "EBITDA margin target set by management", target_margin * 100, "pct",
             "fy", "config/engagement.json#target_ebitda_margin", margin + [["target"]])
    gap = by_id["GAP"]["fy_outlook_usd"]
    book.add("fy.gap_to_target", "Full-year outlook EBITDA less the EBITDA the margin target requires", gap,
             "usd", "fy", "forecast/outlook.csv#GAP", [["=EBITDA"], ["target"]], signed=True,
             effect=_good_when_positive(gap))

    for name, text in (("files", "Source files read"), ("rows_read", "Source rows read"),
                       ("rows_accepted", "Source rows accepted into the ledger"),
                       ("rows_rejected", "Source rows rejected and listed"),
                       ("exceptions", "Items on the exception log"),
                       ("review_items", "Exception items left for review"),
                       ("controls_pass", "Release controls passed"),
                       ("controls_fail", "Release controls failed"),
                       ("controls_na", "Release controls not applicable to this scope")):
        book.add(f"run.{name}", text, run[name], "count", "run", "release_controls.csv / 10_Exceptions.csv",
                 [["file", "files", "row", "rows", "item", "items", "control", "controls", "check", "checks"]])
    return book
