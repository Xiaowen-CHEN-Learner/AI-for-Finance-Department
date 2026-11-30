"""Format alignment: turn each entity's export into one aligned ledger.

Implements the controls in ``Version_2/Format_alignment_Skill.md``:

* read only what the approved source profile describes, and keep totals,
  titles and blank lines out of the data rows;
* parse dates and amounts with the approved formats only, in decimal;
* map accounts, clients and intercompany partners through approved lookups;
* resolve duplicates by the playbook's four cases;
* give every source row exactly one disposition, and reconcile rows and
  amounts per file, including the source system's own control totals.

A row that fails is rejected with a code and kept on the rejected list. It is
never repaired, guessed or dropped silently.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from .model import REVENUE_LINES, ExceptionItem, LedgerRecord, issue


@dataclass
class Inputs:
    """Everything one close run reads."""
    engagement: dict
    profiles: dict
    account_map: list[dict]
    client_crosswalk: list[dict]
    rate_card: list[dict]
    budget: list[dict]
    fx: list[dict]
    closed: list[LedgerRecord]
    exports: dict[str, bytes]            # file name -> the bytes as delivered
    notes: list[dict] = field(default_factory=list)   # what the business told Finance


@dataclass
class SourceRow:
    source_id: str
    row: int                             # physical line in the file
    cells: dict
    section: str = ""
    shape_ok: bool = True


@dataclass
class SourceFile:
    source_id: str
    entity: str
    profile: dict
    sha256: str
    rows: list[SourceRow] = field(default_factory=list)
    totals: dict = field(default_factory=dict)       # control totals printed by the source
    non_data: list[dict] = field(default_factory=list)
    schema_ok: bool = True
    header_found: list[str] = field(default_factory=list)


@dataclass
class IngestResult:
    accepted: list[LedgerRecord] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    exceptions: list[ExceptionItem] = field(default_factory=list)
    reconciliation: list[dict] = field(default_factory=list)
    traceability: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    transformations: list[dict] = field(default_factory=list)


class Context:
    """Lookups built once from the configuration pack."""

    def __init__(self, inputs: Inputs):
        e = inputs.engagement
        self.period = e["run"]["reporting_period"]
        self.controls = e.get("controls", "playbook")
        self.entities = e["entities"]
        self.entity_by_name = {v["name"]: k for k, v in e["entities"].items()}
        self.group_accounts = e["group_accounts"]
        self.tolerance = {k: Decimal(v) for k, v in e["tolerances"].items()}
        self.window = int(e["duplicate_policy"]["possible_duplicate_window_days"])
        self.account_map = {(r["entity_or_system"], r["local_code"]): r for r in inputs.account_map
                            if r["mapping_status"] == "approved"
                            and r["effective_from"] <= self.period
                            and (not r["effective_to"] or self.period <= r["effective_to"])}
        self.clients = {(r["entity_id"], r["source_name"]): r for r in inputs.client_crosswalk
                        if r["mapping_status"] == "approved"}
        self.register = {(r.entity_id, r.doc_no) for r in inputs.closed}


# ------------------------------------------------------------------ parsing

def parse_number(text: str, decimal_sep: str, thousands_sep: str) -> Decimal | None:
    """A plain or grouped number in the approved notation, or None.

    Grouping must be well formed: ``12,34.50`` is rejected, not repaired.
    """
    text = text.strip()
    negative = text.startswith("-")
    body = text[1:] if negative else text
    dec = re.escape(decimal_sep)
    patterns = [rf"\d+(?:{dec}\d+)?"]
    if thousands_sep:
        patterns.append(rf"\d{{1,3}}(?:{re.escape(thousands_sep)}\d{{3}})+(?:{dec}\d+)?")
    if not any(re.fullmatch(p, body) for p in patterns):
        return None
    if thousands_sep:
        body = body.replace(thousands_sep, "")
    value = Decimal(body.replace(decimal_sep, "."))
    return -value if negative else value


def parse_amount(text: str, profile: dict) -> Decimal | None:
    """An amount in the file's own convention. Signs are never inferred."""
    text = text.strip()
    for token in profile.get("strip_tokens", []):
        text = text.replace(token, "")
    negative = False
    if profile["amount_convention"] == "parentheses_credit":
        if text.startswith("-"):
            return None                              # not this file's convention
        if text.startswith("(") and text.endswith(")"):
            negative, text = True, text[1:-1]
    value = parse_number(text, profile["decimal_separator"], profile["thousands_separator"])
    if value is None:
        return None
    return -value if negative else value


