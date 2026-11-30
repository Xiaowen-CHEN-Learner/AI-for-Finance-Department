"""Which playbook text each control comes from, in Version 1 and in Version 2.

Every line of the table is a search: a phrase is looked up in the playbook file
and the line number is reported. If a playbook is edited so that the phrase
disappears, the table says "not found" and the test that guards it fails. The
reading of what each passage requires is a judgement, made by an AI model; the
line numbers are there so that anyone can check it.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FA = ("Version_1/Format_alignment.md", "Version_2/Format_alignment_Skill.md")
AI = ("Version_1/Accounting_Import_Format_Alignment_Skill.md", "Version_2/Accounting_Import_Format_Alignment_Skill.md")
CO = ("Version_1/Consolidation_group_finance.md", "Version_2/Consolidation_group_finance_Skill.md")
FP = ("Version_1/FPandA_Skills.md", "Version_2/FPandA_Skills.md")
BR = ("Version_1/Strategic_reporting.md", "Version_2/Strategic_reporting_board_Skill.md")

# (codes raised here, what is required, files, phrase in Version 1, phrase in Version 2)
CONTROLS = [
    ("SCHEMA_MISMATCH", "The file has the approved layout", FA, r"\| Schema \| Exact columns/order", r"\| Schema \| Exact columns/order"),
    ("REQUIRED_MISSING", "Required fields are filled; nothing is defaulted", FA, r"\| REQUIRED_MISSING \|", r"\| REQUIRED_MISSING \|"),
    ("AMOUNT_INVALID LENGTH_OR_PRECISION", "Amounts parse in the approved notation, in decimal", FA, r"\| AMOUNT_INVALID \|", r"\| AMOUNT_INVALID \|"),
    ("DATE_AMBIGUOUS", "Dates parse in an approved format only", FA, r"\| DATE_AMBIGUOUS \|", r"\| DATE_AMBIGUOUS \|"),
    ("PERIOD_INELIGIBLE", "The posting date is in the period being closed", FA, r"\| PERIOD_INELIGIBLE \|", r"\| PERIOD_INELIGIBLE \|"),
    ("DIMENSION_INVALID", "Currency, client and partner are valid and supported", FA, r"\| Currency \| Valid and supported", r"\| DIMENSION_INVALID \|"),
    ("ACCOUNT_UNMAPPED", "Every account has an approved mapping", FA, r"\| ACCOUNT_UNMAPPED \|", r"\| ACCOUNT_UNMAPPED \|"),
    ("SIGN_CONVENTION", "The sign follows the source's stated convention", FA, r"\| Amounts \| Fully parsed decimal", r"\| Amounts \| Fully parsed decimal"),
    ("DUPLICATE_EXACT", "Identical copies: keep one, list the rest", FA, r"Exact duplicate: same business key", r"\| Exact duplicate \| Same business key"),
    ("DUPLICATE_CONFLICT", "Same number, different content: hold every version", FA, r"Key collision: same key", r"\| Key collision \| Same business key"),
    ("DUPLICATE_PRIOR_IMPORT", "Document already in a closed period: hold", FA, r"Compare with the prior import register", r"\| Prior-import match \|"),
    ("DUPLICATE_POSSIBLE", "Similar amount, date and party under another number: flag", FA, r"Possible duplicate: similar amount", r"\| Possible duplicate \| Similar amount"),
    ("RECON_INCOMPLETE", "Parsed rows agree with the source's own totals; difference allowed: zero", FA, r"Source report totals are independent controls", r"Source report totals are independent controls"),
    ("BRIDGE_BREAK", "Source rows and amounts = accepted + rejected", FA, r"source_data_rows = accepted_source_rows \+ rejected_source_rows", r"source_data_rows = accepted_source_rows \+ rejected_source_rows"),
    ("SOURCE_MISSING", "Expected files are received; missing data is not zero", CO, r"\| Completeness \| Expected vs received", r"\| Completeness \| Expected vs received"),
    ("FX_RATE_INVALID", "An approved rate, in the stated direction; 1 only for the same currency", CO, r"A rate of 1 is valid only", r"A rate of 1 is valid only"),
    ("BUDGET_VERSION", "One explicit comparison version; no mixed versions", CO, r"Keep actual, budget, and each forecast version separate", r"Keep actual, budget, and each forecast version separate"),
    ("IC_MISMATCH", "Both sides of intercompany visible; no plug; tolerance is a review threshold", CO, r"Do not erase unmatched balances", r"Never erase unmatched balances"),
    ("BRIDGE_BREAK", "Pre-elimination + adjustments = consolidated, line by line", CO, r"\| Consolidation bridge \|", r"\| Consolidation bridge \|"),
    ("(digest)", "The same inputs give the same result", CO, r"\| Repeatability \|", r"\| Repeatability \|"),
    ("(variance)", "Variance = actual less comparison; volume and price effects defined", FP, r"volume effect = \(actual units", r"volume effect = \(actual units"),
    ("(variance)", "Bridge components add up to the variance", FP, r"bridge components sum to total variance", r"bridge components sum to total variance"),
    ("(commentary)", "Material figures carry an evidence id", BR, r"with evidence ID\]", r"with evidence ID\]"),
    ("(commentary)", "Result, meaning, evidence or limitation, action", BR, r"result → strategic meaning → evidence", r"result → meaning for the plan → evidence"),
    ("(commentary)", "One version of the numbers across the pack", BR, r"One version of the numbers", r"One version of the numbers"),
    ("(commentary)", "Executive summary of about 150 to 250 words", BR, r"executive summary to approximately 150–250 words", r"≤ 250 words"),
]
# checks this example adds: (code, what it tests, phrases that would show a playbook asks for it, files searched)
EXTENDED = [
    ("LINE_ARITHMETIC", "Quantity x unit price = amount", r"quantity (x|×|times) (unit )?(price|rate) (=|equals|must)", FA + AI + CO),
    ("OUTLIER_AMOUNT", "Amount far from the history of the same kind of document", r"outlier|unusual (amount|magnitude)", FA + AI + CO),
    ("RECURRING_MISSING", "A document that arrives every month is absent", r"(expected|usual|recurring) (document|invoice|journal)s? (is |are )?(missing|absent)", FA + AI + CO),
    ("RATE_CARD_DEVIATION", "Billing rate against the approved rate card", r"rate card|contract(ed)? rate", FA + AI + CO + FP),
    ("FX_RATE_IMPLAUSIBLE FX_RATE_STALE", "This month's rate against last month's", r"(prior|previous|last)[- ](month|period)('s)? rate|rate (movement|plausib)|stale rate", FA + AI + CO),
]


def find(relative: str, pattern: str) -> int | None:
    for number, line in enumerate((REPO / relative).read_text(encoding="utf-8").splitlines(), start=1):
        if re.search(pattern, line, re.I):
            return number
    return None


def coverage() -> tuple[list[dict], list[dict], dict]:
    rows = []
    for codes, requirement, files, first, second in CONTROLS:
        one, two = find(files[0], first), find(files[1], second)
        rows.append({"requirement": requirement, "raised_as": codes,
                     "version_1": f"{files[0]}:{one}" if one else "not found",
                     "version_2": f"{files[1]}:{two}" if two else "not found",
                     "in": "both" if one and two else ("Version 2 only" if two else ("Version 1 only" if one else "neither"))})
    extra = []
    for codes, test, pattern, files in EXTENDED:
        hits = [f"{name}:{line}" for name in files for line in [find(name, pattern)] if line]
        extra.append({"check": test, "raised_as": codes, "named_in_a_playbook": "; ".join(hits) or "no"})

    def measure(pattern: str, names: tuple) -> list[int]:
        return [len(set(re.findall(pattern, (REPO / name).read_text(encoding="utf-8"), re.M))) for name in names]

    codes = measure(r"^\| ([A-Z]+_[A-Z_0-9]+) \|", FA)
    summary = {
        "requirements": len(rows), "in_both": sum(1 for r in rows if r["in"] == "both"),
        "version_2_only": [r["requirement"] for r in rows if r["in"] == "Version 2 only"],
        "version_1_only": [r["requirement"] for r in rows if r["in"] == "Version 1 only"],
        "not_found": [r["requirement"] for r in rows if r["in"] == "neither"],
        "extended_checks": len(extra),
        "extended_named_in_a_playbook": [e["check"] for e in extra if e["named_in_a_playbook"] != "no"],
        "lines": {v: sum(len((REPO / group[i]).read_text(encoding="utf-8").splitlines()) for group in (FA, AI, CO, FP, BR))
                  for i, v in enumerate(("version_1", "version_2"))},
        "format_alignment_exception_codes": {"version_1": codes[0], "version_2": codes[1]},
        "format_alignment_test_cases": dict(zip(("version_1", "version_2"), measure(r"^\| (A\d\d) \|", FA))),
    }
    return rows, extra, summary


def markdown() -> str:
    rows, extra, s = coverage()
    out = ["# Where each control comes from: Version 1 and Version 2 of the playbooks", "",
           "Generated by `harbor/playbooks.py`. Each reference is the first line in the file that matches a",
           "search phrase, so it can be checked by opening the file. What a passage requires is a reading by an",
           "AI model, not a finding by a finance professional.", "",
           f"Of the {s['requirements']} requirements this run implements, {s['in_both']} are stated in both versions.",
           "", "| Requirement | Raised here as | Version 1 | Version 2 | Stated in |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {r['requirement']} | `{r['raised_as']}` | `{r['version_1']}` | `{r['version_2']}` | {r['in']} |" for r in rows]
    out += ["", "## Checks added by this example", "",
            "None of these has a rule in either version. One is named in passing: the accounting import playbook",
            "lists an unusual amount as something that deserves a warning, without saying what counts as unusual.", "",
            "| Check | Raised here as | Named in a playbook |", "| --- | --- | --- |"]
    out += [f"| {e['check']} | `{e['raised_as']}` | {e['named_in_a_playbook']} |" for e in extra]
    out += ["", "## What changed between the versions", "",
            "| Measure (five playbooks used in this run) | Version 1 | Version 2 |", "| --- | ---: | ---: |",
            f"| Lines | {s['lines']['version_1']:,} | {s['lines']['version_2']:,} |",
            f"| Exception codes in the format alignment playbook | {s['format_alignment_exception_codes']['version_1']} | {s['format_alignment_exception_codes']['version_2']} |",
            f"| Numbered test cases in the format alignment playbook | {s['format_alignment_test_cases']['version_1']} | {s['format_alignment_test_cases']['version_2']} |",
            "", "The versions ask for the same controls on the data. Version 2 states them as tables, gates and",
            "codes where Version 1 uses prose, and it adds one rule for the board pack: one version of the numbers.",
            "Because the controls on the data are the same, one set of measured catch rates stands for both versions.", "",
            "This comparison reads the text. It does not show whether an AI agent follows one version more",
            "reliably than the other. That needs both versions run blind on the same files, which has not been done.", ""]
    return "\n".join(out)
