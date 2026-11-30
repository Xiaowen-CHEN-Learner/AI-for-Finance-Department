"""Plant known errors in a clean month, and keep the answer key.

Each function changes the delivered files or reference data the way a real
mistake would, and returns what it did. The workflow under test never sees the
answer key.

Errors made in a source system are followed by a refresh of that system's own
total line, because a system that exports a wrong row also adds it up. Errors
made after the export (rows lost in transit) leave the total line as printed.
"""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from . import company as co
from .dataset import PROFILES

NAMES = {
    "P01": "Invoice exported twice",
    "P02": "Same document number, two amounts",
    "P03": "Amount that cannot be read",
    "P04": "Date typed in the wrong order",
    "P05": "Next month's document in the file",
    "P06": "Account with no mapping",
    "P07": "Client name not in the crosswalk",
    "P08": "Wrong or missing currency",
    "P09": "Rows lost after the total was printed",
    "P10": "Amount does not equal hours times rate",
    "P11": "Invoice keyed twice under a new number",
    "P12": "Intercompany fee booked differently",
    "P13": "Exchange rate typed wrongly",
    "P14": "Last month's exchange rate reused",
    "P15": "Decimal point shifted",
    "P16": "Sign flipped",
    "P17": "Monthly cost not booked",
    "P18": "Superseded budget version delivered",
    "P19": "Cost coded to the wrong valid account",
    "P20": "Billing rate differs from the contract",
    "P21": "Next month's cost dated in this month",
    "P22": "Invoice missing from a file with no total",
}
ORIGIN = {"P09": "in transit", "P13": "reference data", "P14": "reference data", "P18": "reference data"}


@dataclass
class Planted:
    error_id: str
    source_id: str
    keys: list[str]            # an exception must carry one of these keys (empty: any on the source)
    accept: list[str]          # the codes that count as catching it
    detail: str
    variant: str = ""
    name: str = ""
    origin: str = "source system"
    indirect: dict = field(default_factory=dict)   # code -> key: another control the error trips
    seed: str = ""
    used_before: frozenset = frozenset()

    def __post_init__(self):
        self.name = NAMES[self.error_id]
        self.origin = ORIGIN.get(self.error_id, "source system")

    def as_row(self) -> dict:
        return {"error_id": self.error_id, "name": self.name, "origin": self.origin,
                "variant": self.variant, "where": self.source_id, "detail": self.detail,
                "codes_that_count": " ".join(self.accept + sorted(self.indirect))}


@dataclass
class Scenario:
    """One month as delivered: export tables, rates, budget version, and what was planted."""
    books: co.Books
    month: int
    tables: dict
    fx: list[dict]
    budget_version: str = co.APPROVED_BUDGET_VERSION
    planted: list[Planted] = field(default_factory=list)
    used: set = field(default_factory=set)

    @classmethod
    def clean(cls, books: co.Books, month: int) -> "Scenario":
        return cls(books, month, co.build_exports(books, month), co.fx_rows(month))

    def copy(self) -> "Scenario":
        return Scenario(self.books, self.month, copy.deepcopy(self.tables), copy.deepcopy(self.fx),
                        self.budget_version, list(self.planted), set(self.used))


# ----------------------------------------------------------------- helpers

def _profile(table: co.ExportTable) -> dict:
    stem = table.filename.rsplit("_", 1)[0]
    return next(p for p in PROFILES[table.entity]["files"] if p["file"].startswith(stem + "_"))


def _field(table, name):
    return _profile(table)["fields"].get(name)


def _doc(table, row) -> str:
    return row["cells"][_field(table, "doc_no")]


def _key(table, row) -> str:
    return f"{table.entity}|{_doc(table, row)}"


def _is_revenue(table, row) -> bool:
    if table.entity == "HBS-AN":
        return row.get("section") == "REVENUE"
    return table.kind == "sales"


def get_amount(table, row) -> Decimal:
    """The row's amount in management sign: an invoice is positive, a credit negative."""
    cells = row["cells"]
    if table.entity == "HBS-US":
        text = cells["Amount"].replace("$", "").replace(",", "")
        return -Decimal(text.strip("()")) if text.startswith("(") else Decimal(text)
    if table.entity == "HBS-AN":
        value = Decimal(cells["Amount"])
        return -value if _is_revenue(table, row) else value

    def eu(text):
        return Decimal(text.replace(".", "").replace(",", "."))
    if table.kind == "sales":
        return eu(cells["Bedrag"])
    return eu(cells["Debet"]) if cells["Debet"] else -eu(cells["Credit"])


