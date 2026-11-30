"""Shared data shapes: the aligned ledger record and the exception record."""
from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, fields
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CENT = Decimal("0.01")
REVENUE_LINES = ("revenue", "ic_revenue")
COST_LINES = ("direct_cost", "opex", "ic_expense")


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class LedgerRecord:
    """One aligned document line.

    ``functional_amount`` follows the consolidation playbook's internal
    convention: debit positive, credit negative. Revenue is therefore
    negative here. Reports flip it with :func:`display`.
    """
    record_id: str
    fiscal_period: str
    entity_id: str
    report_line: str            # revenue | direct_cost | opex | ic_revenue | ic_expense
    group_account: str
    local_account: str
    department: str
    client_id: str
    segment: str
    service_type: str
    region: str
    counterparty: str
    counterparty_entity_id: str
    doc_no: str
    doc_type: str
    posting_date: date
    quantity: Decimal | None
    unit_price: Decimal | None
    functional_currency: str
    functional_amount: Decimal
    source_id: str
    source_row: int
    mapping_rule_id: str
    fx_rate_id: str = ""
    group_amount: Decimal | None = None
    description: str = ""


def display(record: LedgerRecord, group: bool = False) -> Decimal:
    """The amount as a report shows it: revenue positive, costs positive."""
    amount = record.group_amount if group else record.functional_amount
    return -amount if record.report_line in REVENUE_LINES else amount


def display_quantity(record: LedgerRecord) -> Decimal:
    return record.quantity or Decimal(0)


LEDGER_FIELDS = [f.name for f in fields(LedgerRecord)]


def write_ledger(records: list[LedgerRecord], path) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, LEDGER_FIELDS, lineterminator="\n")
        writer.writeheader()
        for record in records:
            row = asdict(record)
            row["posting_date"] = record.posting_date.isoformat()
            writer.writerow({k: "" if v is None else str(v) for k, v in row.items()})


def read_ledger(path) -> list[LedgerRecord]:
    out = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            def dec(name):
                return Decimal(row[name]) if row[name] != "" else None
            out.append(LedgerRecord(
                row["record_id"], row["fiscal_period"], row["entity_id"], row["report_line"],
                row["group_account"], row["local_account"], row["department"], row["client_id"],
                row["segment"], row["service_type"], row["region"], row["counterparty"],
                row["counterparty_entity_id"], row["doc_no"], row["doc_type"],
                date.fromisoformat(row["posting_date"]), dec("quantity"), dec("unit_price"),
                row["functional_currency"], Decimal(row["functional_amount"]), row["source_id"],
                int(row["source_row"]), row["mapping_rule_id"], row["fx_rate_id"],
                dec("group_amount"), row.get("description", "")))
    return out


@dataclass
class ExceptionItem:
    """One issue raised by a control. Codes follow the format alignment playbook."""
    code: str
    severity: str               # blocking | reject | review | warning
    source_id: str
    source_row: int | None
    business_key: str
    field: str
    raw_value: str
    reason: str
    suggested_action: str
    owner: str
    control: str                # the control that raised it, e.g. C09
    status: str = "open"
    exception_id: str = ""


# code -> (severity, owner, action, where the rule comes from)
# "playbook" codes are defined in Version_2/Format_alignment_Skill.md section 11.
# "local" codes name controls the playbooks require but give no code for.
# "extended" codes are checks this example adds; no playbook specifies them.
CODES = {
    "SCHEMA_MISMATCH": ("blocking", "Data preparer", "Confirm the layout and the source profile version", "playbook"),
    "REQUIRED_MISSING": ("reject", "Data owner", "Provide the missing value with evidence", "playbook"),
    "DATE_AMBIGUOUS": ("reject", "Data owner", "Supply an unambiguous date", "playbook"),
    "AMOUNT_INVALID": ("reject", "Data owner", "Correct or define the value", "playbook"),
    "LENGTH_OR_PRECISION": ("reject", "Target owner", "Correct the value or define a rounding rule", "playbook"),
    "ACCOUNT_UNMAPPED": ("reject", "Authorized accountant", "Approve a mapping or correct the source", "playbook"),
    "DIMENSION_INVALID": ("reject", "Data owner / finance reviewer", "Correct the value or approve a lookup entry", "playbook"),
    "PERIOD_INELIGIBLE": ("reject", "Controller", "Decide which period the document belongs to", "playbook"),
    "DUPLICATE_EXACT": ("reject", "Finance reviewer", "Confirm the retained copy", "playbook"),
    "DUPLICATE_CONFLICT": ("reject", "Finance reviewer", "Resolve which version is correct", "playbook"),
    "DUPLICATE_POSSIBLE": ("warning", "Finance reviewer", "Acknowledge or reject", "playbook"),
    "DUPLICATE_PRIOR_IMPORT": ("reject", "Finance reviewer", "Confirm the re-import scope", "playbook"),
    "RECON_INCOMPLETE": ("blocking", "Controller", "Investigate before release", "playbook"),
    "SIGN_CONVENTION": ("reject", "Data owner", "Confirm the document type and the sign", "local"),
    "SOURCE_MISSING": ("blocking", "Entity finance lead", "Deliver the expected file; missing data is not zero", "local"),
    "FX_RATE_INVALID": ("blocking", "Group finance", "Supply an approved rate in the configured direction", "local"),
    "BUDGET_VERSION": ("blocking", "FP&A lead", "Supply the approved budget version", "local"),
    "IC_MISMATCH": ("review", "Both entity finance leads", "Agree the amount; do not post a plug", "local"),
    "BRIDGE_BREAK": ("blocking", "Preparer", "A workflow total does not tie; do not release", "local"),
    "LINE_ARITHMETIC": ("review", "Data owner", "Quantity times price does not give the amount; confirm", "extended"),
    "OUTLIER_AMOUNT": ("review", "Finance reviewer", "Compare with the document; the amount is far from its history", "extended"),
    "RECURRING_MISSING": ("review", "Entity finance lead", "Confirm whether the usual document is missing or late", "extended"),
    "RATE_CARD_DEVIATION": ("review", "Account owner", "Confirm the billing rate against the contract", "extended"),
    "FX_RATE_IMPLAUSIBLE": ("blocking", "Group finance", "Confirm the rate against its source before release", "extended"),
    "FX_RATE_STALE": ("review", "Group finance", "Confirm the rate was updated for this period", "extended"),
}


def issue(code: str, control: str, source_id: str, reason: str, *, row: int | None = None,
          key: str = "", field: str = "", raw: str = "", severity: str | None = None) -> ExceptionItem:
    default, owner, action, _origin = CODES[code]
    return ExceptionItem(code, severity or default, source_id, row, key, field, raw, reason, action,
                         owner, control)


EXCEPTION_FIELDS = ["exception_id", "severity", "code", "control", "source_id", "source_row",
                    "business_key", "field", "raw_value", "reason", "suggested_action", "owner",
                    "status"]


def write_exceptions(items: list[ExceptionItem], path) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, EXCEPTION_FIELDS, lineterminator="\n")
        writer.writeheader()
        for item in items:
            row = asdict(item)
            writer.writerow({k: "" if row[k] is None else str(row[k]) for k in EXCEPTION_FIELDS})


def write_rows(rows: list[dict], header: list[str], path) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, header, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if row.get(k) is None else str(row.get(k)) for k in header})


def read_rows(path) -> list[dict]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
