"""Extended checks: five analytic tests that no playbook in this repository specifies.

The playbook controls prove that every delivered row was read, mapped and
added up correctly. They cannot see a row that is wrong but well formed, or a
row that never arrived. These checks compare the month with its own history
and with approved reference data. Each one raises an item for a person to
review. None of them changes a number.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from statistics import median

from .consolidate import find_rate, previous_period
from .ingest import Inputs
from .model import REVENUE_LINES, ExceptionItem, LedgerRecord, issue


def shown(record: LedgerRecord) -> Decimal:
    amount = record.functional_amount
    return -amount if record.report_line in REVENUE_LINES else amount


def pattern_key(record: LedgerRecord) -> tuple:
    """What makes two documents 'the same kind of thing' from month to month."""
    if record.report_line == "revenue":
        return (record.entity_id, record.client_id, record.service_type)
    if record.counterparty_entity_id:
        return (record.entity_id, record.group_account, record.counterparty_entity_id)
    return (record.entity_id, record.local_account, record.counterparty)


def extended_checks(inputs: Inputs, accepted: list[LedgerRecord]) -> list[ExceptionItem]:
    engagement = inputs.engagement
    settings = engagement["extended_checks"]
    period = engagement["run"]["reporting_period"]
    out: list[ExceptionItem] = []

    def raise_for(record, code, reason, raw):
        out.append(issue(code, "X", record.source_id, reason, row=record.source_row,
                         key=f"{record.entity_id}|{record.doc_no}", field="amount", raw=str(raw)))

    # X1. Quantity times unit price gives the amount.
    tolerance = Decimal(engagement["tolerances"]["line_arithmetic"])
    for r in accepted:
        if r.quantity is not None and r.unit_price is not None:
            expected = r.quantity * r.unit_price
            if abs(expected - shown(r)) > tolerance:
                raise_for(r, "LINE_ARITHMETIC",
                          f"{r.quantity} x {r.unit_price} = {expected}, but the amount is {shown(r)}", shown(r))

    # X2. An amount far from the history of the same kind of document.
    ratio = Decimal(settings["outlier_ratio"])
    history: dict = defaultdict(list)
    by_account: dict = defaultdict(list)
    for r in inputs.closed:
        if r.doc_type != "CN":
            history[pattern_key(r)].append(shown(r))
            by_account[(r.entity_id, r.local_account or r.group_account)].append(abs(shown(r)))
    for r in accepted:
        if r.doc_type == "CN":
            continue
        amount, past = shown(r), history.get(pattern_key(r), [])
        if len(past) >= int(settings["outlier_min_documents"]):
            typical = Decimal(str(median(abs(x) for x in past)))
            if amount < 0 and all(x > 0 for x in past):
                raise_for(r, "OUTLIER_AMOUNT", "Amount is negative; every earlier document of this kind is positive", amount)
            elif typical and not (typical / ratio <= abs(amount) <= typical * ratio):
                raise_for(r, "OUTLIER_AMOUNT",
                          f"Amount is {abs(amount) / typical:.1f} times the typical {typical:.2f} for this kind of document", amount)
        else:
            peers = by_account.get((r.entity_id, r.local_account or r.group_account), [])
            if len(peers) >= int(settings["account_min_documents"]) and abs(amount) > max(peers) * ratio:
                raise_for(r, "OUTLIER_AMOUNT",
                          f"Amount is more than {ratio} times the largest document ever booked on this account ({max(peers):.2f})", amount)

    # X3. A document that arrives every month, and did not.
    months, cursor = [], period
    for _ in range(int(settings["recurring_months"])):
        cursor = previous_period(cursor)
        months.append(cursor)
    counts: dict = defaultdict(lambda: defaultdict(int))
    typical_amount: dict = defaultdict(list)
    for r in inputs.closed:
        if r.fiscal_period in months:
            counts[pattern_key(r)][r.fiscal_period] += 1
            typical_amount[pattern_key(r)].append(abs(shown(r)))
    now: dict = defaultdict(int)
    for r in accepted:
        now[pattern_key(r)] += 1
    for key, per_month in sorted(counts.items()):
        usual = {per_month.get(m, 0) for m in months}
        if len(usual) == 1 and min(usual) > 0 and now[key] < min(usual):
            amount = Decimal(str(median(typical_amount[key])))
            out.append(issue(
                "RECURRING_MISSING", "X", f"{key[0]} ledger",
                f"{min(usual)} document(s) in each of the last {len(months)} months, typically "
                f"{amount:.2f} each; {now[key]} found this month", key="|".join(key), field="count",
                raw=str(now[key])))

    # X4. Billing rate against the approved rate card.
    limit = Decimal(settings["rate_card_tolerance"])
    card: dict = defaultdict(list)
    for row in inputs.rate_card:
        card[(row["client_id"], row["service_type"])].append((row["effective_from"], Decimal(row["rate"])))
    for r in accepted:
        if r.report_line == "revenue" and r.unit_price is not None:
            rates = [rate for start, rate in sorted(card.get((r.client_id, r.service_type), [])) if start <= period]
            if not rates:
                raise_for(r, "RATE_CARD_DEVIATION", "No approved rate for this client and service", r.unit_price)
            elif abs(r.unit_price / rates[-1] - 1) > limit:
                raise_for(r, "RATE_CARD_DEVIATION",
                          f"Billed at {r.unit_price}; the rate card says {rates[-1]} "
                          f"({(r.unit_price / rates[-1] - 1) * 100:+.1f}%)", r.unit_price)

    # X5. This month's exchange rate against last month's.
    group_currency = engagement["run"]["group_currency"]
    move_limit = Decimal(settings["fx_move_limit"])
    for currency in sorted({e["functional_currency"] for e in engagement["entities"].values()} - {group_currency}):
        current = find_rate(inputs.fx, currency, group_currency, period)
        before = find_rate(inputs.fx, currency, group_currency, previous_period(period))
        try:
            now_rate, old_rate = Decimal(current["rate"]), Decimal(before["rate"])
        except Exception:
            continue                                # a missing rate is the playbook control's job
        if now_rate == old_rate:
            out.append(issue("FX_RATE_STALE", "X", "fx_rates.csv",
                             f"Rate {now_rate} is identical to the previous month's", key=current["rate_id"],
                             field="rate", raw=str(now_rate)))
        elif old_rate and abs(now_rate / old_rate - 1) > move_limit:
            out.append(issue("FX_RATE_IMPLAUSIBLE", "X", "fx_rates.csv",
                             f"Rate {now_rate} is {(now_rate / old_rate - 1) * 100:+.1f}% from the previous "
                             f"month's {old_rate}", key=current["rate_id"], field="rate", raw=str(now_rate)))
    return out