def set_amount(table, row, value: Decimal) -> None:
    value, cells = co.money(value), row["cells"]
    if table.entity == "HBS-US":
        cells["Amount"] = co._us_amount(value)
    elif table.entity == "HBS-AN":
        cells["Amount"] = f"{-value if _is_revenue(table, row) else value:.2f}"
    elif table.kind == "sales":
        cells["Bedrag"] = co._eu_number(value)
    else:
        cells["Debet"] = co._eu_number(value) if value >= 0 else ""
        cells["Credit"] = co._eu_number(-value) if value < 0 else ""


def _set_price(table, row, price: Decimal) -> None:
    name = _field(table, "unit_price")
    row["cells"][name] = co._eu_number(price) if table.entity == "HBS-EU" else f"{price:.2f}"


def _get_price(table, row) -> Decimal | None:
    text = row["cells"].get(_field(table, "unit_price"), "")
    if not text:
        return None
    return Decimal(text.replace(".", "").replace(",", ".")) if table.entity == "HBS-EU" else Decimal(text)


def _get_qty(table, row) -> Decimal | None:
    text = row["cells"].get(_field(table, "quantity"), "").replace(" hrs", "")
    if not text:
        return None
    return Decimal(text.replace(".", "").replace(",", ".")) if table.entity == "HBS-EU" else Decimal(text)


def _set_qty(table, row, qty: Decimal) -> None:
    name, qty = _field(table, "quantity"), qty.quantize(Decimal(1), ROUND_HALF_UP)
    row["cells"][name] = {"HBS-EU": co._eu_number(qty, 0), "HBS-AN": f"{qty} hrs"}.get(table.entity, str(qty))


def _get_date(table, row) -> date:
    text = row["cells"][_field(table, "posting_date")]
    if table.entity == "HBS-AN":
        return date.fromisoformat(text)
    a, b, year = (int(x) for x in text.replace("/", "-").split("-"))
    return date(year, a, b) if table.entity == "HBS-US" else date(year, b, a)


def _set_date(table, row, day: date) -> None:
    pattern = {"HBS-US": "%m/%d/%Y", "HBS-EU": "%d-%m-%Y", "HBS-AN": "%Y-%m-%d"}[table.entity]
    row["cells"][_field(table, "posting_date")] = day.strftime(pattern)


def _next_doc(table, like: str) -> str:
    """The next free number in the same series as ``like``."""
    head = like.rstrip("0123456789")
    width = len(like) - len(head)
    tails = [int(_doc(table, r)[-width:]) for r in table.rows if _doc(table, r)[-width:].isdigit()]
    return f"{head}{max(tails) + 1:0{width}d}"


def _insert_after(table, row, new) -> None:
    table.rows.insert(table.rows.index(row) + 1, new)


class Picker:
    """Random choices that depend only on ``random()``, which is stable across Python versions."""

    def __init__(self, seed):
        self._rng = random.Random(seed)

    def pick(self, items):
        items = list(items)
        if not items:
            raise LookupError("nothing to choose from")
        return items[int(self._rng.random() * len(items))]

    def between(self, low: int, high: int) -> int:
        return low + int(self._rng.random() * (high - low + 1))


def _rows(s: Scenario, want):
    """(table, row, truth record) for every unused data row that passes ``want``."""
    truth = {(r.entity, r.doc_no): r for r in s.books.month(s.month)}
    out = []
    for table in s.tables.values():
        for row in table.rows:
            record = truth.get((table.entity, _doc(table, row)))
            if record is not None and _key(table, row) not in s.used and want(table, row, record):
                out.append((table, row, record))
    return out


AD_HOC_VENDORS = {v for spec in co.AD_HOC.values() for v, _ in spec["vendors"]}
PAYROLL = ("Payroll journal", "Salarisjournaal")


def _vendor_invoice(_table, _row, r) -> bool:
    return r.line == "opex" and r.counterparty not in PAYROLL


def _recurring_invoice(table, row, r) -> bool:
    return _vendor_invoice(table, row, r) and r.counterparty not in AD_HOC_VENDORS \
        and r.description not in ("Annual analytics licence", "Campaign")


