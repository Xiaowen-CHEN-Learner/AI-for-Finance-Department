"""Harbor Business Services: a fictional three-entity services group.

Everything in this module is synthetic. The generator is deterministic: the
same seed always produces the same books. It builds

* the truth: one clean record per document for every month of 2027;
* the budget (approved v2 and a superseded v1) and the FX table;
* each entity's month-end export, in that entity's own layout.

The exports are deliberately inconsistent with each other. That is the point:
the close has to align them before anything can be added up.
"""
from __future__ import annotations

import calendar
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
YEAR = 2027
GROUP_CURRENCY = "USD"
BUDGET_FX = Decimal("1.1000")          # USD per 1 EUR, fixed for the budget
APPROVED_BUDGET_VERSION = "v2"
TARGET_EBITDA_MARGIN = Decimal("0.20")  # a management target, kept apart from the forecast


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def period_label(month: int) -> str:
    return f"{YEAR}-{month:02d}"


ENTITIES = {
    "HBS-US": {"name": "Harbor Business Services Inc.", "currency": "USD", "region": "North America"},
    "HBS-AN": {"name": "Harbor Analytics LLC", "currency": "USD", "region": "North America"},
    "HBS-EU": {"name": "Harbor Business Services Europe B.V.", "currency": "EUR", "region": "Europe"},
}

# group account -> (name, report line, department)
ACCOUNTS = {
    "4000": ("Revenue: Advisory", "revenue", ""),
    "4010": ("Revenue: Analytics", "revenue", ""),
    "4900": ("Intercompany management fee income", "ic_revenue", ""),
    "5000": ("Delivery cost", "direct_cost", "Delivery"),
    "6100": ("Sales", "opex", "Sales"),
    "6200": ("Finance", "opex", "Finance"),
    "6300": ("People", "opex", "People"),
    "6400": ("IT", "opex", "IT"),
    "6500": ("Management", "opex", "Management"),
    "6900": ("Intercompany management fee expense", "ic_expense", "Management"),
}
SERVICE_ACCOUNT = {"Advisory": "4000", "Analytics": "4010"}
DEPARTMENTS = ["Sales", "Finance", "People", "IT", "Management"]

# Each entity keeps its own chart of accounts. local code -> group account
LOCAL_ACCOUNTS = {
    "HBS-US": {"50100": "5000", "61000": "6100", "61500": "6100", "62000": "6200",
               "62500": "6200", "63000": "6300", "63500": "6300", "64000": "6400",
               "64500": "6400", "65000": "6500", "65500": "6500"},
    "HBS-AN": {"REV-ANL": "4010", "DELIV": "5000", "PAY-SAL": "6100", "MKT": "6100",
               "PAY-FIN": "6200", "FEES": "6200", "PAY-PPL": "6300", "RECRUIT": "6300",
               "PAY-IT": "6400", "SOFTWARE": "6400", "PAY-MGT": "6500", "RENT": "6500",
               "OFFICE": "6500", "IC-FEE": "6900"},
    "HBS-EU": {"7000": "5000", "4100": "6100", "4150": "6100", "4200": "6200",
               "4250": "6200", "4300": "6300", "4350": "6300", "4400": "6400",
               "4450": "6400", "4500": "6500", "4550": "6500", "4900": "6900"},
}

# client id -> (display name, entity, segment, [(service, budget hours a month, budget rate)])
CLIENTS = {
    "C-01": ("Client 01 Retail Co", "HBS-US", "Retail", [("Advisory", 380, "210")]),
    "C-02": ("Client 02 Technology Co", "HBS-US", "Technology", [("Advisory", 320, "220")]),
    "C-03": ("Client 03 Healthcare Co", "HBS-US", "Healthcare", [("Advisory", 280, "205")]),
    "C-04": ("Client 04 Industrial Co", "HBS-US", "Industrial", [("Advisory", 250, "200")]),
    "C-05": ("Client 05 Retail Co", "HBS-US", "Retail", [("Advisory", 220, "215")]),
    "C-06": ("Client 06 Technology Inc", "HBS-AN", "Technology", [("Analytics", 300, "185")]),
    "C-07": ("Client 07 Healthcare Inc", "HBS-AN", "Healthcare", [("Analytics", 250, "175")]),
    "C-08": ("Client 08 Technology Inc", "HBS-AN", "Technology", [("Analytics", 220, "190")]),
    "C-09": ("Client 09 Industrial Inc", "HBS-AN", "Industrial", [("Analytics", 180, "170")]),
    "C-10": ("Client 10 Retail B.V.", "HBS-EU", "Retail", [("Advisory", 220, "190")]),
    "C-11": ("Client 11 Technology B.V.", "HBS-EU", "Technology",
             [("Advisory", 200, "195"), ("Analytics", 150, "160")]),
    "C-12": ("Client 12 Healthcare B.V.", "HBS-EU", "Healthcare", [("Advisory", 180, "185")]),
    "C-13": ("Client 13 Industrial B.V.", "HBS-EU", "Industrial", [("Analytics", 160, "155")]),
    "C-14": ("Client 14 Technology B.V.", "HBS-EU", "Technology", []),  # won in May; not budgeted
}
NEW_CLIENT = ("C-14", "Analytics", 140, "158", 5)   # client, service, hours, rate, first month