def parse_date(text: str, formats: list[str]) -> date | None:
    for pattern in formats:
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            continue
    return None


def read_source(source_id: str, raw: bytes, entity: str, profile: dict) -> SourceFile:
    """Split a delivered file into data rows, control totals and everything else."""
    out = SourceFile(source_id, entity, profile, hashlib.sha256(raw).hexdigest())
    try:
        text = raw.decode(profile["encoding"])
    except UnicodeDecodeError:
        out.schema_ok = False
        return out
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=profile["delimiter"])
    expected, header, section = profile["header"], None, ""
    sections = profile.get("sections", {})
    trailer = profile.get("trailer")
    prefix = profile.get("subtotal_prefix")
    best: list[str] = []
    for cells in reader:
        line = reader.line_num
        cells = [c.strip() for c in cells]
        if not any(cells):
            out.non_data.append({"row": line, "kind": "blank", "text": ""})
            continue
        if header is None:
            if cells == expected:
                header = cells
                out.non_data.append({"row": line, "kind": "header", "text": ""})
            elif profile.get("header_search"):
                if len(set(cells) & set(expected)) > len(set(best) & set(expected)):
                    best = cells
                out.non_data.append({"row": line, "kind": "title", "text": cells[0]})
            else:
                best = cells
                break
            continue
        if trailer and cells[0] == trailer["marker"]:
            record = dict(zip(header, cells))
            count = re.fullmatch(r"(\d+) rows", record.get(trailer["rows_column"], ""))
            out.totals["file"] = {"amount": parse_amount(record.get(trailer["amount_column"], ""), profile),
                                  "rows": int(count.group(1)) if count else None}
            out.non_data.append({"row": line, "kind": "total", "text": cells[0]})
            continue
        if cells[0] in sections and not any(cells[1:]):
            section = cells[0]
            out.non_data.append({"row": line, "kind": "section", "text": cells[0]})
            continue
        if prefix and cells[0].startswith(prefix):
            name = cells[0][len(prefix):].strip().upper()
            out.totals[name] = {"amount": parse_amount(cells[-1], profile), "rows": None}
            out.non_data.append({"row": line, "kind": "subtotal", "text": cells[0]})
            continue
        ok = len(cells) == len(header)
        out.rows.append(SourceRow(source_id, line, dict(zip(header, cells)), section, ok))
    if header is None:
        out.schema_ok, out.header_found, out.rows = False, best, []
    return out


# ---------------------------------------------------------------- alignment

@dataclass
class Parsed:
    """What could be read from one source row, before any decision about it."""
    src: SourceRow
    entity: str
    doc_no: str = ""
    posted: date | None = None
    source_amount: Decimal | None = None     # as the file states it
    amount: Decimal | None = None            # management sign: revenue and cost positive
    kind: str = ""                           # revenue | cost
    mapping: dict | None = None
    counterparty: str = ""
    party_key: str = ""
    client: dict | None = None
    partner: str = ""
    doc_type: str = ""
    quantity: Decimal | None = None
    price: Decimal | None = None
    currency: str = ""
    description: str = ""
    errors: list[tuple] = field(default_factory=list)    # (code, field, raw value, reason, control)
    held_by: str = ""


