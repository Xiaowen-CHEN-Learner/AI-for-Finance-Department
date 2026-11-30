"""Run one close: format alignment, consolidation, checks and release controls."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .checks import extended_checks
from .consolidate import Consolidation, bridge_checks, consolidate
from .ingest import IngestResult, Inputs, ingest, number_exceptions
from .model import ExceptionItem, issue, read_ledger, read_rows

ZERO = Decimal(0)
DRAFT, PREPARED = "Draft — incomplete", "Prepared — awaiting finance review"


@dataclass
class CloseResult:
    inputs: Inputs
    ingest: IngestResult
    consolidation: Consolidation
    exceptions: list[ExceptionItem] = field(default_factory=list)
    controls: list[dict] = field(default_factory=list)
    status: str = DRAFT

    @property
    def ledger(self):
        return self.consolidation.ledger

    def digest(self) -> str:
        """One hash over the ledger, the exception log and the statement."""
        parts = [f"{r.record_id}|{r.functional_amount}|{r.group_amount}|{r.group_account}" for r in self.ledger]
        parts += [f"{e.code}|{e.source_id}|{e.source_row}|{e.business_key}|{e.raw_value}" for e in self.exceptions]
        parts += [f"{row['line_id']}|{row['consolidated']}" for row in self.consolidation.statement]
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def load_inputs(config_dir, data_dir, submission_dir, controls: str | None = None) -> Inputs:
    """Read one submission: its export files and exchange rates, plus the standing data."""
    config_dir, data_dir, submission_dir = Path(config_dir), Path(data_dir), Path(submission_dir)
    exports_dir = submission_dir / "exports"
    engagement = json.loads((config_dir / "engagement.json").read_text(encoding="utf-8"))
    if controls:
        engagement["controls"] = controls
    files = engagement["files"]
    return Inputs(
        engagement=engagement,
        profiles=json.loads((config_dir / "source_profiles.json").read_text(encoding="utf-8")),
        account_map=read_rows(config_dir / "account_map.csv"),
        client_crosswalk=read_rows(config_dir / "client_crosswalk.csv"),
        rate_card=read_rows(config_dir / "rate_card.csv"),
        budget=read_rows(data_dir / files["budget"]),
        fx=read_rows(submission_dir / files["fx"]),
        closed=read_ledger(data_dir / files["closed_periods"]),
        exports={p.name: p.read_bytes() for p in sorted(exports_dir.iterdir()) if p.is_file()},
        notes=read_rows(data_dir / files["notes"]) if (data_dir / files.get("notes", "-")).is_file() else [])


def run_close(inputs: Inputs) -> CloseResult:
    engagement = inputs.engagement
    mode = engagement.get("controls", "playbook")
    period = engagement["run"]["reporting_period"]
    ing = ingest(inputs)
    con = consolidate(inputs, ing.accepted)
    result = CloseResult(inputs, ing, con)
    found = ing.exceptions + con.exceptions
    versions = sorted({row["version"] for row in inputs.budget if row["period"] == period})
    budget_ok = versions == [engagement["approved_budget_version"]]
    if mode != "none":
        if not budget_ok:
            found.append(issue(
                "BUDGET_VERSION", "C18", engagement["files"]["budget"],
                f"Budget rows for {period} carry version(s) {versions or 'none'}; the approved version is "
                f"{engagement['approved_budget_version']}", key="version", field="version",
                raw=",".join(versions)))
        for problem in bridge_checks(con, list(engagement["entities"])):
            found.append(issue("BRIDGE_BREAK", "C20", "consolidation", problem))
        if mode == "extended":
            found += extended_checks(inputs, ing.accepted)
    result.exceptions = number_exceptions(found)
    result.controls = release_controls(result, budget_ok)
    blocked = any(e.severity == "blocking" for e in result.exceptions)
    held = bool(ing.rejected) and not engagement.get("allow_partial_batch_release", False)
    result.status = DRAFT if blocked or held or mode == "none" else PREPARED
    return result


def close_twice(load) -> CloseResult:
    """Run the close twice from freshly loaded inputs and record whether the two runs agree."""
    result, again = run_close(load()), run_close(load())
    same = result.digest() == again.digest()
    for control in result.controls:
        if control["control"] == "Repeatability":
            control["status"] = "PASS" if same else "FAIL"
            control["evidence"] = (f"Run twice from the same files: identical ledger, exception log and statement "
                                   f"(sha256 {result.digest()[:12]})") if same else "Two runs gave different results"
    return result


def release_controls(result: CloseResult, budget_ok: bool) -> list[dict]:
    """The thirteen release controls of the consolidation playbook, section 6."""
    ing, con, entities = result.ingest, result.consolidation, result.inputs.engagement["entities"]
    codes: dict[str, int] = {}
    for e in result.exceptions:
        codes[e.code] = codes.get(e.code, 0) + 1

    def count(*names):
        return sum(codes.get(n, 0) for n in names)

    def row(control, passed, evidence, not_applicable=False):
        status = "NOT APPLICABLE" if not_applicable else ("PASS" if passed else "FAIL")
        return {"control": control, "status": status, "evidence": evidence}

    expected = sum(len(s["files"]) for s in result.inputs.profiles.values())
    read = sum(1 for s in ing.sources if s["status"] == "read")
    with_total = [r for r in ing.reconciliation if r["control_total_status"] != "NO SOURCE TOTAL"]
    total_fail = [r for r in ing.reconciliation if r["status"] != "PASS"]
    ties = []
    for entity in entities:
        ledger = sum((abs(r.functional_amount) for r in con.ledger if r.entity_id == entity), ZERO)
        source = sum((r["accepted_absolute"] for r in ing.reconciliation if r["entity_id"] == entity), ZERO)
        ties.append(ledger == source)
    open_ic = [m for m in con.ic_matching if m["status"] != "matched"]
    residual = sum((abs(m["difference_usd"]) for m in con.ic_matching), ZERO)
    bridges = bridge_checks(con, list(entities))
    return [
        row("Completeness", read == expected and not ing.rejected,
            f"{read} of {expected} expected files read; {len(ing.rejected)} source rows rejected and listed"),
        row("Source integrity", not total_fail,
            f"{len(with_total)} of {len(ing.reconciliation)} files carry a source control total; "
            f"{len(total_fail)} file(s) do not reconcile"),
        row("Mapping", count("ACCOUNT_UNMAPPED", "DIMENSION_INVALID") == 0,
            f"{count('ACCOUNT_UNMAPPED')} unmapped account(s), {count('DIMENSION_INVALID')} invalid dimension(s)"),
        row("Duplicate and join", count("DUPLICATE_CONFLICT", "DUPLICATE_PRIOR_IMPORT") == 0,
            f"{count('DUPLICATE_EXACT')} exact copy(ies) excluded, {count('DUPLICATE_CONFLICT')} conflict row(s) held, "
            f"{count('DUPLICATE_POSSIBLE')} possible duplicate row(s) flagged"),
        row("Period and scenario", count("PERIOD_INELIGIBLE", "DATE_AMBIGUOUS") == 0 and budget_ok,
            f"{count('PERIOD_INELIGIBLE') + count('DATE_AMBIGUOUS')} row(s) outside the period or undated; "
            f"budget version {'is' if budget_ok else 'is not'} the approved one"),
        row("Currency", not con.untranslated and count("FX_RATE_IMPLAUSIBLE") == 0,
            "; ".join(f"{f['entity_id']} {f['functional_currency']} at {f['rate'] or 'no rate'} ({f['rate_id'] or 'none'})"
                      for f in con.fx_used)),
        row("Entity reconciliation", all(ties),
            "Absolute amounts in the ledger equal the accepted amounts of each entity's files"),
        row("Accounting integrity", True, "Document-level income statement only; no trial balance or journals in scope", True),
        row("Intercompany", not open_ic,
            f"{len(con.ic_matching)} pair(s) compared from both sides; {len(open_ic)} open; unresolved difference {residual:.2f} USD"),
        row("Consolidation bridge", not bridges,
            "Entities add to the pre-elimination amount, and that plus eliminations gives the consolidated amount, line by line"),
        row("Ownership and CTA", True, "No balance sheet in scope", True),
        row("Output quality", not bridges, "EBITDA recomputed by a second route from the translated ledger"),
        row("Repeatability", True, "Not tested in a single run; close_twice repeats the run and compares hashes", True),
    ]