SEASON = {1: "0.96", 2: "0.98", 3: "1.03", 4: "1.02", 5: "1.02", 6: "1.00",
          7: "0.94", 8: "0.90", 9: "1.03", 10: "1.05", 11: "1.04", 12: "0.93"}
FX_AVERAGE = {1: "1.0950", 2: "1.0900", 3: "1.0840", 4: "1.0790", 5: "1.0820", 6: "1.0740",
              7: "1.0660", 8: "1.0600", 9: "1.0520", 10: "1.0470", 11: "1.0550", 12: "1.0490"}
FX_CLOSING = {1: "1.0930", 2: "1.0870", 3: "1.0810", 4: "1.0800", 5: "1.0780", 6: "1.0700",
              7: "1.0630", 8: "1.0560", 9: "1.0490", 10: "1.0510", 11: "1.0520", 12: "1.0450"}

# Delivery: budget cost per delivery hour (local currency) and the two suppliers
DELIVERY = {
    "HBS-US": {"rate": "96", "account": "50100", "suppliers": ["Vendor 11 Delivery", "Vendor 12 Delivery"]},
    "HBS-AN": {"rate": "88", "account": "DELIV", "suppliers": ["Vendor 31 Delivery", "Vendor 32 Delivery"]},
    "HBS-EU": {"rate": "84", "account": "7000", "suppliers": ["Leverancier 51 Inhuur", "Leverancier 52 Inhuur"]},
}

# Overheads: (local account, vendor, description, day of month, monthly budget, behaviour)
# behaviour: fixed = same amount every month; noisy = +/-3%; lumpy = 0.4x to 1.8x
OPEX = {
    "HBS-US": [
        ("61000", "Payroll journal", "Sales payroll", 25, "21000", "fixed"),
        ("61500", "Vendor 21 Marketing", "Marketing agency retainer", 12, "4500", "noisy"),
        ("61500", "Vendor 22 Travel", "Sales travel", 20, "2500", "noisy"),
        ("62000", "Payroll journal", "Finance payroll", 25, "17000", "fixed"),
        ("62500", "Vendor 23 Accounting", "Bookkeeping and audit support", 18, "5000", "noisy"),
        ("63000", "Payroll journal", "People payroll", 25, "9000", "fixed"),
        ("63500", "Vendor 24 Recruiting", "Recruiting fees", 22, "3000", "lumpy"),
        ("64000", "Payroll journal", "IT payroll", 25, "9500", "fixed"),
        ("64500", "Vendor 25 Cloud", "Cloud platform subscription", 5, "6000", "fixed"),
        ("64500", "Vendor 26 Software", "Productivity software subscription", 5, "2500", "fixed"),
        ("65000", "Payroll journal", "Management payroll", 25, "20000", "fixed"),
        ("65500", "Vendor 27 Property", "Office rent", 1, "8000", "fixed"),
        ("65500", "Vendor 28 Insurance", "Business insurance", 3, "2000", "fixed"),
    ],
    "HBS-AN": [
        ("PAY-SAL", "Payroll journal", "Sales payroll", 25, "9000", "fixed"),
        ("MKT", "Vendor 41 Marketing", "Marketing programmes", 14, "3000", "noisy"),
        ("PAY-FIN", "Payroll journal", "Finance payroll", 25, "4500", "fixed"),
        ("FEES", "Vendor 42 Bookkeeping", "External bookkeeper", 19, "1500", "noisy"),
        ("PAY-PPL", "Payroll journal", "People payroll", 25, "3000", "fixed"),
        ("RECRUIT", "Vendor 43 Recruiting", "Recruiting fees", 21, "1000", "lumpy"),
        ("PAY-IT", "Payroll journal", "IT payroll", 25, "4000", "fixed"),
        # Two genuine subscriptions from one vendor, same day, same amount.
        ("SOFTWARE", "Vendor 44 Data Tools", "Analytics tooling subscription", 6, "2000", "fixed"),
        ("SOFTWARE", "Vendor 44 Data Tools", "Data warehouse subscription", 6, "2000", "fixed"),
        ("PAY-MGT", "Payroll journal", "Management payroll", 25, "6500", "fixed"),
        ("RENT", "Vendor 46 Property", "Office rent", 1, "3500", "fixed"),
    ],
    "HBS-EU": [
        ("4100", "Salarisjournaal", "Lonen verkoop", 25, "10500", "fixed"),
        ("4150", "Leverancier 61 Marketing", "Marketingbureau", 13, "3500", "noisy"),
        ("4200", "Salarisjournaal", "Lonen finance", 25, "7000", "fixed"),
        ("4250", "Leverancier 62 Accountant", "Accountantskosten", 17, "2000", "noisy"),
        ("4300", "Salarisjournaal", "Lonen HR", 25, "3800", "fixed"),
        ("4350", "Leverancier 63 Werving", "Wervingskosten", 23, "1200", "lumpy"),
        ("4400", "Salarisjournaal", "Lonen IT", 25, "3500", "fixed"),
        ("4450", "Leverancier 64 Software", "Softwareabonnement", 4, "3500", "fixed"),
        ("4500", "Salarisjournaal", "Lonen management", 25, "7500", "fixed"),
        ("4550", "Leverancier 65 Vastgoed", "Huur kantoor", 1, "4500", "fixed"),
    ],
}
# One-off documents that do not recur: (local account, monthly allowance in the budget).
# Each month every account gets 0, 1 or 2 of them, from a vendor drawn from the pool.
AD_HOC = {
    "HBS-US": {"accounts": [("61500", "2000"), ("62500", "1500"), ("63500", "1000"),
                            ("64500", "1500"), ("65500", "2000")],
               "vendors": [("Vendor 71 Travel", "Travel"), ("Vendor 72 Training", "Training course"),
                           ("Vendor 73 Legal", "Legal advice"), ("Vendor 74 Equipment", "Equipment"),
                           ("Vendor 75 Events", "Event"), ("Vendor 76 Courier", "Courier"),
                           ("Vendor 77 Research", "Market research"), ("Vendor 78 Catering", "Catering")]},
    "HBS-AN": {"accounts": [("MKT", "800"), ("FEES", "600"), ("RECRUIT", "400"),
                            ("SOFTWARE", "700"), ("OFFICE", "500")],
               "vendors": [("Vendor 81 Travel", "Travel"), ("Vendor 82 Training", "Training course"),
                           ("Vendor 83 Legal", "Legal advice"), ("Vendor 84 Equipment", "Equipment"),
                           ("Vendor 85 Events", "Event"), ("Vendor 86 Courier", "Courier")]},
    "HBS-EU": {"accounts": [("4150", "900"), ("4250", "700"), ("4350", "500"),
                            ("4450", "700"), ("4550", "800")],
               "vendors": [("Leverancier 91 Reizen", "Reiskosten"), ("Leverancier 92 Opleiding", "Opleiding"),
                           ("Leverancier 93 Juridisch", "Juridisch advies"),
                           ("Leverancier 94 Apparatuur", "Apparatuur"),
                           ("Leverancier 95 Evenementen", "Evenement"),
                           ("Leverancier 96 Koerier", "Koerier")]},
}
IC_FEE_USD = {"HBS-AN": Decimal("9000"), "HBS-EU": Decimal("11000")}   # charged by HBS-US each month
IC_LOCAL_ACCOUNT = {"HBS-AN": "IC-FEE", "HBS-EU": "4900"}