def _parse_row(src: SourceRow, sf: SourceFile, ctx: Context) -> Parsed:
    profile, fields = sf.profile, sf.profile["fields"]
    p = Parsed(src, sf.entity)

    def get(name: str) -> str:
        return src.cells.get(fields[name], "").strip() if name in fields else ""

    def fail(code, name, raw, reason, control):
        p.errors.append((code, name, raw, reason, control))

    if not src.shape_ok:
        fail("SCHEMA_MISMATCH", "row", str(len(src.cells)), "Row does not have the layout's columns", "C01")
    p.doc_no = get("doc_no")
    if not p.doc_no:
        fail("REQUIRED_MISSING", "doc_no", "", "Document number is empty", "C02")

    raw = get("posting_date")
    if not raw:
        fail("REQUIRED_MISSING", "posting_date", "", "Posting date is empty", "C02")
    else:
        p.posted = parse_date(raw, profile["date_formats"])
        if p.posted is None:
            fail("DATE_AMBIGUOUS", "posting_date", raw,
                 "Date is outside the approved source formats or is not a calendar date", "C04")
        elif p.posted.strftime("%Y-%m") != ctx.period:
            fail("PERIOD_INELIGIBLE", "posting_date", raw,
                 f"Posting date falls in {p.posted:%Y-%m}; this run covers {ctx.period}", "C05")

    if profile["amount_convention"] == "separate_dr_cr":
        debit, credit = get("debit"), get("credit")
        if debit and credit:
            fail("AMOUNT_INVALID", "debit/credit", f"{debit} | {credit}",
                 "Both debit and credit are filled", "C03")
        elif not debit and not credit:
            fail("REQUIRED_MISSING", "debit/credit", "", "Amount is empty", "C02")
        else:
            value = parse_number(debit or credit, profile["decimal_separator"],
                                 profile["thousands_separator"])
            if value is None or value < 0:
                fail("AMOUNT_INVALID", "debit/credit", debit or credit, "Amount cannot be read", "C03")
            else:
                p.source_amount = value if debit else -value
    else:
        raw = get("amount")
        if not raw:
            fail("REQUIRED_MISSING", "amount", "", "Amount is empty", "C02")
        else:
            p.source_amount = parse_amount(raw, profile)
            if p.source_amount is None:
                fail("AMOUNT_INVALID", "amount", raw, "Amount cannot be read in the approved notation", "C03")
    if p.source_amount is not None and -p.source_amount.as_tuple().exponent > 2:
        fail("LENGTH_OR_PRECISION", "amount", str(p.source_amount),
             "More than two decimals; no rounding rule is approved", "C03")

    functional = ctx.entities[sf.entity]["functional_currency"]
    p.currency = get("currency") if "currency" in fields else profile.get("implied_currency", "")
    if "currency" in fields and not p.currency:
        fail("REQUIRED_MISSING", "currency", "", "Currency is empty", "C02")
    elif p.currency != functional:
        fail("DIMENSION_INVALID", "currency", p.currency,
             f"Only {functional} is configured for this source; no conversion policy applies", "C06")

    if "account" in fields:
        code = get("account")
        p.mapping = ctx.account_map.get((sf.entity, code))
        if not code:
            fail("REQUIRED_MISSING", "account", "", "Account is empty", "C02")
        elif p.mapping is None:
            fail("ACCOUNT_UNMAPPED", "account", code, "Account has no approved mapping", "C07")
    else:
        code = get("item")
        spec = profile["items"].get(code)
        if spec is None:
            fail("ACCOUNT_UNMAPPED", "item", code, "Service code has no approved mapping", "C07")
        else:
            group = ctx.group_accounts[spec["group_account"]]
            p.mapping = {"group_code": spec["group_account"], "report_line": group["report_line"],
                         "department": group["department"], "local_code": "",
                         "mapping_rule_id": f"ITEM-{sf.entity}-{code.replace(' ', '_')}"}
    if p.mapping is not None:
        p.kind = "revenue" if p.mapping["report_line"] in REVENUE_LINES else "cost"
        if p.source_amount is not None:
            p.amount = p.source_amount * profile["source_sign"][p.kind]

    p.description = get("description") or (p.mapping or {}).get("local_description", "")
    p.counterparty = get("counterparty")
    p.party_key = p.counterparty.casefold()
    if not p.counterparty:
        fail("REQUIRED_MISSING", "counterparty", "", "Counterparty is empty", "C02")
    elif p.mapping is not None:
        line = p.mapping["report_line"]
        if line == "revenue":
            p.client = ctx.clients.get((sf.entity, p.counterparty))
            if p.client is None:
                fail("DIMENSION_INVALID", "counterparty", p.counterparty,
                     "Client name is not in the approved crosswalk", "C08")
            else:
                p.party_key = p.client["client_id"]
        elif line in ("ic_revenue", "ic_expense"):
            p.partner = ctx.entity_by_name.get(p.counterparty, "")
            if not p.partner:
                fail("DIMENSION_INVALID", "counterparty", p.counterparty,
                     "Intercompany partner is not a group entity", "C08")

    if "doc_type" in fields:
        raw = get("doc_type")
        p.doc_type = profile["doc_types"].get(raw, "")
        if not p.doc_type:
            fail("DIMENSION_INVALID", "doc_type", raw, "Document type is not in the approved list", "C08")
    for name in ("quantity", "unit_price"):
        raw = get(name)
        if name == "quantity" and raw.endswith(profile.get("quantity_suffix", "\0")):
            raw = raw[: -len(profile["quantity_suffix"])]
        if raw:
            value = parse_number(raw, profile["decimal_separator"], profile["thousands_separator"])
            if value is None:
                fail("AMOUNT_INVALID", name, raw, f"{name} cannot be read", "C03")
            elif name == "quantity":
                p.quantity = value
            else:
                p.price = value

    if p.amount is not None and p.doc_type:
        if (p.doc_type == "CN") != (p.amount < 0) or p.amount == 0:
            fail("SIGN_CONVENTION", "amount", str(p.source_amount),
                 f"Sign does not fit document type {p.doc_type} under the source's convention", "C15")
    return p