def _kind(table, row, r) -> str:
    """What sort of document a row is, for reading the results."""
    if r.line == "revenue":
        return "revenue invoice"
    if r.line == "direct_cost":
        return "delivery invoice"
    if r.counterparty in PAYROLL or _recurring_invoice(table, row, r):
        return "monthly cost"
    return "one-off cost"


def _pattern(r) -> str:
    if r.line == "revenue":
        return f"{r.entity}|{r.client}|{r.service}"
    return f"{r.entity}|{r.local_account}|{r.counterparty}"


def _finish(s: Scenario, table, planted: Planted, refresh: bool = True, touched=()) -> Planted:
    if table is not None and refresh:
        co.refresh_trailer(table)
    s.planted.append(planted)
    s.used.update(planted.keys)
    s.used.update(touched)
    return planted


# ------------------------------------------------------------- the errors

def p01(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda *_: True))
    _insert_after(table, row, copy.deepcopy(row))
    return _finish(s, table, Planted("P01", table.filename, [_key(table, row)], ["DUPLICATE_EXACT"],
                                     f"{_doc(table, row)} appears twice, identical"))


def p02(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.doc_type == "INV" and r.line != "ic_revenue"
                                    and r.line != "ic_expense"))
    twin = copy.deepcopy(row)
    qty, price = _get_qty(table, row), _get_price(table, row)
    if qty is not None and price is not None:
        new_qty = (qty * Decimal("1.10")).quantize(Decimal(1), ROUND_HALF_UP)
        _set_qty(table, twin, new_qty)
        set_amount(table, twin, new_qty * price)
    else:
        set_amount(table, twin, get_amount(table, row) * Decimal("1.10"))
    table.rows.append(twin)
    return _finish(s, table, Planted("P02", table.filename, [_key(table, row)], ["DUPLICATE_CONFLICT"],
                                     f"{_doc(table, row)} appears twice: {get_amount(table, row)} and "
                                     f"{get_amount(table, twin)}"))


def p03(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.line in ("opex", "direct_cost", "revenue")))
    amount = abs(get_amount(table, row))
    variant = rng.pick(["text", "error", "foreign notation"])
    bad = {"text": "TBC", "error": "#VALUE!",          # the last one: another system's way of writing it
           "foreign notation": f"{amount:,.2f} USD" if table.entity != "HBS-US" else co._eu_number(amount)}[variant]
    name = "Debet" if table.filename.startswith("HBS-EU_kosten") else _field(table, "amount")
    row["cells"][name] = bad
    return _finish(s, table, Planted("P03", table.filename, [_key(table, row)],
                                     ["AMOUNT_INVALID", "REQUIRED_MISSING"],
                                     f"{_doc(table, row)} amount reads {bad!r}", variant))


def p04(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.posted.day != r.posted.month))
    day = _get_date(table, row)
    text = {"HBS-US": day.strftime("%d/%m/%Y"), "HBS-EU": day.strftime("%m-%d-%Y"),
            "HBS-AN": day.strftime("%m/%d/%Y")}[table.entity]
    row["cells"][_field(table, "posting_date")] = text
    return _finish(s, table, Planted("P04", table.filename, [_key(table, row)],
                                     ["DATE_AMBIGUOUS", "PERIOD_INELIGIBLE"],
                                     f"{_doc(table, row)} dated {text!r} (was {day.isoformat()})",
                                     "reads as another month" if day.day <= 12 and table.entity != "HBS-AN"
                                     else "not a valid date"))


def p05(s, rng):
    table, row, _r = rng.pick(_rows(s, _recurring_invoice))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    year, month = (co.YEAR, s.month + 1) if s.month < 12 else (co.YEAR + 1, 1)
    _set_date(table, new, date(year, month, rng.between(1, 5)))
    table.rows.append(new)
    return _finish(s, table, Planted("P05", table.filename, [_key(table, new)], ["PERIOD_INELIGIBLE"],
                                     f"{_doc(table, new)} is dated in the next month"))


def p06(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.line in ("opex", "direct_cost")))
    code = {"HBS-US": "69990", "HBS-EU": "4999", "HBS-AN": "MISC"}[table.entity]
    row["cells"][_field(table, "account")] = code
    return _finish(s, table, Planted("P06", table.filename, [_key(table, row)], ["ACCOUNT_UNMAPPED"],
                                     f"{_doc(table, row)} carries account {code}"))