# What the business told Finance about the year. Commentary may state a cause only by
# citing one of these notes; anything else has to be offered as a question, not a cause.
# (note id, first month it applies, role that gave it, subject, note, words a sentence citing it must use)
NOTES = [
    ("N01", 3, "Account owner", "Client 02", "Scope extended from March under a signed change order.", ["Client 02"]),
    ("N02", 4, "Account owner", "Client 06 and Client 08", "Rates rose 5% at the April renewal.", ["Client 06", "Client 08"]),
    ("N03", 1, "Account owner", "Client 10", "A 4% discount on the rate card was agreed for the year.", ["Client 10"]),
    ("N04", 5, "Account owner", "Client 14", "New client from May. Not in the budget.", ["Client 14"]),
    ("N05", 6, "Account owner", "Client 07", "The client has asked for fewer hours since June.", ["Client 07"]),
    ("N06", 7, "Account owner", "Client 01", "The client reduced the scope of work from July. No end date given.", ["Client 01"]),
    ("N07", 7, "Delivery lead, Europe", "Delivery suppliers", "Both European suppliers raised hourly rates 4% from July.", ["supplier", "suppliers", "delivery rate"]),
    ("N08", 7, "Office manager, Europe", "Office rent", "Rent stepped up from July under the lease.", ["rent"]),
    ("N09", 7, "Controller", "Finance team", "A finance role budgeted from January was filled in July.", ["role", "hire"]),
    ("N10", 9, "Delivery lead, North America", "Delivery hours", "A fixed-scope project overran in September. Cause under review.", ["overrun", "overran", "delivery hours"]),
    ("N11", 9, "Head of IT", "Analytics licence", "Annual licence invoiced in September. The budget spreads IT cost evenly.", ["licence"]),
    ("N12", 9, "Head of Sales", "Campaign", "A marketing campaign ran in March and again in September.", ["campaign"]),
    ("N13", 11, "Account owner", "Client 08", "A new project started in November.", ["Client 08"]),
    ("N14", 12, "Account owner", "Client 12", "The client paused work for part of December.", ["Client 12"]),
]


def notes_rows(month: int) -> list[dict]:
    """The notes Finance holds at a given month end."""
    return [{"note_id": i, "from_month": period_label(start), "given_by": role, "subject": subject,
             "note": text, "must_mention": " | ".join(words),
             "status": "synthetic; stated by the business, not verified by Finance"}
            for i, start, role, subject, text, words in NOTES if start <= month]


