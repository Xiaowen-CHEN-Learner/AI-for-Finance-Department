"""Write the configuration pack and the data files the close runs on.

The configuration pack is the part a real engagement would keep per client:
source layouts, account and client crosswalks, tolerances and the approved
budget version. The workflow code reads it and holds none of it.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from . import company as co
from .ingest import Inputs
from .model import LedgerRecord, money, write_ledger, write_rows

LOCAL_DESCRIPTIONS = {
    "50100": "Subcontract delivery", "61000": "Sales payroll", "61500": "Sales marketing and travel",
    "62000": "Finance payroll", "62500": "Finance professional fees", "63000": "People payroll",
    "63500": "Recruiting", "64000": "IT payroll", "64500": "Software and cloud",
    "65000": "Management payroll", "65500": "Office, rent and insurance",
    "REV-ANL": "Analytics revenue", "DELIV": "Delivery subcontractors", "PAY-SAL": "Payroll sales",
    "MKT": "Marketing", "PAY-FIN": "Payroll finance", "FEES": "Professional fees",
    "PAY-PPL": "Payroll people", "RECRUIT": "Recruiting", "PAY-IT": "Payroll IT",
    "SOFTWARE": "Software", "PAY-MGT": "Payroll management", "RENT": "Rent",
    "OFFICE": "Office and general", "IC-FEE": "Group management fee",
    "7000": "Inhuur", "4100": "Lonen verkoop", "4150": "Marketing", "4200": "Lonen finance",
    "4250": "Advieskosten", "4300": "Lonen HR", "4350": "Werving", "4400": "Lonen IT",
    "4450": "Software", "4500": "Lonen management", "4550": "Huisvesting en algemeen",
    "4900": "Management fee groep",
}

_US_COMMON = {"encoding": "utf-8", "delimiter": ",", "date_formats": ["%m/%d/%Y"],
              "decimal_separator": ".", "thousands_separator": ",", "strip_tokens": ["$"],
              "amount_convention": "parentheses_credit", "amount_unit_multiplier": 1,
              "null_tokens": [""], "source_sign": {"revenue": 1, "cost": 1}}
_EU_COMMON = {"encoding": "utf-8-sig", "delimiter": ";", "date_formats": ["%d-%m-%Y"],
              "decimal_separator": ",", "thousands_separator": ".", "strip_tokens": [],
              "amount_unit_multiplier": 1, "null_tokens": [""], "source_sign": {"revenue": 1, "cost": 1}}

PROFILES = {
    "HBS-US": {"functional_currency": "USD", "source_profile_version": "US-1", "files": [
        dict(_US_COMMON, role="sales", file="HBS-US_sales_{period}.csv",
             header=["Invoice No", "Invoice Date", "Customer", "Service", "Hours", "Rate", "Amount",
                     "Curr", "Type"],
             fields={"doc_no": "Invoice No", "posting_date": "Invoice Date", "counterparty": "Customer",
                     "item": "Service", "quantity": "Hours", "unit_price": "Rate", "amount": "Amount",
                     "currency": "Curr", "doc_type": "Type"},
             doc_types={"INV": "INV", "CN": "CN"},
             items={"ADV": {"group_account": "4000"}, "MGMT FEE": {"group_account": "4900"}},
             trailer={"marker": "TOTAL", "amount_column": "Amount", "rows_column": "Invoice Date"}),
        dict(_US_COMMON, role="costs", file="HBS-US_costs_{period}.csv",
             header=["Doc No", "Posting Date", "GL Account", "Cost Center", "Vendor", "Description",
                     "Qty", "Unit Cost", "Amount", "Curr", "Type"],
             fields={"doc_no": "Doc No", "posting_date": "Posting Date", "account": "GL Account",
                     "counterparty": "Vendor", "description": "Description", "quantity": "Qty",
                     "unit_price": "Unit Cost", "amount": "Amount", "currency": "Curr",
                     "doc_type": "Type"},
             doc_types={"INV": "INV", "CN": "CN", "JNL": "JNL"},
             trailer={"marker": "TOTAL", "amount_column": "Amount", "rows_column": "Posting Date"}),
    ]},
    "HBS-EU": {"functional_currency": "EUR", "source_profile_version": "EU-1", "files": [
        dict(_EU_COMMON, role="sales", file="HBS-EU_verkopen_{period}.csv",
             amount_convention="signed",
             header=["Factuurnr", "Datum", "Klant", "Dienst", "Uren", "Tarief", "Bedrag", "Valuta",
                     "Soort"],
             fields={"doc_no": "Factuurnr", "posting_date": "Datum", "counterparty": "Klant",
                     "item": "Dienst", "quantity": "Uren", "unit_price": "Tarief", "amount": "Bedrag",
                     "currency": "Valuta", "doc_type": "Soort"},
             doc_types={"F": "INV", "C": "CN"},
             items={"Advies": {"group_account": "4000"}, "Analyse": {"group_account": "4010"}}),
        dict(_EU_COMMON, role="costs", file="HBS-EU_kosten_{period}.csv",
             amount_convention="separate_dr_cr",
             header=["Stuknr", "Boekdatum", "Grootboekrekening", "Kostenplaats", "Leverancier",
                     "Omschrijving", "Aantal", "Prijs", "Debet", "Credit", "Valuta"],
             fields={"doc_no": "Stuknr", "posting_date": "Boekdatum", "account": "Grootboekrekening",
                     "counterparty": "Leverancier", "description": "Omschrijving", "quantity": "Aantal",
                     "unit_price": "Prijs", "debit": "Debet", "credit": "Credit", "currency": "Valuta"}),
    ]},
    "HBS-AN": {"functional_currency": "USD", "source_profile_version": "AN-1", "files": [
        {"role": "combined", "file": "HBS-AN_month_end_{period}.csv", "encoding": "utf-8",
         "delimiter": ",", "date_formats": ["%Y-%m-%d"], "decimal_separator": ".",
         "thousands_separator": "", "strip_tokens": [], "amount_convention": "signed",
         "amount_unit_multiplier": 1, "null_tokens": [""],
         "source_sign": {"revenue": -1, "cost": 1}, "quantity_suffix": " hrs",
         "header_search": True, "implied_currency": "USD",
         "sections": {"REVENUE": "revenue", "COSTS": "cost"}, "subtotal_prefix": "Subtotal ",
         "header": ["Ref", "Date", "Kind", "Party", "Item", "Qty", "Price", "Amount"],
         "fields": {"doc_no": "Ref", "posting_date": "Date", "doc_type": "Kind",
                    "counterparty": "Party", "account": "Item", "quantity": "Qty",
                    "unit_price": "Price", "amount": "Amount"},
         "doc_types": {"INV": "INV", "CN": "CN", "JNL": "JNL"}},
    ]},
}


def engagement(period: str, controls: str = "extended") -> dict:
    return {
        "run": {"client_id": "HARBOR-SYNTHETIC", "reporting_period": period,
                "group_currency": co.GROUP_CURRENCY, "mode": "management consolidation",
                "basis": "Unaudited management accounts, P&L to EBITDA. No balance sheet or cash flow.",
                "synthetic": True},
        "entities": {k: {"name": v["name"], "functional_currency": v["currency"],
                         "region": v["region"]} for k, v in co.ENTITIES.items()},
        "group_accounts": {code: {"name": name, "report_line": line, "department": department,
                                  "service_type": {v: k for k, v in co.SERVICE_ACCOUNT.items()}.get(code, "")}
                           for code, (name, line, department) in co.ACCOUNTS.items()},
        "approved_budget_version": co.APPROVED_BUDGET_VERSION,
        "files": {"budget": "budget_FY2027.csv", "closed_periods": "closed_periods.csv",
                  "fx": "fx_rates.csv", "notes": "business_notes.csv"},
        "fx_policy": {"translation": "monthly average rate for income and expenses",
                      "quote_direction": "USD per 1 EUR", "budget_rate": str(co.BUDGET_FX)},
        "tolerances": {"line_arithmetic": "0.01", "control_total": "0.00", "intercompany": "1.00",
                       "reconciliation": "0.01"},
        "duplicate_policy": {"business_key_fields": ["entity_id", "doc_no"],
                             "retention_rule": "lowest_physical_row",
                             "possible_duplicate_window_days": 3,
                             "prior_import_register": "closed_periods.csv"},
        "allow_partial_batch_release": False,
        "materiality": {"month_usd": "7500", "ytd_usd": "25000", "single_document_usd": "5000"},
        "target_ebitda_margin": str(co.TARGET_EBITDA_MARGIN),
        "controls": controls,
        "extended_checks": {"outlier_ratio": "5", "outlier_min_documents": 3,
                            "account_min_documents": 6, "rate_card_tolerance": "0.03",
                            "fx_move_limit": "0.05", "recurring_months": 6},
    }


def write_config(folder, period: str, controls: str = "extended") -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "engagement.json").write_text(
        json.dumps(engagement(period, controls), indent=2) + "\n", encoding="utf-8")
    (folder / "source_profiles.json").write_text(
        json.dumps(PROFILES, indent=2) + "\n", encoding="utf-8")
    for name, rows in (("account_map.csv", account_map_rows()),
                       ("client_crosswalk.csv", client_crosswalk_rows()),
                       ("rate_card.csv", rate_card_rows())):
        write_rows(rows, list(rows[0]), folder / name)


def account_map_rows() -> list[dict]:
    rows = []
    for entity, mapping in co.LOCAL_ACCOUNTS.items():
        for local, group in mapping.items():
            name, line, department = co.ACCOUNTS[group]
            rows.append({"entity_or_system": entity, "local_code": local,
                         "local_description": LOCAL_DESCRIPTIONS[local], "group_code": group,
                         "group_description": name, "report_line": line, "department": department,
                         "sign_rule": "credit" if line in ("revenue", "ic_revenue") else "debit",
                         "effective_from": f"{co.YEAR}-01", "effective_to": "",
                         "mapping_status": "approved", "mapping_rule_id": f"MAP-{entity}-{local}"})
    return rows


def client_crosswalk_rows() -> list[dict]:
    rows = []
    for entity, table in co.client_aliases().items():
        for source_name, cid in sorted(table.items()):
            rows.append({"entity_id": entity, "source_name": source_name, "client_id": cid,
                         "client_name": co.CLIENTS[cid][0], "segment": co.CLIENTS[cid][2],
                         "region": co.ENTITIES[entity]["region"], "mapping_status": "approved"})
    return rows


def rate_card_rows() -> list[dict]:
    rows = []
    services = [(cid, s) for cid, c in co.CLIENTS.items() for s, _h, _r in c[3]]
    services.append((co.NEW_CLIENT[0], co.NEW_CLIENT[1]))
    for cid, service in services:
        previous = None
        for month in range(1, 13):
            rate = co.contract_rate(cid, service, month)
            if rate is not None and rate != previous:
                rows.append({"client_id": cid, "service_type": service,
                             "effective_from": co.period_label(month), "rate": f"{rate:.2f}",
                             "currency": co.ENTITIES[co.CLIENTS[cid][1]]["currency"]})
                previous = rate
    return rows


def truth_ledger(books: co.Books, months) -> list[LedgerRecord]:
    """Clean aligned records for the given months, translated at the average rate."""
    out = []
    for month in months:
        period = co.period_label(month)
        rate = Decimal(co.FX_AVERAGE[month])
        for n, r in enumerate(books.month(month), start=1):
            sign = -1 if r.line in ("revenue", "ic_revenue") else 1
            foreign = r.currency != co.GROUP_CURRENCY
            amount = sign * r.amount
            out.append(LedgerRecord(
                f"{period}-{r.entity}-{n:03d}", period, r.entity, r.line, r.account,
                r.local_account, r.department, r.client,
                co.CLIENTS[r.client][2] if r.client else "", r.service,
                co.ENTITIES[r.entity]["region"], r.counterparty, r.partner, r.doc_no, r.doc_type,
                r.posted, r.qty, r.price, r.currency, amount, "closed_periods.csv", n, "closed",
                f"FX-EURUSD-{period}-AVE" if foreign else "USD-PAR",
                money(amount * rate) if foreign else amount, r.description))
    return out


def write_data(folder, books: co.Books, close_month: int) -> None:
    """The approved budget and the closed periods before the close month."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    budget = co.budget_rows()
    write_rows(budget, list(budget[0]), folder / "budget_FY2027.csv")
    write_ledger(truth_ledger(books, range(1, close_month)), folder / "closed_periods.csv")
    notes = co.notes_rows(close_month)
    write_rows(notes, list(notes[0]), folder / "business_notes.csv")


def memory_inputs(books: co.Books, month: int, controls: str = "extended", tables: dict | None = None,
                  fx: list[dict] | None = None, budget_version: str | None = None,
                  closed: list[LedgerRecord] | None = None) -> Inputs:
    """The same inputs a run would load from disk, assembled without touching it."""
    tables = tables if tables is not None else co.build_exports(books, month)
    return Inputs(
        engagement=engagement(co.period_label(month), controls), profiles=PROFILES,
        account_map=account_map_rows(), client_crosswalk=client_crosswalk_rows(),
        rate_card=rate_card_rows(),
        budget=co.budget_rows(budget_version or co.APPROVED_BUDGET_VERSION),
        fx=fx if fx is not None else co.fx_rows(month),
        closed=closed if closed is not None else truth_ledger(books, range(1, month)),
        exports={t.filename: co.render(t).encode("utf-8") for t in tables.values()},
        notes=co.notes_rows(month))