def _record(p: Parsed, ctx: Context) -> LedgerRecord:
    mapping = p.mapping
    group = ctx.group_accounts[mapping["group_code"]]
    amount = -p.amount if p.kind == "revenue" else p.amount
    return LedgerRecord(
        record_id=f"{ctx.period}-{p.src.source_id.rsplit('_', 1)[0]}-{p.src.row:03d}",
        fiscal_period=ctx.period, entity_id=p.entity, report_line=mapping["report_line"],
        group_account=mapping["group_code"], local_account=mapping["local_code"],
        department=mapping["department"], client_id=p.client["client_id"] if p.client else "",
        segment=p.client["segment"] if p.client else "", service_type=group["service_type"],
        region=ctx.entities[p.entity]["region"], counterparty=p.counterparty,
        counterparty_entity_id=p.partner, doc_no=p.doc_no, doc_type=p.doc_type,
        posting_date=p.posted, quantity=p.quantity, unit_price=p.price,
        functional_currency=p.currency, functional_amount=amount, source_id=p.src.source_id,
        source_row=p.src.row, mapping_rule_id=mapping["mapping_rule_id"], description=p.description)


def _naive_record(p: Parsed, ctx: Context) -> LedgerRecord | None:
    """With every control off: keep any row whose amount and line can be read."""
    if p.amount is None or p.mapping is None:
        return None
    year, month = (int(x) for x in ctx.period.split("-"))
    p.posted = p.posted or date(year, month, 1)
    p.currency = ctx.entities[p.entity]["functional_currency"]
    return _record(p, ctx)


# ---------------------------------------------------------------- the run