@dataclass
class Record:
    """One document line in the group's books, in the entity's own currency.

    ``amount`` is in management sign: revenue and costs are both positive in
    the normal case, and a credit note is negative.
    """
    period: str
    entity: str
    line: str             # revenue | direct_cost | opex | ic_revenue | ic_expense
    account: str          # group account
    local_account: str
    department: str
    client: str
    service: str
    counterparty: str
    partner: str          # the other entity, for intercompany lines
    doc_no: str
    doc_type: str         # INV | CN | JNL
    posted: date
    qty: Decimal | None
    price: Decimal | None
    amount: Decimal
    currency: str
    description: str


def workday(month: int, day: int) -> date:
    """The given day of the month, moved to a weekday inside the same month."""
    last = calendar.monthrange(YEAR, month)[1]
    current = date(YEAR, month, min(day, last))
    step = timedelta(days=1)
    while current.weekday() >= 5:
        current += step
        if current.month != month:           # ran off the end: walk back instead
            current -= step
            while current.weekday() >= 5:
                current -= step
            break
    return current


# ---------------------------------------------------------------- the story

def _volume_factor(client: str, month: int) -> Decimal:
    """What happened to demand in 2027, relative to the budget."""
    if client == "C-01" and month >= 7:      # scope reduction from July
        return Decimal("0.60")
    if client == "C-02" and month >= 3:      # expansion from March
        return Decimal("1.08")
    if client == "C-07" and month >= 6:      # lower demand from June
        return Decimal("0.90")
    if client == "C-12" and month == 12:     # December pause (unknown at the September close)
        return Decimal("0.50")
    return Decimal(1)


def _price_factor(client: str, month: int) -> Decimal:
    if client in ("C-06", "C-08") and month >= 4:   # 5% uplift on renewal in April
        return Decimal("1.05")
    if client == "C-10":                              # 4% discount agreed for the year
        return Decimal("0.96")
    return Decimal(1)


def _efficiency(entity: str, month: int) -> Decimal:
    """Delivery hours used per billable hour. The budget assumes 1.00."""
    if entity == "HBS-US":
        return Decimal("1.06") if month == 9 else Decimal("1.02")
    return Decimal("1.01") if entity == "HBS-EU" else Decimal("1.00")


def _delivery_rate(entity: str, month: int) -> Decimal:
    rate = Decimal(DELIVERY[entity]["rate"])
    if entity == "HBS-EU" and month >= 7:    # supplier price increase from July
        rate = money(rate * Decimal("1.04"))
    return rate


def contract_rate(client: str, service: str, month: int) -> Decimal | None:
    """The rate card in force for a client and service in a month."""
    if client == NEW_CLIENT[0]:
        return Decimal(NEW_CLIENT[3]) if month >= NEW_CLIENT[4] else None
    for name, _hours, rate in CLIENTS[client][3]:
        if name == service:
            return money(Decimal(rate) * _price_factor(client, month))
    return None


def budget_hours(client: str, service: str, month: int) -> int:
    for name, hours, _rate in CLIENTS[client][3]:
        if name == service:
            return int((Decimal(hours) * Decimal(SEASON[month])).quantize(Decimal(1), ROUND_HALF_UP))
    return 0