def p07(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue"))
    name = co.CLIENTS[r.client][0]
    variant = rng.pick(["misspelled", "new legal name"])
    bad = name.replace("Client", "Clent") if variant == "misspelled" else name.rsplit(" ", 1)[0] + " Holdings"
    row["cells"][_field(table, "counterparty")] = bad
    return _finish(s, table, Planted("P07", table.filename, [_key(table, row)], ["DIMENSION_INVALID"],
                                     f"{_doc(table, row)} names the client {bad!r}", variant))


def p08(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: t.entity != "HBS-AN" and r.doc_type != "CN"
                                    and r.line in ("opex", "direct_cost", "revenue")))
    variant = rng.pick(["blank", "other currency"])
    name = _field(table, "currency")
    if variant == "blank":
        row["cells"][name] = ""
    else:
        rate = Decimal(co.FX_AVERAGE[s.month])
        factor = rate if table.entity == "HBS-EU" else 1 / rate
        row["cells"][name] = "USD" if table.entity == "HBS-EU" else "EUR"
        price = _get_price(table, row)
        if price is not None:
            _set_price(table, row, co.money(price * factor))
            set_amount(table, row, _get_qty(table, row) * co.money(price * factor))
        else:
            set_amount(table, row, get_amount(table, row) * factor)
    return _finish(s, table, Planted("P08", table.filename, [_key(table, row)],
                                     ["DIMENSION_INVALID", "REQUIRED_MISSING"],
                                     f"{_doc(table, row)} currency reads {row['cells'][name]!r}", variant))


def p09(s, rng):
    table = rng.pick(t for t in s.tables.values() if t.trailer is not None)
    count = rng.between(2, 3)
    candidates = [r for r in table.rows if _key(table, r) not in s.used]
    start = rng.between(0, len(candidates) - count)
    lost = candidates[start:start + count]
    for row in lost:
        table.rows.remove(row)
    return _finish(s, table, Planted("P09", table.filename, [], ["RECON_INCOMPLETE"],
                                     f"{count} rows lost ({', '.join(_doc(table, r) for r in lost)}); "
                                     "the total line still counts them"), refresh=False,
                   touched=[_key(table, r) for r in lost])


def _transpose(amount: Decimal) -> Decimal:
    digits = list(str(int(amount)))
    for i in range(len(digits) - 1):
        if digits[i] != digits[i + 1]:
            digits[i], digits[i + 1] = digits[i + 1], digits[i]
            break
    return Decimal("".join(digits)) + (amount - int(amount))


def p10(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.qty is not None and r.doc_type == "INV"))
    before = get_amount(table, row)
    set_amount(table, row, _transpose(before))
    return _finish(s, table, Planted("P10", table.filename, [_key(table, row)], ["LINE_ARITHMETIC"],
                                     f"{_doc(table, row)} amount {before} keyed as {get_amount(table, row)}"))


def p11(s, rng):
    table, row, _r = rng.pick(_rows(s, _vendor_invoice))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    last = date(co.YEAR, s.month, 28)
    _set_date(table, new, min(_get_date(table, row) + timedelta(days=rng.between(0, 2)), last))
    table.rows.append(new)
    return _finish(s, table, Planted("P11", table.filename, [_key(table, new), _key(table, row)],
                                     ["DUPLICATE_POSSIBLE"],
                                     f"{_doc(table, row)} entered again as {_doc(table, new)}"))


def p12(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "ic_expense"))
    variant = rng.pick(["short by a tenth", "last month's rate", "not booked"])
    if variant == "last month's rate" and (table.entity != "HBS-EU" or s.month == 1):
        variant = "short by a tenth"
    before = get_amount(table, row)
    if variant == "not booked":
        table.rows.remove(row)
        detail = f"{table.entity} did not book the fee ({_doc(table, row)})"
    else:
        after = before * Decimal("0.9") if variant == "short by a tenth" else \
            co.IC_FEE_USD[table.entity] / Decimal(co.FX_AVERAGE[s.month - 1])
        set_amount(table, row, after)
        detail = f"{_doc(table, row)} booked at {get_amount(table, row)} instead of {before}"
    return _finish(s, table, Planted("P12", "intercompany", [f"HBS-US>{r.entity}"], ["IC_MISMATCH"],
                                     detail, variant), touched=[_key(table, row)])


