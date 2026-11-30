"""Write a run to disk: the alignment package and the consolidation schedules.

File names follow the workbook tabs of the consolidation playbook (``00`` to
``11``) and the output package of the format alignment playbook, as plain CSV
so that every schedule can be diffed and reviewed line by line.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .close import CloseResult
from .consolidate import LABELS
from .model import CODES, write_exceptions, write_ledger, write_rows

WORKFLOW_VERSION = "0.2.0"
STATEMENT = ["line_id", "line", "HBS-US", "HBS-AN", "HBS-EU", "pre_elimination", "eliminations", "consolidated"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def change_log(current: CloseResult, previous: CloseResult | None, label: str) -> list[dict]:
    """What moved since the previous version, by source, statement line and exception."""
    if previous is None:
        return [{"version": label, "item_type": "run", "item": "first run for the period", "entity_id": "",
                 "previous": "", "current": "", "change": "", "explanation": "No earlier version"}]
    rows = []
    before = {s["source_id"]: s for s in previous.ingest.sources}
    for source in current.ingest.sources:
        old = before.get(source["source_id"], {})
        if old.get("sha256") != source["sha256"]:
            rows.append({"version": label, "item_type": "source", "item": source["source_id"],
                         "entity_id": source["entity_id"], "previous": f"{old.get('data_rows', 0)} rows",
                         "current": f"{source['data_rows']} rows",
                         "change": source["data_rows"] - old.get("data_rows", 0),
                         "explanation": "Replacement file received; rebuilt from the new file"})
    old_fx = {f["entity_id"]: f for f in previous.consolidation.fx_used}
    for used in current.consolidation.fx_used:
        if old_fx.get(used["entity_id"], {}).get("rate") != used["rate"]:
            rows.append({"version": label, "item_type": "fx rate", "item": used["rate_id"],
                         "entity_id": used["entity_id"], "previous": old_fx[used["entity_id"]]["rate"],
                         "current": used["rate"], "change": "", "explanation": "Rate table replaced"})
    old_lines = {r["line_id"]: r for r in previous.consolidation.statement}
    for row in current.consolidation.statement:
        for column in ("HBS-US", "HBS-AN", "HBS-EU", "consolidated"):
            was = old_lines[row["line_id"]][column]
            if was != row[column]:
                rows.append({"version": label, "item_type": "statement", "item": LABELS[row["line_id"]],
                             "entity_id": column if column != "consolidated" else "Group",
                             "previous": was, "current": row[column], "change": row[column] - was,
                             "explanation": "Effect of the corrected sources and rate"})
    def keyed(result):
        return {(e.code, e.source_id, e.business_key): e for e in result.exceptions}
    old_ex, new_ex = keyed(previous), keyed(current)
    for key in sorted(set(old_ex) - set(new_ex)):
        rows.append({"version": label, "item_type": "exception closed", "item": key[0], "entity_id": "",
                     "previous": old_ex[key].exception_id, "current": "", "change": "",
                     "explanation": f"{key[2] or key[1]}: no longer raised"})
    for key in sorted(set(new_ex) - set(old_ex)):
        rows.append({"version": label, "item_type": "exception new", "item": key[0], "entity_id": "",
                     "previous": "", "current": new_ex[key].exception_id, "change": "",
                     "explanation": f"{key[2] or key[1]}: raised in this version"})
    return rows


def write_run(result: CloseResult, folder, run_id: str, label: str, previous: CloseResult | None = None) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ing, con, engagement = result.ingest, result.consolidation, result.inputs.engagement
    period = engagement["run"]["reporting_period"]

    write_rows(ing.sources, ["source_id", "entity_id", "status", "source_profile_version", "data_rows",
                             "non_data_rows", "sha256"], folder / "01_Source_Register.csv")
    config = [{"setting": k, "value": json.dumps(v) if isinstance(v, (dict, list)) else v}
              for k, v in engagement.items() if k not in ("group_accounts",)]
    write_rows(config, ["setting", "value"], folder / "02_Config.csv")
    used = {r.mapping_rule_id for r in con.ledger}
    mappings = [dict(m, used_in_this_run="yes" if m["mapping_rule_id"] in used else "no")
                for m in result.inputs.account_map]
    write_rows(mappings, list(mappings[0]), folder / "03_Mappings.csv")
    write_rows(con.fx_used, list(con.fx_used[0]), folder / "04_FX_Rates.csv")
    write_ledger(con.ledger, folder / "05_Combined_Data.csv")
    write_rows(con.eliminations, ["journal_id", "line", "entity_id", "group_account", "debit_usd", "credit_usd",
                                  "description"], folder / "06_Adjustments.csv")
    write_rows(con.ic_matching, ["seller_entity", "buyer_entity", "seller_documents", "buyer_documents",
                                 "seller_amount_usd", "buyer_amount_usd", "matched_amount_usd", "difference_usd",
                                 "difference_class", "tolerance_usd", "elimination_journal", "status"],
               folder / "07_Intercompany.csv")
    write_rows(con.statement, STATEMENT, folder / "08_Group_Summary.csv")
    write_rows(ing.reconciliation, list(ing.reconciliation[0]) if ing.reconciliation else ["source_id"],
               folder / "09_Reconciliations.csv")
    write_exceptions(result.exceptions, folder / "10_Exceptions.csv")
    log = change_log(result, previous, label)
    write_rows(log, ["version", "item_type", "item", "entity_id", "previous", "current", "change", "explanation"],
               folder / "11_Change_Log.csv")
    write_rows(result.controls, ["control", "status", "evidence"], folder / "release_controls.csv")
    write_rows(ing.rejected, ["source_id", "source_row", "business_key", "error_codes", "failed_fields",
                              "source_amount", "retained_row", "raw_row", "resolution_owner", "status"],
               folder / "rejected_rows.csv")
    write_rows(ing.traceability, ["source_id", "source_row", "business_key", "disposition", "record_id", "codes",
                                  "mapping_rule_id"], folder / "traceability.csv")
    write_rows(ing.transformations, list(ing.transformations[0]) if ing.transformations else ["source_id"],
               folder / "transformation_log.csv")

    counts = {s: sum(1 for e in result.exceptions if e.severity == s) for s in ("blocking", "reject", "review", "warning")}
    passed = sum(1 for c in result.controls if c["status"] == "PASS")
    failed = [c["control"] for c in result.controls if c["status"] == "FAIL"]
    totals = con.totals
    lines = [f"# {engagement['run']['client_id']}: close for {period}, {label}", "",
             f"**Status: {result.status}**", "",
             "All data is synthetic. Nothing here has been reviewed by a finance professional.", "",
             "| | |", "| --- | --- |",
             f"| Mode | {engagement['run']['mode']} |",
             f"| Basis | {engagement['run']['basis']} |",
             f"| Group currency | {engagement['run']['group_currency']} |",
             f"| Controls applied | {engagement.get('controls')} |",
             f"| Source rows | {sum(s['data_rows'] for s in ing.sources)} read, {len(con.ledger)} accepted, {len(ing.rejected)} rejected |",
             f"| Exception log | {counts['blocking']} blocking, {counts['reject']} rejected rows, {counts['review']} for review, {counts['warning']} warnings |",
             f"| Release controls | {passed} pass, {len(failed)} fail, {len(result.controls) - passed - len(failed)} not applicable |",
             f"| Revenue | {totals['REV']:,.2f} |", f"| EBITDA | {totals['EBITDA']:,.2f} |", ""]
    if failed:
        lines += ["Controls that failed: " + ", ".join(failed) + ".", ""]
    if result.status.startswith("Draft"):
        lines += ["The figures above are a draft of what could be read. They are not for use.",
                  "No variance analysis, forecast or board pack was produced from this version.", ""]
    lines += ["## Where to look", "",
              "| File | What it holds |", "| --- | --- |",
              "| `01_Source_Register.csv` | Files expected and received, with hashes |",
              "| `02_Config.csv`, `03_Mappings.csv`, `04_FX_Rates.csv` | The configuration, mappings and rates this run used |",
              "| `05_Combined_Data.csv` | The aligned ledger: one row per accepted source row, with its origin |",
              "| `06_Adjustments.csv`, `07_Intercompany.csv` | Intercompany matching and the elimination journals |",
              "| `08_Group_Summary.csv` | Statement lines by entity, eliminations and the consolidated amount |",
              "| `09_Reconciliations.csv` | Rows and amounts per file: source = accepted + rejected, and source totals |",
              "| `10_Exceptions.csv`, `rejected_rows.csv` | Every issue raised, and every row kept out |",
              "| `11_Change_Log.csv` | What moved since the previous version |",
              "| `release_controls.csv` | The thirteen release controls, each with its evidence |",
              "| `traceability.csv`, `transformation_log.csv`, `run_manifest.json` | Row-level lineage, parsing rules, input and output hashes |",
              "| `review_record.md` | The checks run, the open exceptions and the reviewer decision, which is pending |",
              ""]
    (folder / "00_Read_Me.md").write_text("\n".join(lines), encoding="utf-8")

    record = [
        "# Review Record", "",
        "Follows `templates/REVIEW_RECORD.md`. Written by the workflow. No person has reviewed this run.", "",
        "## Run identification", "", "| Field | Value |", "| --- | --- |",
        f"| Run ID / engagement brief | {run_id} / `ENGAGEMENT_BRIEF.md` |",
        f"| Workflow / internal version | `examples/harbor-month-end-close`, version {WORKFLOW_VERSION} |",
        f"| Entity, period, currency, scenario | {', '.join(engagement['entities'])}; {period}; "
        f"{engagement['run']['group_currency']}; actual against budget {engagement['approved_budget_version']} |",
        f"| Source versions / output versions | {label}; hashes in `run_manifest.json` |",
        "| Preparer / preparation date | The workflow; date not recorded so that the run can be reproduced |",
        "| Tools used / execution limitations | Python standard library. Synthetic files only. No accounting system was read or written |",
        f"| Module status | {result.status} |", "",
        "## Checks performed", "",
        "| Check ID | Requirement | Expected result / tolerance | Observed result | Evidence location | Status |",
        "| --- | --- | --- | --- | --- | --- |"]
    for n, control in enumerate(result.controls, start=1):
        record.append(f"| CHK-{n:03d} | {control['control']} | Pass, or not applicable with a reason | "
                      f"{control['evidence']} | `release_controls.csv` | {control['status'].capitalize()} |")
    record += ["", "Every check above was executed by code in this run. None is a written test that was not run.", "",
               "## Exceptions and impact", "",
               "| Exception ID | Description and cause | Affected records / amount / output | Owner | Resolution or next action | Status |",
               "| --- | --- | --- | --- | --- | --- |"]
    for e in result.exceptions:
        where = (e.business_key or e.source_id).replace("|", " / ")
        record.append(f"| {e.exception_id} | {e.code}: {e.reason} | {where} {e.raw_value} | {e.owner} | "
                      f"{e.suggested_action} | Open |")
    if not result.exceptions:
        record.append("| None | | | | | |")
    record += ["", "## Reviewer decision", "",
               "| Reviewer | Role | Reviewed scope and evidence | Decision | Conditions / unresolved items | Date |",
               "| --- | --- | --- | --- | --- | --- |",
               "| None | | Not reviewed | Pending | Every exception above is open | |", "",
               "Intended use covered by this review: none. The run is a synthetic demonstration.", "",
               "Any approval for posting, filing, payment, or distribution: none sought, none given.", "",
               "## Handoff and changes", "",
               "- Files handed over and versions: this folder; hashes in `run_manifest.json`.",
               "- Downstream workflow / owner: variance analysis and board pack, if the status allows.",
               "- Changes from previous run: `11_Change_Log.csv`.",
               "- Remaining limitations and next review: a finance professional has to review the method and the output "
               "before any of it is used.", ""]
    (folder / "review_record.md").write_text("\n".join(record), encoding="utf-8")

    origin = sorted({CODES[e.code][3] for e in result.exceptions})
    manifest = {
        "run_id": run_id, "workflow_version": WORKFLOW_VERSION,
        "client_id": engagement["run"]["client_id"], "synthetic": True,
        "entity_ids": list(engagement["entities"]), "reporting_period": period,
        "run_timestamp": None,
        "run_timestamp_note": "Left empty so that a rerun reproduces this folder byte for byte.",
        "controls": engagement.get("controls"), "release_status": result.status,
        "result_digest": result.digest(),
        "inputs": {s["source_id"]: s["sha256"] for s in ing.sources},
        "source_profile_versions": {e: s["source_profile_version"] for e, s in result.inputs.profiles.items()},
        "approved_budget_version": engagement["approved_budget_version"],
        "exception_counts": counts, "exception_code_origins": origin,
        "controls_failed": failed,
        "limitations": ["Synthetic data", "Income statement to EBITDA only",
                        "No reviewer sign-off exists for this output"],
    }
    manifest["outputs"] = {p.name: sha(p) for p in sorted(folder.iterdir())
                           if p.is_file() and p.name != "run_manifest.json"}
    (folder / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def write_table(rows: list[dict], path, header: list[str] | None = None) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    write_rows(rows, header or list(rows[0]), path)