class Books:
    """The truth for one seed: every document of 2027, plus budget and FX."""

    def __init__(self, seed: int = 2027):
        self.seed = seed
        self._rng = random.Random(seed)
        self.records: list[Record] = []
        for month in range(1, 13):
            self.records.extend(self._month(month))

    def _noise(self, spread: float) -> Decimal:
        value = 1 + (self._rng.random() * 2 - 1) * spread
        return Decimal(str(round(value, 4)))

    def _month(self, month: int) -> list[Record]:
        period, yymm = period_label(month), f"27{month:02d}"
        out: list[Record] = []
        billable = {entity: 0 for entity in ENTITIES}
        counters = {entity: 0 for entity in ENTITIES}

        def sales_no(entity: str) -> str:
            counters[entity] += 1
            prefix = {"HBS-US": "SI-", "HBS-AN": "R", "HBS-EU": "F"}[entity]
            return f"{prefix}{yymm}-{counters[entity]:03d}" if entity == "HBS-US" else \
                f"{prefix}{yymm}{counters[entity]:03d}"

        # Revenue: two invoices a month for each client and service.
        lines = [(cid, service) for cid, c in CLIENTS.items() for service, _h, _r in c[3]]
        if month >= NEW_CLIENT[4]:
            lines.append((NEW_CLIENT[0], NEW_CLIENT[1]))
        for cid, service in lines:
            name, entity, _segment, _plan = CLIENTS[cid]
            if cid == NEW_CLIENT[0]:
                base = Decimal(NEW_CLIENT[2]) * Decimal(SEASON[month])
            else:
                base = Decimal(budget_hours(cid, service, month))
            hours = int((base * _volume_factor(cid, month) * self._noise(0.05))
                        .quantize(Decimal(1), ROUND_HALF_UP))
            if cid == "C-08" and month >= 11:     # project won in November
                hours += 120
            rate = contract_rate(cid, service, month)
            first = int((Decimal(hours) * Decimal("0.48")).quantize(Decimal(1), ROUND_HALF_UP))
            for part, day in ((first, 15), (hours - first, 31)):
                out.append(Record(period, entity, "revenue", SERVICE_ACCOUNT[service],
                                  "REV-ANL" if entity == "HBS-AN" else "", "", cid, service, name, "",
                                  sales_no(entity), "INV", workday(month, day), Decimal(part), rate,
                                  money(part * rate), ENTITIES[entity]["currency"],
                                  f"{service} services"))
            billable[entity] += hours
        if month == 9:   # a genuine credit note
            rate = contract_rate("C-03", "Advisory", month)
            out.append(Record(period, "HBS-US", "revenue", "4000", "", "", "C-03", "Advisory",
                              CLIENTS["C-03"][0], "", sales_no("HBS-US"), "CN", workday(month, 24),
                              Decimal(-12), rate, money(-12 * rate), "USD",
                              "Credit for hours billed in error"))
            billable["HBS-US"] -= 12

        # Intercompany management fee, invoiced in USD by the parent.
        fee_refs = {}
        for partner, fee in IC_FEE_USD.items():
            ref = sales_no("HBS-US")
            fee_refs[partner] = ref
            out.append(Record(period, "HBS-US", "ic_revenue", "4900", "", "", "", "",
                              ENTITIES[partner]["name"], partner, ref, "INV", workday(month, 31),
                              None, None, fee, "USD", "Management fee"))

        for entity in ENTITIES:
            currency = ENTITIES[entity]["currency"]
            bill_prefix = {"HBS-US": "AP-", "HBS-AN": "B", "HBS-EU": "K"}[entity]
            pay_prefix = {"HBS-US": "PJ-", "HBS-AN": "P", "HBS-EU": "S"}[entity]
            seq = [0]

            def bill_no(payroll: bool = False) -> str:
                seq[0] += 1
                prefix = pay_prefix if payroll else bill_prefix
                return f"{prefix}{yymm}-{seq[0]:03d}" if entity == "HBS-US" else \
                    f"{prefix}{yymm}{seq[0]:03d}"

            # Delivery: two suppliers, two invoices each, hours x rate.
            total = int((Decimal(billable[entity]) * _efficiency(entity, month) * self._noise(0.01))
                        .quantize(Decimal(1), ROUND_HALF_UP))
            rate = _delivery_rate(entity, month)
            share_a = int((Decimal(total) * Decimal("0.60")).quantize(Decimal(1), ROUND_HALF_UP))
            for supplier, hours in zip(DELIVERY[entity]["suppliers"], (share_a, total - share_a)):
                half = hours // 2
                for part, day in ((half, 16), (hours - half, 30)):
                    out.append(Record(period, entity, "direct_cost", "5000",
                                      DELIVERY[entity]["account"], "Delivery", "", "", supplier, "",
                                      bill_no(), "INV", workday(month, day), Decimal(part), rate,
                                      money(part * rate), currency,
                                      "Inhuur uren" if entity == "HBS-EU" else "Delivery hours"))

            # Overheads.
            for local, vendor, text, day, budget, behaviour in OPEX[entity]:
                amount = Decimal(budget)
                if behaviour == "noisy":
                    amount = money(amount * self._noise(0.03))
                elif behaviour == "lumpy":
                    amount = money(amount * Decimal(str(round(0.4 + self._rng.random() * 1.4, 3))))
                if entity == "HBS-US" and local == "62000" and month <= 6:
                    amount -= 4000                       # an open finance role, filled in July
                if entity == "HBS-EU" and local == "4550" and month >= 7:
                    amount += 1500                       # rent step-up from July
                payroll = vendor in ("Payroll journal", "Salarisjournaal")
                group = LOCAL_ACCOUNTS[entity][local]
                out.append(Record(period, entity, "opex", group, local, ACCOUNTS[group][2], "", "",
                                  vendor, "", bill_no(payroll), "JNL" if payroll else "INV",
                                  workday(month, day), None, None, money(amount), currency, text))
            if entity == "HBS-US" and month == 9:        # one-off annual licence
                out.append(Record(period, entity, "opex", "6400", "64500", "IT", "", "",
                                  "Vendor 29 Licensing", "", bill_no(), "INV", workday(month, 9),
                                  None, None, Decimal("24000.00"), currency, "Annual analytics licence"))
            if entity == "HBS-AN" and month in (3, 9):   # campaign months
                out.append(Record(period, entity, "opex", "6100", "MKT", "Sales", "", "",
                                  "Vendor 41 Marketing", "", bill_no(), "INV", workday(month, 27),
                                  None, None, Decimal("6000.00"), currency, "Campaign"))

            for local, allowance in AD_HOC[entity]["accounts"]:
                count = (0, 1, 1, 2)[int(self._rng.random() * 4)]
                for _ in range(count):
                    pool = AD_HOC[entity]["vendors"]
                    vendor, text = pool[int(self._rng.random() * len(pool))]
                    factor = Decimal(str(round(0.4 + self._rng.random() * 1.2, 3)))
                    day = 2 + int(self._rng.random() * 26)
                    group = LOCAL_ACCOUNTS[entity][local]
                    out.append(Record(period, entity, "opex", group, local, ACCOUNTS[group][2], "", "",
                                      vendor, "", bill_no(), "INV", workday(month, day), None, None,
                                      money(Decimal(allowance) * factor), currency, text))

            # The subsidiaries book the parent's management fee.
            if entity in IC_FEE_USD:
                fee = IC_FEE_USD[entity]
                local_amount = fee if currency == "USD" else money(fee / Decimal(FX_AVERAGE[month]))
                out.append(Record(period, entity, "ic_expense", "6900", IC_LOCAL_ACCOUNT[entity],
                                  "Management", "", "", ENTITIES["HBS-US"]["name"], "HBS-US",
                                  bill_no(), "INV", workday(month, 31), None, None, local_amount,
                                  currency, f"Management fee ref {fee_refs[entity]}"))
        return out

    def month(self, month: int) -> list[Record]:
        label = period_label(month)
        return [r for r in self.records if r.period == label]


