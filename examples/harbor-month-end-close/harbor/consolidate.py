"""Management consolidation: translate, match intercompany, eliminate, prove.

Follows ``Version_2/Consolidation_group_finance_Skill.md`` in its management
consolidation mode. The scope is the income statement down to EBITDA. There is
no balance sheet, so the ownership, translation reserve and cash flow steps of
the playbook are marked not applicable instead of being improvised.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .ingest import Inputs
from .model import REVENUE_LINES, ExceptionItem, LedgerRecord, issue, money

ZERO = Decimal(0)

# line id, label, group accounts, kind (income adds to EBITDA, cost subtracts)
LINES = [
    ("REV_ADV", "Revenue: Advisory", ["4000"], "income"),
    ("REV_ANL", "Revenue: Analytics", ["4010"], "income"),
    ("DC", "Delivery cost", ["5000"], "cost"),
    ("OPEX_SALES", "Sales", ["6100"], "cost"),
    ("OPEX_FINANCE", "Finance", ["6200"], "cost"),
    ("OPEX_PEOPLE", "People", ["6300"], "cost"),
    ("OPEX_IT", "IT", ["6400"], "cost"),
    ("OPEX_MGMT", "Management", ["6500"], "cost"),
    ("IC_INC", "Intercompany fee income", ["4900"], "income"),
    ("IC_EXP", "Intercompany fee expense", ["6900"], "cost"),
]
SUBTOTALS = {
    "REV": ("Revenue", ["REV_ADV", "REV_ANL"], []),
    "GM": ("Gross margin", ["REV_ADV", "REV_ANL"], ["DC"]),
    "OPEX": ("Operating expenses", ["OPEX_SALES", "OPEX_FINANCE", "OPEX_PEOPLE", "OPEX_IT", "OPEX_MGMT"], []),
    "EBITDA": ("EBITDA", ["REV_ADV", "REV_ANL", "IC_INC"],
               ["DC", "OPEX_SALES", "OPEX_FINANCE", "OPEX_PEOPLE", "OPEX_IT", "OPEX_MGMT", "IC_EXP"]),
}
ORDER = ["REV_ADV", "REV_ANL", "REV", "DC", "GM", "OPEX_SALES", "OPEX_FINANCE", "OPEX_PEOPLE",
         "OPEX_IT", "OPEX_MGMT", "OPEX", "IC_INC", "IC_EXP", "EBITDA"]
LABELS = {**{i: label for i, label, _a, _k in LINES}, **{k: v[0] for k, v in SUBTOTALS.items()}}
ACCOUNT_LINE = {account: line for line, _label, accounts, _kind in LINES for account in accounts}


def by_line(cells: dict) -> dict:
    """Roll (entity, group account) amounts up to statement lines, with subtotals."""
    out: dict = defaultdict(lambda: ZERO)
    for (entity, account), amount in cells.items():
        out[(entity, ACCOUNT_LINE[account])] += amount
    for entity in {e for e, _ in cells}:
        for key, (_label, plus, minus) in SUBTOTALS.items():
            out[(entity, key)] = (sum((out[(entity, k)] for k in plus), ZERO)
                                  - sum((out[(entity, k)] for k in minus), ZERO))
    return out


def display_cells(records: list[LedgerRecord], group: bool = True) -> dict:
    """(entity, group account) -> amount as reports show it: income and cost both positive."""
    out: dict = defaultdict(lambda: ZERO)
    for r in records:
        amount = r.group_amount if group else r.functional_amount
        if amount is not None:
            out[(r.entity_id, r.group_account)] += -amount if r.report_line in REVENUE_LINES else amount
    return out


@dataclass
class Consolidation:
    ledger: list[LedgerRecord] = field(default_factory=list)
    fx_used: list[dict] = field(default_factory=list)
    ic_matching: list[dict] = field(default_factory=list)
    eliminations: list[dict] = field(default_factory=list)
    statement: list[dict] = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    exceptions: list[ExceptionItem] = field(default_factory=list)
    untranslated: list[str] = field(default_factory=list)


def find_rate(fx: list[dict], source: str, target: str, period: str, kind: str = "average") -> dict | None:
    for row in fx:
        if (row["from_currency"], row["to_currency"], row["period"], row["rate_type"]) == \
                (source, target, period, kind):
            return row
    return None


def previous_period(period: str) -> str:
    year, month = (int(x) for x in period.split("-"))
    return f"{year - 1}-12" if month == 1 else f"{year}-{month - 1:02d}"


def approved_rate(inputs: Inputs, currency: str, period: str, controls_on: bool = True):
    """The approved average rate into group currency, or the reason there is none."""
    engagement = inputs.engagement
    group_currency = engagement["run"]["group_currency"]
    if currency == group_currency:
        return Decimal(1), "USD-PAR", ""
    row = find_rate(inputs.fx, currency, group_currency, period)
    if row is None:
        return None, "", f"No average {currency} to {group_currency} rate for {period}"
    try:
        rate = Decimal(row["rate"])
    except Exception:
        return None, row["rate_id"], f"Rate {row['rate']!r} cannot be read"
    if not controls_on:
        return rate, row["rate_id"], ""
    if row["approval_status"] != "approved":
        return None, row["rate_id"], "Rate is not approved"
    if row["quote_direction"] != engagement["fx_policy"]["quote_direction"]:
        return None, row["rate_id"], (f"Rate is quoted as {row['quote_direction']!r}; the policy "
                                      f"expects {engagement['fx_policy']['quote_direction']!r}")
    if rate <= 0 or rate == 1:
        return None, row["rate_id"], "A rate of 1 or below zero is not valid between two currencies"
    return rate, row["rate_id"], ""


def consolidate(inputs: Inputs, accepted: list[LedgerRecord]) -> Consolidation:
    engagement = inputs.engagement
    period = engagement["run"]["reporting_period"]
    controls_on = engagement.get("controls", "playbook") != "none"
    tolerance = Decimal(engagement["tolerances"]["intercompany"])
    materiality = Decimal(engagement["materiality"]["month_usd"])
    entities = list(engagement["entities"])
    out = Consolidation()

    # Step 6: translate each entity at the approved average rate.
    rates = {}
    for entity, spec in engagement["entities"].items():
        currency = spec["functional_currency"]
        rate, rate_id, problem = approved_rate(inputs, currency, period, controls_on)
        rates[entity] = (rate, rate_id)
        if problem:
            out.untranslated.append(entity)
            if controls_on:
                out.exceptions.append(issue("FX_RATE_INVALID", "C17", "fx_rates.csv", problem,
                                            key=rate_id or f"{currency}|{period}", field="rate"))
        out.fx_used.append({"entity_id": entity, "functional_currency": currency,
                            "group_currency": engagement["run"]["group_currency"],
                            "period": period, "rate_type": "average", "rate_id": rate_id,
                            "rate": "" if rate is None else str(rate),
                            "quote_direction": engagement["fx_policy"]["quote_direction"],
                            "status": problem or "approved rate applied"})
    for r in accepted:
        rate, rate_id = rates[r.entity_id]
        r.fx_rate_id = rate_id
        r.group_amount = None if rate is None else money(r.functional_amount * rate)
        out.ledger.append(r)

    cells = display_cells(out.ledger)
    lines = by_line(cells)

    # Step 7: match intercompany activity, both sides visible.
    pairs: dict = defaultdict(lambda: {"seller": ZERO, "buyer": ZERO, "buyer_functional": ZERO,
                                       "seller_docs": [], "buyer_docs": []})
    for r in out.ledger:
        if r.group_amount is None:
            continue
        if r.report_line == "ic_revenue":
            pair = pairs[(r.entity_id, r.counterparty_entity_id)]
            pair["seller"] += -r.group_amount
            pair["seller_docs"].append(r.doc_no)
        elif r.report_line == "ic_expense":
            pair = pairs[(r.counterparty_entity_id, r.entity_id)]
            pair["buyer"] += r.group_amount
            pair["buyer_functional"] += r.functional_amount
            pair["buyer_docs"].append(r.doc_no)
    eliminated = {"IC_INC": ZERO, "IC_EXP": ZERO}
    for (seller, buyer), pair in sorted(pairs.items()):
        difference = pair["seller"] - pair["buyer"]
        if abs(difference) <= tolerance:
            verdict = "matched"
        elif not pair["seller_docs"] or not pair["buyer_docs"]:
            verdict = "missing_entry"
        else:
            verdict = "unsupported"
            currency = engagement["entities"][buyer]["functional_currency"]
            for kind, when in (("closing", period), ("average", previous_period(period))):
                other = find_rate(inputs.fx, currency, engagement["run"]["group_currency"], when, kind)
                if other and abs(pair["seller"] - money(pair["buyer_functional"] * Decimal(other["rate"]))) <= tolerance:
                    verdict = "fx"
        matched = max(min(pair["seller"], pair["buyer"]), ZERO)
        eliminated["IC_INC"] += matched
        eliminated["IC_EXP"] += matched
        journal = f"ELIM-{period}-{seller}-{buyer}"
        out.ic_matching.append({
            "seller_entity": seller, "buyer_entity": buyer,
            "seller_documents": " ".join(pair["seller_docs"]),
            "buyer_documents": " ".join(pair["buyer_docs"]), "seller_amount_usd": pair["seller"],
            "buyer_amount_usd": pair["buyer"], "matched_amount_usd": matched,
            "difference_usd": difference, "difference_class": verdict, "tolerance_usd": tolerance,
            "elimination_journal": journal if matched else "",
            "status": "matched" if verdict == "matched" else "open: owner to resolve, no plug posted"})
        if matched:
            out.eliminations += [
                {"journal_id": journal, "line": 1, "entity_id": seller, "group_account": "4900",
                 "debit_usd": matched, "credit_usd": ZERO,
                 "description": f"Eliminate management fee income from {buyer}"},
                {"journal_id": journal, "line": 2, "entity_id": buyer, "group_account": "6900",
                 "debit_usd": ZERO, "credit_usd": matched,
                 "description": f"Eliminate management fee expense to {seller}"}]
        if controls_on and verdict != "matched":
            out.exceptions.append(issue(
                "IC_MISMATCH", "C19", "intercompany",
                f"{seller} shows {pair['seller']} and {buyer} shows {pair['buyer']}: difference "
                f"{difference} ({verdict})", key=f"{seller}>{buyer}", field="amount",
                raw=str(difference), severity="blocking" if abs(difference) >= materiality else "review"))

    # Step 9: the group statement, with the bridge from entities to the consolidated amount.
    for line in ORDER:
        row = {"line_id": line, "line": LABELS[line]}
        for entity in entities:
            row[entity] = lines[(entity, line)]
        row["pre_elimination"] = sum((row[e] for e in entities), ZERO)
        if line in eliminated:
            row["eliminations"] = -eliminated[line]
        elif line == "EBITDA":
            row["eliminations"] = -eliminated["IC_INC"] + eliminated["IC_EXP"]
        else:
            row["eliminations"] = ZERO
        row["consolidated"] = row["pre_elimination"] + row["eliminations"]
        out.statement.append(row)
    out.totals = {row["line_id"]: row["consolidated"] for row in out.statement}
    out.totals["IC_RESIDUAL"] = out.totals["IC_INC"] - out.totals["IC_EXP"]
    out.totals["billable_hours"] = sum((r.quantity or ZERO for r in out.ledger
                                        if r.report_line == "revenue"), ZERO)
    out.totals["delivery_hours"] = sum((r.quantity or ZERO for r in out.ledger
                                        if r.report_line == "direct_cost"), ZERO)
    return out


def bridge_checks(con: Consolidation, entities: list[str]) -> list[str]:
    """Proofs of the arithmetic. An empty list means every one of them ties."""
    problems = []
    for row in con.statement:
        if sum((row[e] for e in entities), ZERO) != row["pre_elimination"]:
            problems.append(f"{row['line_id']}: entities do not add up to the pre-elimination amount")
        if row["pre_elimination"] + row["eliminations"] != row["consolidated"]:
            problems.append(f"{row['line_id']}: bridge to the consolidated amount does not tie")
    debit = sum((j["debit_usd"] for j in con.eliminations), ZERO)
    credit = sum((j["credit_usd"] for j in con.eliminations), ZERO)
    if debit != credit:
        problems.append("Elimination journals do not balance")
    # A second route to EBITDA: the signed total of every translated ledger line.
    signed = sum((r.group_amount for r in con.ledger if r.group_amount is not None), ZERO)
    if con.totals and -signed != con.totals["EBITDA"]:
        problems.append("EBITDA does not equal the signed total of the translated ledger")
    return problems