def ingest(inputs: Inputs) -> IngestResult:
    ctx, out = Context(inputs), IngestResult()
    controls_on = ctx.controls != "none"
    parsed_by_entity: dict[str, list[Parsed]] = defaultdict(list)
    files: list[SourceFile] = []

    for entity, spec in inputs.profiles.items():
        for profile in spec["files"]:
            name = profile["file"].format(period=ctx.period)
            raw = inputs.exports.get(name)
            if raw is None:
                if controls_on:
                    out.exceptions.append(issue("SOURCE_MISSING", "C16", name,
                                                "Expected file was not delivered", key=entity))
                out.sources.append({"source_id": name, "entity_id": entity, "status": "missing",
                                    "sha256": "", "data_rows": 0, "non_data_rows": 0})
                continue
            sf = read_source(name, raw, entity, profile)
            files.append(sf)
            out.sources.append({"source_id": name, "entity_id": entity,
                                "status": "read" if sf.schema_ok else "layout not recognised",
                                "sha256": sf.sha256, "data_rows": len(sf.rows),
                                "non_data_rows": len(sf.non_data),
                                "source_profile_version": spec["source_profile_version"]})
            if not sf.schema_ok:
                if controls_on:
                    out.exceptions.append(issue(
                        "SCHEMA_MISMATCH", "C01", name, "Header does not match the approved layout",
                        field="header", raw=" | ".join(sf.header_found)))
                continue
            for src in sf.rows:
                parsed_by_entity[entity].append(_parse_row(src, sf, ctx))
    expected = {p["file"].format(period=ctx.period) for s in inputs.profiles.values() for p in s["files"]}
    for name in sorted(set(inputs.exports) - expected):
        out.sources.append({"source_id": name, "entity_id": "", "status": "not expected; not read",
                            "sha256": hashlib.sha256(inputs.exports[name]).hexdigest(),
                            "data_rows": 0, "non_data_rows": 0})

    for entity, rows in parsed_by_entity.items():
        if controls_on:
            _duplicates(rows, ctx, out)
        for p in rows:
            key = f"{entity}|{p.doc_no}"
            if not controls_on:
                record = _naive_record(p, ctx)
                if record is not None:
                    out.accepted.append(record)
                continue
            codes = [e[0] for e in p.errors]
            for code, name, raw, reason, control in p.errors:
                out.exceptions.append(issue(code, control, p.src.source_id, reason, row=p.src.row,
                                            key=key, field=name, raw=raw))
            if codes:
                out.rejected.append({
                    "source_id": p.src.source_id, "source_row": p.src.row, "business_key": key,
                    "error_codes": ";".join(codes), "failed_fields": ";".join(e[1] for e in p.errors),
                    "source_amount": "" if p.source_amount is None else str(p.source_amount),
                    "retained_row": p.held_by, "raw_row": " | ".join(p.src.cells.values()),
                    "resolution_owner": issue(codes[0], "", "", "").owner, "status": "open"})
            else:
                out.accepted.append(_record(p, ctx))
            out.traceability.append({
                "source_id": p.src.source_id, "source_row": p.src.row, "business_key": key,
                "disposition": "REJECTED" if codes else "ACCEPTED",
                "record_id": "" if codes else out.accepted[-1].record_id,
                "codes": ";".join(codes),
                "mapping_rule_id": p.mapping["mapping_rule_id"] if p.mapping else ""})

    parsed_by_file: dict[str, list[Parsed]] = defaultdict(list)
    for rows in parsed_by_entity.values():
        for p in rows:
            parsed_by_file[p.src.source_id].append(p)
    for sf in files:
        if sf.schema_ok:
            _reconcile(sf, parsed_by_file[sf.source_id], ctx, out, controls_on)
    for sf in files:
        out.transformations.append({
            "source_id": sf.source_id, "encoding": sf.profile["encoding"],
            "delimiter": sf.profile["delimiter"], "date_formats": " ".join(sf.profile["date_formats"]),
            "decimal_separator": sf.profile["decimal_separator"],
            "thousands_separator": sf.profile["thousands_separator"],
            "amount_convention": sf.profile["amount_convention"],
            "revenue_sign_in_source": sf.profile["source_sign"]["revenue"],
            "ledger_sign": "debit positive, credit negative"})
    return out


def _duplicates(rows: list[Parsed], ctx: Context, out: IngestResult) -> None:
    """The four duplicate cases of the format alignment playbook, section 9."""
    by_key: dict[str, list[Parsed]] = defaultdict(list)
    for p in rows:
        if p.doc_no:
            by_key[p.doc_no].append(p)
    for doc_no, group in by_key.items():
        if len(group) > 1:
            group.sort(key=lambda p: (p.src.source_id, p.src.row))
            payloads = {tuple(sorted(p.src.cells.items())) for p in group}
            if len(payloads) == 1:
                keep = group[0]
                for p in group[1:]:
                    p.held_by = f"{keep.src.source_id}:{keep.src.row}"
                    p.errors.append(("DUPLICATE_EXACT", "doc_no", doc_no,
                                     f"Identical copy of source row {keep.src.row}", "C09"))
            else:
                others = ", ".join(str(p.src.row) for p in group)
                for p in group:
                    p.errors.append(("DUPLICATE_CONFLICT", "doc_no", doc_no,
                                     f"Same document number with different content (rows {others})",
                                     "C10"))
        if (group[0].entity, doc_no) in ctx.register:
            for p in group:
                p.errors.append(("DUPLICATE_PRIOR_IMPORT", "doc_no", doc_no,
                                 "Document number is already in a closed period", "C10"))
    similar: dict[tuple, list[Parsed]] = defaultdict(list)
    for p in rows:
        if p.amount is not None and p.posted is not None and p.party_key and p.doc_no:
            similar[(p.party_key, p.amount)].append(p)
    for group in similar.values():
        for a in group:
            twins = [b for b in group if b.doc_no != a.doc_no
                     and abs((b.posted - a.posted).days) <= ctx.window]
            if twins:
                refs = ", ".join(sorted({b.doc_no for b in twins}))
                out.exceptions.append(issue(
                    "DUPLICATE_POSSIBLE", "C11", a.src.source_id,
                    f"Same counterparty and amount as {refs} within {ctx.window} days",
                    row=a.src.row, key=f"{a.entity}|{a.doc_no}", field="amount", raw=str(a.source_amount)))