# ------------------------------------------------------------ budget and FX

def budget_rows(version: str = APPROVED_BUDGET_VERSION) -> list[dict]:
    """The FY2027 budget, in each entity's currency. v1 is the superseded draft."""
    hours_scale = Decimal("0.97") if version == "v1" else Decimal(1)
    cost_scale = Decimal("1.02") if version == "v1" else Decimal(1)
    rows = []
    for month in range(1, 13):
        period = period_label(month)
        billable = {entity: 0 for entity in ENTITIES}
        for cid, (_name, entity, _segment, plan) in CLIENTS.items():
            for service, _hours, rate in plan:
                hours = int((budget_hours(cid, service, month) * hours_scale)
                            .quantize(Decimal(1), ROUND_HALF_UP))
                billable[entity] += hours
                rows.append({"version": version, "entity_id": entity, "period": period,
                             "line": "revenue", "group_account": SERVICE_ACCOUNT[service],
                             "department": "", "client_id": cid, "service_type": service,
                             "hours": str(hours), "rate": rate,
                             "amount": str(money(hours * Decimal(rate))),
                             "currency": ENTITIES[entity]["currency"]})
        for entity in ENTITIES:
            currency = ENTITIES[entity]["currency"]
            rate = Decimal(DELIVERY[entity]["rate"])
            rows.append({"version": version, "entity_id": entity, "period": period,
                         "line": "direct_cost", "group_account": "5000", "department": "Delivery",
                         "client_id": "", "service_type": "", "hours": str(billable[entity]),
                         "rate": str(rate), "amount": str(money(billable[entity] * rate)),
                         "currency": currency})
            by_account: dict[str, Decimal] = {}
            for local, _vendor, _text, _day, budget, _behaviour in OPEX[entity]:
                group = LOCAL_ACCOUNTS[entity][local]
                by_account[group] = by_account.get(group, Decimal(0)) + Decimal(budget) * cost_scale
            for local, allowance in AD_HOC[entity]["accounts"]:
                group = LOCAL_ACCOUNTS[entity][local]
                by_account[group] = by_account.get(group, Decimal(0)) + Decimal(allowance) * cost_scale
            for group, amount in sorted(by_account.items()):
                rows.append({"version": version, "entity_id": entity, "period": period,
                             "line": "opex", "group_account": group,
                             "department": ACCOUNTS[group][2], "client_id": "", "service_type": "",
                             "hours": "", "rate": "", "amount": str(money(amount)),
                             "currency": currency})
            if entity in IC_FEE_USD:     # budgeted at the budget rate
                fee = IC_FEE_USD[entity]
                local_fee = fee if currency == "USD" else money(fee / BUDGET_FX)
                rows.append({"version": version, "entity_id": entity, "period": period,
                             "line": "ic_expense", "group_account": "6900",
                             "department": "Management", "client_id": "", "service_type": "",
                             "hours": "", "rate": "", "amount": str(local_fee), "currency": currency})
                rows.append({"version": version, "entity_id": "HBS-US", "period": period,
                             "line": "ic_revenue", "group_account": "4900", "department": "",
                             "client_id": "", "service_type": "", "hours": "", "rate": "",
                             "amount": str(money(fee)), "currency": "USD"})
    return rows


def fx_rows(through_month: int = 12) -> list[dict]:
    """Average and closing EUR/USD by month, and the budget rate. Synthetic."""
    rows = [{"rate_id": f"FX-EURUSD-{YEAR}-BUD", "from_currency": "EUR", "to_currency": "USD",
             "period": str(YEAR), "rate_type": "budget", "rate": str(BUDGET_FX),
             "quote_direction": "USD per 1 EUR", "source": "synthetic budget rate",
             "approval_status": "approved"}]
    for month in range(1, through_month + 1):
        for kind, table in (("average", FX_AVERAGE), ("closing", FX_CLOSING)):
            rows.append({"rate_id": f"FX-EURUSD-{period_label(month)}-{kind[:3].upper()}",
                         "from_currency": "EUR", "to_currency": "USD",
                         "period": period_label(month), "rate_type": kind, "rate": table[month],
                         "quote_direction": "USD per 1 EUR", "source": "synthetic monthly rate",
                         "approval_status": "approved"})
    return rows


