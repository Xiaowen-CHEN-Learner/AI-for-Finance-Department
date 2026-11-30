"""Plant legitimate but unusual documents: the other half of the test.

A check that fires on every planted error is only useful if it stays quiet on
honest data. Each function here adds something that is correct and unusual:
the legitimate twin of an error the checks look for. Whatever the controls
raise on it is review work with nothing to find.
"""
from __future__ import annotations

import copy
from datetime import timedelta
from decimal import Decimal

from . import company as co
from . import errors as er
from .errors import (Planted, Scenario, _doc, _field, _finish, _get_date, _get_price, _get_qty, _insert_after,
                     _key, _next_doc, _pattern, _rate_row, _recurring_invoice, _rows, _set_date, _set_price,
                     _set_qty, get_amount, set_amount)

NAMES = {
    "L01": "Genuine credit note",
    "L02": "Large one-off invoice from a new vendor",
    "L03": "Annual true-up from a monthly vendor",
    "L04": "No recruiting fee this month",
    "L05": "Two genuine invoices, same vendor, amount and day",
    "L06": "Invoice at a specially agreed rate",
    "L07": "Invoice net of an agreed lump-sum credit",
    "L08": "Exchange rate really moved more than 5%",
    "L09": "Exchange rate really unchanged",
}
er.NAMES.update(NAMES)


def _legit(s, table, error_id, source, keys, detail, **kwargs):
    return _finish(s, table, Planted(error_id, source, keys, [], detail), **kwargs)


def l01(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue" and r.doc_type == "INV"))
    note = copy.deepcopy(row)
    note["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    note["cells"][_field(table, "doc_type")] = "C" if table.entity == "HBS-EU" else "CN"
    hours = Decimal(-rng.between(5, 15))
    _set_qty(table, note, hours)
    set_amount(table, note, hours * _get_price(table, row))
    _set_date(table, note, min(_get_date(table, row) + timedelta(days=rng.between(3, 8)),
                               co.workday(s.month, 28)))
    _insert_after(table, row, note)
    return _legit(s, table, "L01", table.filename, [_key(table, note)],
                  f"{_doc(table, note)} credits {-hours} hours billed in error to {r.client}")


def l02(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: _recurring_invoice(t, row, r)
                                   and r.description not in ("Office rent", "Huur kantoor")))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    new["cells"][_field(table, "counterparty")] = "Leverancier 99 Licenties" if r.entity == "HBS-EU" \
        else "Vendor 99 Licensing"
    if _field(table, "description"):
        new["cells"][_field(table, "description")] = "Jaarlicentie" if r.entity == "HBS-EU" else "Annual licence"
    set_amount(table, new, Decimal(rng.between(8, 30) * 1000))
    table.rows.append(new)
    return _legit(s, table, "L02", table.filename, [_key(table, new)],
                  f"{_doc(table, new)}: annual licence of {get_amount(table, new)} on {r.local_account}")


def l03(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: _recurring_invoice(t, row, r)
                                   and (r.entity, r.counterparty, r.description) not in er.FIXED))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    if _field(table, "description"):
        new["cells"][_field(table, "description")] = "Jaarafrekening" if r.entity == "HBS-EU" else "Annual true-up"
    set_amount(table, new, get_amount(table, row) * rng.between(6, 8))
    table.rows.append(new)
    return _legit(s, table, "L03", table.filename, [_key(table, new)],
                  f"{_doc(table, new)}: annual true-up of {get_amount(table, new)} from {r.counterparty}")


def l04(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.description in ("Recruiting fees", "Wervingskosten")))
    table.rows.remove(row)
    return _legit(s, table, "L04", f"{r.entity} ledger", [_pattern(r)],
                  f"{r.counterparty} sent no invoice: nobody was hired in {r.entity} this month",
                  touched=[_key(table, row)])


def l05(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: (r.entity, r.counterparty, r.description) in er.FIXED
                                   and r.doc_type == "INV" and r.counterparty != "Vendor 44 Data Tools"))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    if _field(table, "description"):
        new["cells"][_field(table, "description")] += " (2)"
    _insert_after(table, row, new)
    return _legit(s, table, "L05", table.filename, [_key(table, new), _key(table, row)],
                  f"{r.counterparty} sent {_doc(table, row)} and {_doc(table, new)} for the same amount "
                  "on the same day; both are owed")


def l06(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue" and r.doc_type == "INV"))
    price = co.money(_get_price(table, row) * Decimal("0.94"))
    _set_price(table, row, price)
    set_amount(table, row, _get_qty(table, row) * price)
    return _legit(s, table, "L06", table.filename, [_key(table, row)],
                  f"{_doc(table, row)} billed at {price}: a project rate agreed with {r.client}")


def l07(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue" and r.doc_type == "INV"))
    credit = Decimal(rng.between(1, 5) * 100)
    set_amount(table, row, get_amount(table, row) - credit)
    return _legit(s, table, "L07", table.filename, [_key(table, row)],
                  f"{_doc(table, row)} is net of a {credit} goodwill credit agreed with {r.client}")


def _move_rate(s: Scenario, rate: Decimal) -> None:
    """Set this month's average rate and keep the European fee booking consistent with it."""
    _rate_row(s)["rate"] = str(rate)
    for table in s.tables.values():
        if table.entity == "HBS-EU" and table.kind == "costs":
            for row in table.rows:
                if row["cells"][_field(table, "account")] == co.IC_LOCAL_ACCOUNT["HBS-EU"]:
                    set_amount(table, row, co.IC_FEE_USD["HBS-EU"] / rate)


def l08(s, rng):
    before = Decimal(_rate_row(s, s.month - 1)["rate"])
    rate = (before * Decimal(rng.pick(["0.93", "0.94", "1.06", "1.07"]))).quantize(Decimal("0.0001"))
    _move_rate(s, rate)
    return _legit(s, None, "L08", "fx_rates.csv", [_rate_row(s)["rate_id"]],
                  f"The average rate really was {rate}, after {before} last month")


def l09(s, _rng):
    before = Decimal(_rate_row(s, s.month - 1)["rate"])
    _move_rate(s, before)
    return _legit(s, None, "L09", "fx_rates.csv", [_rate_row(s)["rate_id"]],
                  f"The average rate really was {before}, the same as last month")


CATALOG = {f"L{n:02d}": fn for n, fn in enumerate([l01, l02, l03, l04, l05, l06, l07, l08, l09], start=1)}


def plant(scenario: Scenario, item_id: str, seed) -> Planted:
    state = er.fingerprint(scenario)
    planted = CATALOG[item_id](scenario, er.Picker(f"{seed}-{item_id}"))
    if er.fingerprint(scenario) == state:
        raise AssertionError(f"{item_id} with seed {seed} changed nothing")
    return planted


def raised(planted: Planted, exceptions) -> tuple[str, list[str]]:
    """Did any control point at the legitimate item? quiet | flagged | stopped."""
    hits = [e for e in exceptions if e.business_key in planted.keys]
    codes = sorted({e.code for e in hits})
    if any(e.severity in ("blocking", "reject") for e in hits):
        return "stopped", codes
    return ("flagged" if hits else "quiet"), codes