def _reconcile(sf: SourceFile, rows: list[Parsed], ctx: Context, out: IngestResult,
               controls_on: bool) -> None:
    """Row and amount identities per file, and the source's own control totals."""
    zero = Decimal(0)
    rejected = [p for p in rows if p.errors]
    accepted = [p for p in rows if not p.errors]
    known = [p for p in rows if p.source_amount is not None]
    unknown = len(rows) - len(known)

    def total(items, absolute=False):
        return sum((abs(p.source_amount) if absolute else p.source_amount
                    for p in items if p.source_amount is not None), zero)

    row = {"source_id": sf.source_id, "entity_id": sf.entity,
           "currency": ctx.entities[sf.entity]["functional_currency"],
           "source_rows": len(rows), "accepted_rows": len(accepted), "rejected_rows": len(rejected),
           "row_difference": len(rows) - len(accepted) - len(rejected),
           "source_net": total(known), "accepted_net": total(accepted), "rejected_net": total(rejected),
           "source_absolute": total(known, True), "accepted_absolute": total(accepted, True),
           "rejected_absolute": total(rejected, True), "unknown_amount_count": unknown}
    row["amount_difference"] = row["source_absolute"] - row["accepted_absolute"] - row["rejected_absolute"]

    expects_total = bool(sf.profile.get("trailer") or sf.profile.get("subtotal_prefix"))
    difference, problems = zero, []
    if not expects_total:
        row["control_total_status"] = "NO SOURCE TOTAL"
    else:
        wanted = ["file"] if sf.profile.get("trailer") else list(sf.profile["sections"])
        for name in wanted:
            printed = sf.totals.get(name)
            scope = known if name == "file" else [p for p in known if p.src.section == name]
            count = len(rows) if name == "file" else None
            if printed is None or printed["amount"] is None:
                problems.append(f"control total for {name} is missing or unreadable")
                continue
            gap = total(scope) - printed["amount"]
            difference += abs(gap)
            if abs(gap) > ctx.tolerance["control_total"]:
                problems.append(f"{name}: parsed rows differ from the source total by {gap}")
            if count is not None and printed["rows"] is not None and printed["rows"] != count:
                problems.append(f"{name}: {count} data rows read, source total line says {printed['rows']}")
        row["control_total_status"] = "FAIL" if problems else "PASS"
    row["control_total_difference"] = difference
    if unknown:
        problems.append(f"{unknown} amount(s) could not be read; the known subset was reconciled")
    identities_ok = row["row_difference"] == 0 and row["amount_difference"] == 0
    row["status"] = "INCOMPLETE" if unknown else ("PASS" if identities_ok and not problems else "FAIL")
    out.reconciliation.append(row)
    if not controls_on:
        return
    if not identities_ok:
        out.exceptions.append(issue("BRIDGE_BREAK", "C13", sf.source_id,
                                    "Source rows or amounts do not equal accepted plus rejected"))
    if problems:
        out.exceptions.append(issue("RECON_INCOMPLETE", "C12", sf.source_id, "; ".join(problems),
                                    field="control total"))


def number_exceptions(items: list[ExceptionItem]) -> list[ExceptionItem]:
    """Stable order and ids, so two runs on the same inputs give the same log."""
    rank = {"blocking": 0, "reject": 1, "review": 2, "warning": 3}
    items.sort(key=lambda e: (rank.get(e.severity, 9), e.source_id, e.source_row or 0, e.code,
                              e.business_key, e.field))
    for n, item in enumerate(items, start=1):
        item.exception_id = f"EX-{n:03d}"
    return items