# ----------------------------------------------------- the entity exports

@dataclass
class ExportTable:
    """One export file before it is written: a header and rows of raw strings."""
    filename: str
    entity: str
    kind: str                       # sales | costs | combined
    header: list[str]
    rows: list[dict] = field(default_factory=list)   # each: {"cells": {...}, "section": str}
    trailer: dict | None = None     # control totals, where the source system prints them


def client_aliases() -> dict[str, dict[str, str]]:
    """Every spelling of a client that an entity's system is known to produce."""
    table: dict[str, dict[str, str]] = {entity: {} for entity in ENTITIES}
    for cid, (name, entity, _segment, _plan) in CLIENTS.items():
        variants = {name, name.upper()}
        if entity == "HBS-US":
            variants |= {name + ".", name.rsplit(" ", 1)[0]}
        if entity == "HBS-AN":
            short = (name.replace("Technology", "Tech").replace("Healthcare", "Health")
                     .replace("Industrial", "Ind"))
            variants |= {short, short.rsplit(" ", 1)[0]}
        for variant in variants:
            table[entity][variant] = cid
    return table


def _us_amount(value: Decimal) -> str:
    text = f"${abs(value):,.2f}"
    return f"({text})" if value < 0 else text


def _eu_number(value: Decimal, places: int = 2) -> str:
    text = f"{abs(value):,.{places}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-{text}" if value < 0 else text


def build_exports(books: Books, month: int) -> dict[str, ExportTable]:
    """Each entity's month-end export, the way its own system writes it."""
    period = period_label(month)
    rng = random.Random(books.seed * 100 + month)
    aliases = client_aliases()

    def spelled(entity: str, client: str) -> str:
        options = sorted(name for name, cid in aliases[entity].items() if cid == client)
        return options[int(rng.random() * len(options))]

    tables: dict[str, ExportTable] = {}

    # HBS-US: comma-separated, US dates, "$1,234.56", credits in parentheses,
    # a TOTAL line at the foot of each file.
    sales = ExportTable(f"HBS-US_sales_{period}.csv", "HBS-US", "sales",
                        ["Invoice No", "Invoice Date", "Customer", "Service", "Hours", "Rate",
                         "Amount", "Curr", "Type"])
    costs = ExportTable(f"HBS-US_costs_{period}.csv", "HBS-US", "costs",
                        ["Doc No", "Posting Date", "GL Account", "Cost Center", "Vendor",
                         "Description", "Qty", "Unit Cost", "Amount", "Curr", "Type"])
    for r in books.month(month):
        if r.entity != "HBS-US":
            continue
        day = r.posted.strftime("%m/%d/%Y")
        if r.line in ("revenue", "ic_revenue"):
            customer = spelled("HBS-US", r.client) if r.client else r.counterparty
            sales.rows.append({"cells": {
                "Invoice No": r.doc_no, "Invoice Date": day, "Customer": customer,
                "Service": "ADV" if r.line == "revenue" else "MGMT FEE",
                "Hours": "" if r.qty is None else str(r.qty),
                "Rate": "" if r.price is None else f"{r.price:.2f}",
                "Amount": _us_amount(r.amount), "Curr": r.currency, "Type": r.doc_type}})
        else:
            costs.rows.append({"cells": {
                "Doc No": r.doc_no, "Posting Date": day, "GL Account": r.local_account,
                "Cost Center": "CC-" + r.department[:3].upper(), "Vendor": r.counterparty,
                "Description": r.description, "Qty": "" if r.qty is None else str(r.qty),
                "Unit Cost": "" if r.price is None else f"{r.price:.2f}",
                "Amount": _us_amount(r.amount), "Curr": r.currency, "Type": r.doc_type}})
    tables[sales.filename], tables[costs.filename] = sales, costs

    # HBS-EU: semicolons, Dutch headers, dd-mm-yyyy, decimal commas, a byte
    # order mark, costs in separate debit and credit columns, no totals.
    verkopen = ExportTable(f"HBS-EU_verkopen_{period}.csv", "HBS-EU", "sales",
                           ["Factuurnr", "Datum", "Klant", "Dienst", "Uren", "Tarief", "Bedrag",
                            "Valuta", "Soort"])
    kosten = ExportTable(f"HBS-EU_kosten_{period}.csv", "HBS-EU", "costs",
                         ["Stuknr", "Boekdatum", "Grootboekrekening", "Kostenplaats", "Leverancier",
                          "Omschrijving", "Aantal", "Prijs", "Debet", "Credit", "Valuta"])
    for r in books.month(month):
        if r.entity != "HBS-EU":
            continue
        day = r.posted.strftime("%d-%m-%Y")
        if r.line == "revenue":
            verkopen.rows.append({"cells": {
                "Factuurnr": r.doc_no, "Datum": day, "Klant": spelled("HBS-EU", r.client),
                "Dienst": {"Advisory": "Advies", "Analytics": "Analyse"}[r.service],
                "Uren": _eu_number(r.qty, 0), "Tarief": _eu_number(r.price),
                "Bedrag": _eu_number(r.amount), "Valuta": r.currency,
                "Soort": "F" if r.doc_type == "INV" else "C"}})
        else:
            kosten.rows.append({"cells": {
                "Stuknr": r.doc_no, "Boekdatum": day, "Grootboekrekening": r.local_account,
                "Kostenplaats": r.department.upper()[:4], "Leverancier": r.counterparty,
                "Omschrijving": r.description,
                "Aantal": "" if r.qty is None else _eu_number(r.qty, 0),
                "Prijs": "" if r.price is None else _eu_number(r.price),
                "Debet": _eu_number(r.amount) if r.amount >= 0 else "",
                "Credit": _eu_number(-r.amount) if r.amount < 0 else "", "Valuta": r.currency}})
    tables[verkopen.filename], tables[kosten.filename] = verkopen, kosten

    # HBS-AN: one spreadsheet saved as CSV. Title lines above the header,
    # section and subtotal lines among the data, revenue shown as a negative
    # (credit) amount, and quantities written as "300 hrs".
    combined = ExportTable(f"HBS-AN_month_end_{period}.csv", "HBS-AN", "combined",
                           ["Ref", "Date", "Kind", "Party", "Item", "Qty", "Price", "Amount"])
    for r in books.month(month):
        if r.entity != "HBS-AN":
            continue
        is_revenue = r.line == "revenue"
        party = spelled("HBS-AN", r.client) if r.client else r.counterparty
        shown = -r.amount if is_revenue else r.amount
        combined.rows.append({"section": "REVENUE" if is_revenue else "COSTS", "cells": {
            "Ref": r.doc_no, "Date": r.posted.isoformat(), "Kind": r.doc_type, "Party": party,
            "Item": r.local_account, "Qty": "" if r.qty is None else f"{r.qty} hrs",
            "Price": "" if r.price is None else f"{r.price:.2f}", "Amount": f"{shown:.2f}"}})
    tables[combined.filename] = combined
    for table in tables.values():
        refresh_trailer(table)
    return tables