def _rate_row(s: Scenario, month: int | None = None) -> dict:
    wanted = f"FX-EURUSD-{co.period_label(month or s.month)}-AVE"
    return next(row for row in s.fx if row["rate_id"] == wanted)


def p13(s, rng):
    row = _rate_row(s)
    good = Decimal(row["rate"])
    variant = rng.pick(["inverse", "decimal slip", "digits swapped"])
    text = str(good)                                     # for example 1.0520
    swapped = text[:3] + text[4] + text[3] + text[5:]    # 1.0250
    if Decimal(swapped) == good:
        swapped = text[:4] + text[5] + text[4]
    bad = {"inverse": str((1 / good).quantize(Decimal("0.0001"))),
           "decimal slip": str(good * 10).rstrip("0"), "digits swapped": swapped}[variant]
    if Decimal(bad) == good:
        variant, bad = "inverse", str((1 / good).quantize(Decimal("0.0001")))
    row["rate"] = bad
    return _finish(s, None, Planted("P13", "fx_rates.csv", [row["rate_id"]], ["FX_RATE_IMPLAUSIBLE"],
                                    f"Average rate {good} entered as {bad}", variant,
                                    indirect={"IC_MISMATCH": "HBS-US>HBS-EU"}))


def p14(s, _rng):
    row, before = _rate_row(s), _rate_row(s, s.month - 1)
    good, row["rate"] = row["rate"], before["rate"]
    return _finish(s, None, Planted("P14", "fx_rates.csv", [row["rate_id"]], ["FX_RATE_STALE"],
                                    f"Average rate {good} left at last month's {row['rate']}",
                                    indirect={"IC_MISMATCH": "HBS-US>HBS-EU"}))


def p15(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "opex"))
    variant = rng.pick(["x100", "x10", "/10"])
    before = get_amount(table, row)
    set_amount(table, row, before * {"x100": 100, "x10": 10, "/10": Decimal("0.1")}[variant])
    return _finish(s, table, Planted("P15", table.filename, [_key(table, row)], ["OUTLIER_AMOUNT"],
                                     f"{_doc(table, row)} amount {before} keyed as {get_amount(table, row)}",
                                     f"{variant} on a {_kind(table, row, r)}"))


def p16(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.doc_type != "CN" and r.line in
                                   ("opex", "direct_cost", "revenue")))
    before = get_amount(table, row)
    set_amount(table, row, -before)
    return _finish(s, table, Planted("P16", table.filename, [_key(table, row)],
                                     ["SIGN_CONVENTION", "OUTLIER_AMOUNT", "LINE_ARITHMETIC"],
                                     f"{_doc(table, row)} amount {before} exported as {-before}",
                                     ("file states the document type" if _field(table, "doc_type")
                                      else "file has no document type") + f"; {_kind(table, row, r)}"))


FIXED = {(e, v, d) for e, items in co.OPEX.items() for _l, v, d, _day, _b, kind in items if kind == "fixed"}


def _monthly(_table, _row, r) -> bool:
    return (r.entity, r.counterparty, r.description) in FIXED


def p17(s, rng):
    table, row, r = rng.pick(_rows(s, _monthly))
    table.rows.remove(row)
    return _finish(s, table, Planted("P17", f"{r.entity} ledger", [_pattern(r)], ["RECURRING_MISSING"],
                                     f"{r.description} ({r.counterparty}, {r.amount}) is not in "
                                     f"{table.filename}"), touched=[_key(table, row)])


def p18(s, _rng):
    s.budget_version = "v1"
    return _finish(s, None, Planted("P18", "budget_FY2027.csv", ["version"], ["BUDGET_VERSION"],
                                    "Budget file holds the superseded v1, not the approved v2"))


def p19(s, rng):
    table, row, r = rng.pick(_rows(s, _vendor_invoice))
    name = _field(table, "account")
    choices = sorted(code for code, group in co.LOCAL_ACCOUNTS[r.entity].items()
                     if co.ACCOUNTS[group][1] == "opex" and group != r.account)
    row["cells"][name] = rng.pick(choices)
    return _finish(s, table, Planted("P19", f"{r.entity} ledger", [_pattern(r)], ["RECURRING_MISSING"],
                                     f"{_doc(table, row)} ({r.counterparty}) coded to {row['cells'][name]} "
                                     f"instead of {r.local_account}",
                                     "monthly document" if _recurring_invoice(table, row, r)
                                     else "one-off document"), touched=[_key(table, row)])