def _parse_shown(table: ExportTable, cells: dict) -> Decimal | None:
    """Read an amount back the way the source system would total it."""
    try:
        if table.entity == "HBS-US":
            text = cells["Amount"].replace("$", "").replace(",", "")
            negative = text.startswith("(")
            value = Decimal(text.strip("()"))
            return -value if negative else value
        if table.entity == "HBS-AN":
            return Decimal(cells["Amount"])
    except Exception:
        return None
    return None


def refresh_trailer(table: ExportTable) -> None:
    """Recompute the control totals a source system prints on its own export."""
    if table.entity == "HBS-US":
        values = [_parse_shown(table, row["cells"]) for row in table.rows]
        table.trailer = {"amount": sum((v for v in values if v is not None), Decimal(0)),
                         "rows": len(table.rows)}
    elif table.entity == "HBS-AN":
        totals: dict[str, Decimal] = {}
        for row in table.rows:
            value = _parse_shown(table, row["cells"])
            if value is not None:
                totals[row["section"]] = totals.get(row["section"], Decimal(0)) + value
        table.trailer = totals
    else:
        table.trailer = None


def render(table: ExportTable) -> str:
    """The text of an export file, exactly as it would arrive."""
    import csv
    import io
    buffer = io.StringIO()
    if table.entity == "HBS-EU":
        writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
        writer.writerow(table.header)
        for row in table.rows:
            writer.writerow([row["cells"].get(name, "") for name in table.header])
        return "﻿" + buffer.getvalue()
    writer = csv.writer(buffer, lineterminator="\n")
    if table.entity == "HBS-AN":
        period = table.filename.rsplit("_", 1)[1][:7]
        buffer.write(f"Harbor Analytics LLC\nMonth-end export for {period}\nAmounts in USD; revenue shown as credit (negative)\n\n")
        writer.writerow(table.header)
        for section in ("REVENUE", "COSTS"):
            writer.writerow([section] + [""] * (len(table.header) - 1))
            for row in table.rows:
                if row["section"] == section:
                    writer.writerow([row["cells"].get(name, "") for name in table.header])
            total = (table.trailer or {}).get(section, Decimal(0))
            writer.writerow([f"Subtotal {section.lower()}"] + [""] * (len(table.header) - 2)
                            + [f"{total:.2f}"])
        return buffer.getvalue()
    writer.writerow(table.header)
    for row in table.rows:
        writer.writerow([row["cells"].get(name, "") for name in table.header])
    buffer.write("\n")
    amount_at = table.header.index("Amount")
    foot = ["TOTAL"] + [""] * (len(table.header) - 1)
    foot[1] = f"{table.trailer['rows']} rows"
    foot[amount_at] = _us_amount(table.trailer["amount"])
    writer.writerow(foot)
    return buffer.getvalue()


def write_exports(tables: dict[str, ExportTable], folder) -> None:
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for table in tables.values():
        (folder / table.filename).write_text(render(table), encoding="utf-8", newline="")