def p20(s, rng):
    table, row, _r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue" and r.doc_type == "INV"))
    variant = rng.pick(["-2%", "+2%", "-5%", "+8%"])
    price = _get_price(table, row)
    new = co.money(price * (1 + Decimal(variant.rstrip("%")) / 100))
    _set_price(table, row, new)
    set_amount(table, row, _get_qty(table, row) * new)
    return _finish(s, table, Planted("P20", table.filename, [_key(table, row)], ["RATE_CARD_DEVIATION"],
                                     f"{_doc(table, row)} billed at {new} instead of {price}", variant))


def p21(s, rng):
    table, row, r = rng.pick(_rows(s, _recurring_invoice))
    new = copy.deepcopy(row)
    new["cells"][_field(table, "doc_no")] = _next_doc(table, _doc(table, row))
    _set_date(table, new, co.workday(s.month, rng.between(27, 30)))
    later = [x for x in s.books.records if x.period == co.period_label(s.month + 1)
             and (x.entity, x.local_account, x.counterparty, x.description) ==
             (r.entity, r.local_account, r.counterparty, r.description)] if s.month < 12 else []
    set_amount(table, new, later[0].amount if later else r.amount)
    table.rows.append(new)
    return _finish(s, table, Planted("P21", table.filename, [_key(table, new)],
                                     ["DUPLICATE_POSSIBLE", "OUTLIER_AMOUNT"],
                                     f"{_doc(table, new)}: next month's {r.description} "
                                     f"({r.counterparty}) dated {_get_date(table, new).isoformat()}"))


def p22(s, rng):
    table, row, r = rng.pick(_rows(s, lambda t, row, r: r.line == "revenue" and t.trailer is None))
    table.rows.remove(row)
    first = min(int(x.period[-2:]) for x in s.books.records if x.client == r.client)
    return _finish(s, table, Planted("P22", f"{r.entity} ledger", [_pattern(r)], ["RECURRING_MISSING"],
                                     f"Invoice {r.doc_no} ({r.amount}) is not in {table.filename}",
                                     "client billed for six months or more" if s.month - first >= 6
                                     else "client billed for under six months"),
                   touched=[_key(table, row)])


CATALOG = {f"P{n:02d}": fn for n, fn in enumerate(
    [p01, p02, p03, p04, p05, p06, p07, p08, p09, p10, p11, p12, p13, p14, p15, p16, p17, p18, p19,
     p20, p21, p22], start=1)}


def fingerprint(scenario: Scenario) -> tuple:
    """Everything a run would read from the scenario, as one comparable value."""
    return (tuple(co.render(t) for t in scenario.tables.values()),
            tuple(tuple(sorted(r.items())) for r in scenario.fx), scenario.budget_version)


def plant(scenario: Scenario, error_id: str, seed) -> Planted:
    """Plant one error in the scenario. The same seed and the same used rows plant the same error."""
    before, state = frozenset(scenario.used), fingerprint(scenario)
    planted = CATALOG[error_id](scenario, Picker(f"{seed}-{error_id}"))
    if fingerprint(scenario) == state:
        raise AssertionError(f"{error_id} with seed {seed} changed nothing")
    planted.seed, planted.used_before = str(seed), before
    return planted


def replant(clean: Scenario, planted: list[Planted]) -> Scenario:
    """A fresh scenario that carries only the given errors, each exactly as first planted."""
    scenario = clean.copy()
    for item in planted:
        scenario.used = set(item.used_before)
        plant(scenario, item.error_id, item.seed)
    return scenario


def outcome(planted: Planted, exceptions) -> tuple[str, list[str]]:
    """stopped: kept out of the numbers. flagged: on the review list. missed: nothing points at it.

    An exception counts only if it carries the planted item's key and one of the codes
    that fit the error. ``indirect`` lists another control the error is known to trip:
    a wrong exchange rate, for example, breaks the intercompany match.
    """
    hits = [e for e in exceptions if
            (e.code in planted.accept and
             (e.business_key in planted.keys if planted.keys else e.source_id == planted.source_id))
            or planted.indirect.get(e.code) == e.business_key]
    codes = sorted({e.code for e in hits})
    if any(e.severity in ("blocking", "reject") for e in hits):
        return "stopped", codes
    return ("flagged" if hits else "missed"), codes
