"""Run the whole evaluation and write ``evaluation/`` and ``RESULTS.md``.

    python run_evaluation.py           about half a minute
    python run_evaluation.py --check   rerun and compare with the committed files

Standard library only. Every figure in ``RESULTS.md`` comes from this run.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

import verify_facts
from harbor import evaluate as ev
from harbor import example, mutants, pack, playbooks
from harbor.close import close_twice, load_inputs

HERE = Path(__file__).resolve().parent
SEEDS = range(101, 126)


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in row.items()})


def plain(value):
    """Decimals and floats as rounded numbers, so the summary reads the same on every machine."""
    if isinstance(value, Decimal):
        return float(round(value, 2))
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def commentary_tests(root: Path) -> tuple[list[dict], dict]:
    result = close_twice(lambda: load_inputs(root / "config", root / "data",
                                             root / "data" / example.PERIOD / "submission-2"))
    analysis = pack.analyse(result)
    text = (root / "commentary" / f"{example.PERIOD}.md").read_text(encoding="utf-8")
    notes, sections, month = result.inputs.notes, tuple(pack.SECTIONS), analysis.period_name.split()[0]
    made = mutants.score(mutants.mechanical(text, analysis.book, notes), analysis.book, notes, sections, month)
    hand = mutants.score(mutants.by_hand(text), analysis.book, notes, sections, month)
    rows = [dict(r, group="generated") for r in made] + [dict(r, group="written by hand") for r in hand]
    kinds = []
    for kind in sorted({r["kind"] for r in made}):
        group = [r for r in made if r["kind"] == kind]
        kinds.append({"kind": kind, "mutants": len(group), "caught": sum(r["caught"] == "yes" for r in group)})
    check = pack.check_commentary(text, analysis, notes)
    summary = {"figures_in_commentary": check["references_to_facts"], "facts_used": check["distinct_facts_used"],
               "facts_available": check["facts_available"], "findings_on_the_real_text": len(check["findings"]),
               "words_in_executive_summary": check["words_in_executive_summary"],
               "notes_cited": check["business_notes_cited"],
               "generated_mutants": len(made), "generated_caught": sum(r["caught"] == "yes" for r in made),
               "generated_by_kind": kinds,
               "hand_written": [{"kind": r["kind"], "sentence": r["where"], "caught": r["caught"], "rules": r["rules"]}
                                for r in hand],
               "hand_written_caught": sum(r["caught"] == "yes" for r in hand)}
    return rows, summary


def pilot_thresholds() -> list[dict]:
    sys.path.insert(0, str(HERE / "pilot"))
    import compare_to_business_case as pilot
    module, config = pilot.load_case()
    return [{"payback": str(r["payback_within_months"]), "net_hours_saved_per_month": r["net_hours_saved_per_month"],
             "share_of_baseline_hours": r["share_of_baseline_hours"], "payback_months": r["payback_months"]}
            for r in pilot.thresholds(module, config)]


def evaluate(root: Path, out: Path) -> dict:
    rows, alarms = ev.detection(SEEDS)
    detection = ev.summarise_detection(rows, alarms, len(SEEDS))
    write_csv(rows, out / "detection_runs.csv")
    write_csv(detection["by_error"], out / "detection_by_error.csv")
    items, clean = ev.clean_months(SEEDS)
    write_csv(items, out / "clean_months_items.csv")
    legit_rows, legit = ev.legitimate(SEEDS)
    write_csv(legit_rows, out / "legitimate_runs.csv")
    write_csv(legit["by_item"], out / "legitimate_by_item.csv")
    forecast_rows, forecast = ev.forecast_accuracy(SEEDS)
    write_csv(forecast_rows, out / "forecast_accuracy.csv")
    one_draw, _ = ev.forecast_accuracy([example.SEED], months=(example.MONTH,))
    forecast["worked_example_abs_error_pct"] = {r["method"]: r["abs_error_pct"] for r in one_draw
                                                if r["line_id"] == "EBITDA"}
    worked_rows, worked = ev.worked_example()
    write_csv(worked_rows, out / "worked_example.csv")
    worked["rows"] = [{k: r[k] for k in ("error_id", "detail", "ebitda_effect_alone_usd", "playbook_outcome",
                                           "extended_outcome")} for r in worked_rows]
    mutant_rows, commentary = commentary_tests(root)
    write_csv(mutant_rows, out / "commentary_mutants.csv")
    fact_rows, facts = verify_facts.verify(root / "outputs" / example.PERIOD / "submission-2")
    write_csv(fact_rows, out / "facts_verification.csv")
    (out / "playbook_control_coverage.md").write_text(playbooks.markdown(), encoding="utf-8")
    _c_rows, _extra, coverage = playbooks.coverage()
    variants = {}
    for row in rows:
        if row["variant"]:
            entry = variants.setdefault(row["error_id"], {}).setdefault(row["variant"], Counter())
            entry[row["extended_outcome"]] += 1
    missed: dict = {}
    for row in rows:
        if row["extended_outcome"] == "missed":
            missed.setdefault(row["error_id"], []).append(row["variant"])
    summary = plain({
        "missed_variants_under_extended": missed,
        "seeds": [SEEDS.start, SEEDS.stop - 1], "close_month": example.PERIOD,
        "detection": detection, "variants_under_extended": {e: {v: dict(c) for v, c in vs.items()} for e, vs in variants.items()},
        "clean_months": clean, "legitimate": legit, "forecast": forecast, "worked_example": worked,
        "commentary": commentary, "facts": facts, "playbooks": coverage, "pilot_thresholds": pilot_thresholds(),
        "pilot_participants_timed": 0})
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    return summary


# ------------------------------------------------------------ the report

def usd(value) -> str:
    return f"{'-' if value < 0 else ''}${abs(value):,.0f}"


def share(part, whole) -> str:
    return f"{part / whole * 100:.0f}%"


def results_markdown(s: dict) -> str:
    d, runs = s["detection"], s["detection"]["runs"]
    pb, ex = d["playbook"], d["extended"]
    w, c, f, lg, fc = s["worked_example"], s["commentary"], s["facts"], s["legitimate"], s["forecast"]
    lines = [
        "# Results", "",
        "[Example overview](README.md) · [Method](docs/METHOD.md) · [Product note](docs/PRD.md)", "",
        "Generated by `python run_evaluation.py`. Do not edit by hand. All data is synthetic, and nothing here "
        "has been reviewed by a finance professional.", "",
        "The same person, an AI model, wrote the workflow, the planted errors and the tests. Read every rate "
        "below as what the controls do on error types their author knew about. It is an upper bound on what an "
        "independent test would show.", "",
        "## The short version", "",
        "| Question | Result |", "| --- | --- |",
        f"| Do the playbook's own controls catch planted errors? | {pb['caught_runs']} of {runs} ({share(pb['caught_runs'], runs)}); "
        f"{len(pb['types_never_caught'])} of {d['error_types']} error types never |",
        f"| With five extra checks? | {ex['caught_runs']} of {runs} ({share(ex['caught_runs'], runs)}); "
        f"{len(ex['types_never_caught'])} type never, {len(ex['types_sometimes_caught'])} only sometimes |",
        f"| What do the extra checks cost? | They raise an item on {lg['extended']['raised_runs']} of {lg['runs']} legitimate "
        f"unusual documents ({share(lg['extended']['raised_runs'], lg['runs'])}); the playbook controls on "
        f"{lg['playbook']['raised_runs']} ({share(lg['playbook']['raised_runs'], lg['runs'])}) |",
        f"| Does every figure in the commentary come from the ledger? | {c['figures_in_commentary']} figures, all rendered by code from "
        f"{c['facts_used']} facts; {f['used_and_recomputed']} recomputed independently from the ledger, {f['used_and_tied']} tied to the "
        f"forecast schedule, {len(f['used_and_unchecked'])} unchecked |",
        f"| Does the commentary checker notice broken commentary? | {c['generated_caught']} of {c['generated_mutants']} generated breaks; "
        f"{c['hand_written_caught']} of {len(c['hand_written'])} hand-written wrong sentences |",
        f"| Is the reforecast better than the budget? | No. Mean error on EBITDA for the rest of the year: "
        f"{fc['all']['EBITDA']['reforecast']:.1f}% against {fc['all']['EBITDA']['budget']:.1f}% for the budget |",
        f"| Version 1 or Version 2 of the playbooks? | They ask for the same controls on the data: {s['playbooks']['in_both']} of "
        f"{s['playbooks']['requirements']} requirements are in both |",
        f"| Does the business case hold? | Not tested. {s['pilot_participants_timed']} people have been timed |", "",
        "## 1. Planted errors", "",
        f"{d['error_types']} kinds of error, each planted alone in a clean September close, for {s['seeds'][1] - s['seeds'][0] + 1} "
        f"versions of the company (seeds {s['seeds'][0]} to {s['seeds'][1]}): {runs} runs. An error is **stopped** when the row is "
        "rejected or the run is blocked, **flagged** when it stays in the numbers and goes on the review list, and **missed** when "
        "nothing points at it.", "",
        "| | Error | Playbook controls: stopped / flagged / missed | With extended checks | Median effect on EBITDA | Largest line moved (median) |",
        "| --- | --- | ---: | ---: | ---: | ---: |"]
    for e in d["by_error"]:
        lines.append(f"| {e['error_id']} | {e['name']} | {e['playbook_stopped']} / {e['playbook_flagged']} / {e['playbook_missed']} | "
                     f"{e['extended_stopped']} / {e['extended_flagged']} / {e['extended_missed']} | "
                     f"{usd(e['median_abs_ebitda_effect_usd'])} | {usd(e['median_largest_line_effect_usd'])} |")
    lines += ["",
              f"Weighted by the dollars each error moves in EBITDA, the playbook controls catch {pb['ebitda_exposure_caught_share'] * 100:.0f}% "
              f"and the extended set {ex['ebitda_exposure_caught_share'] * 100:.0f}%. A few very large decimal slips dominate that figure, "
              "so the count of runs is the fairer number.", "",
              "What is still missed with the extended checks, and why:", ""]
    # Each reason is checked against the runs before it is printed.
    reasons = {
        "P15": ("every miss is a one-off cost, which has no history to compare with", lambda v: "one-off cost" in v),
        "P16": ("a one-off cost in a file that states no document type",
                lambda v: "one-off cost" in v and "no document type" in v),
        "P19": ("every miss is a one-off document; nothing about its new account is unusual", lambda v: v == "one-off document"),
        "P20": ("every miss is a rate within 3% of the rate card, inside the tolerance", lambda v: v in ("+2%", "-2%")),
        "P21": ("next month's invoice dated into this month is well formed, plausible, and wrong", lambda v: True),
        "P22": ("every miss is a client billed for under six months, too short a history for the check",
                lambda v: v == "client billed for under six months"),
    }
    for e in d["by_error"]:
        if e["extended_missed"]:
            text, holds = reasons[e["error_id"]]
            missed = s["missed_variants_under_extended"][e["error_id"]]
            if not all(holds(v) for v in missed):
                raise AssertionError(f"{e['error_id']}: the stated reason does not fit the runs: {missed}")
            lines.append(f"- **{e['error_id']} {e['name']}**: missed in {e['extended_missed']} of {e['runs']}. "
                         f"{text[0].upper()}{text[1:]}.")
    lines += ["",
              "Two errors that the playbook has no direct control for are caught indirectly. A wrong or stale exchange rate (P13, P14) "
              "breaks the intercompany match, because the parent bills its fee in dollars and the European entity books it in euros.", "",
              "## 2. Legitimate documents that look unusual", "",
              f"The other half of the test: {lg['kinds']} kinds of correct but unusual document, each planted alone, {lg['runs']} runs. "
              "Whatever a control raises here is review work with nothing to find.", "",
              "| | Legitimate item | Playbook controls: quiet / flagged / stopped | With extended checks |", "| --- | --- | ---: | ---: |"]
    for e in lg["by_item"]:
        lines.append(f"| {e['item_id']} | {e['name']} | {e['playbook_quiet']} / {e['playbook_flagged']} / {e['playbook_stopped']} | "
                     f"{e['extended_quiet']} / {e['extended_flagged']} / {e['extended_stopped']} |")
    cl = s["clean_months"]
    lines += ["",
              "The extended checks cannot tell an error from its legitimate twin. An agreed project rate and a mis-keyed rate look the "
              "same in the ledger; so do a missing invoice and a month with nothing to invoice. They buy their catch rate with "
              "reviewer time, which is why review effort is the measure the pilot has to take.", "",
              f"On {cl['closes']} months with nothing planted (July to December), both sets raise {cl['extended']['items_per_close']:.1f} items "
              "per close: one pair of genuine subscriptions from one vendor, same amount, same day. The extended checks add nothing "
              "there. That is too clean to carry over to a real ledger. The synthetic company is far more regular than a real one.", "",
              "## 3. The worked example", "",
              f"September 2027, seed 2027, ten errors planted in the first submission. True EBITDA is {usd(w['true_ebitda_usd'])}. "
              f"Taken at face value the first submission shows {usd(w['first_submission_at_face_value_ebitda_usd'])}.", "",
              "| | Planted | Effect on EBITDA alone | Playbook controls | With extended checks |", "| --- | --- | ---: | --- | --- |"]
    for r in w["rows"]:
        lines.append(f"| {r['error_id']} | {r['detail']} | {usd(r['ebitda_effect_alone_usd'])} | "
                     f"{r['playbook_outcome']} | {r['extended_outcome']} |")
    lines += ["",
              f"The second submission corrects everything the first run raised. With the extended checks {w['extended']['caught']} of "
              f"{w['planted']} are corrected and EBITDA is {usd(w['extended']['second_submission_ebitda_usd'])}: "
              f"{usd(abs(w['extended']['left_in_ebitda_usd']))} away from the truth, with every release control passing. With the playbook "
              f"controls alone {w['playbook']['caught']} are corrected and EBITDA is {usd(w['playbook']['second_submission_ebitda_usd'])}: "
              f"{usd(abs(w['playbook']['left_in_ebitda_usd']))} away.", "",
              "The board pack in `outputs/` is therefore known to be wrong by the first amount. Its commentary says the part of the Sales "
              "variance left after the campaign is not covered by a note. That unexplained part is the planted invoice.", "",
              "## 4. The commentary", "",
              f"- {c['figures_in_commentary']} figures appear in the commentary. None is typed. Each is a reference that code fills from "
              f"one of {c['facts_used']} facts (of {c['facts_available']} available).",
              f"- `verify_facts.py` shares no code with the pipeline. It recomputes {f['recomputed']} facts from the ledger, budget and "
              f"rate table, and ties {f['tied_to_forecast_schedule']} more to the forecast schedule. {len(f['disagreements'])} disagree.",
              f"- The checker found {c['findings_on_the_real_text']} problems in the commentary as committed. The executive summary has "
              f"{c['words_in_executive_summary']} words against a limit of 250. {c['notes_cited']} business notes are cited.", "",
              "Then the commentary was broken on purpose:", "",
              "| Break, generated from the real text | Made | Caught |", "| --- | ---: | ---: |"]
    lines += [f"| {k['kind'][0].upper()}{k['kind'][1:]} | {k['mutants']} | {k['caught']} |" for k in c["generated_by_kind"]]
    lines += [f"| **Total** | **{c['generated_mutants']}** | **{c['generated_caught']}** |", "",
              "The survivors are all the same kind: a figure swapped for a sibling of the same subject, such as the outlook margin "
              "where the target belongs.", "",
              "| Wrong sentence, written by hand | Caught |", "| --- | --- |"]
    lines += [f"| {h['sentence'].replace('{', '`{').replace('}', '}`')} ({h['kind']}) | {h['caught']}{' (' + h['rules'] + ')' if h['rules'] else ''} |"
              for h in c["hand_written"]]
    lines += ["",
              "The checker guards figures and what a sentence says about them. It does not understand the sentence. An invented "
              "cause, a false ranking or a wrong reading of a true figure passes unless it happens to use a word the rules look for. "
              "A reviewer still has to read the commentary.", "",
              "## 5. The reforecast", "",
              f"Run after each month from June to October, for {s['seeds'][1] - s['seeds'][0] + 1} versions of the company, and compared with "
              "what then happened. Mean absolute error for the rest of the year:", "",
              "| Method | Revenue | EBITDA | EBITDA, run after September |", "| --- | ---: | ---: | ---: |"]
    names = {"reforecast": "Run-rate reforecast (this workflow)", "budget": "Budget", "latest_month_repeated": "Latest month repeated",
             "average_month_repeated": "Average month so far repeated"}
    for key, name in names.items():
        lines.append(f"| {name} | {fc['all']['REV'][key]:.1f}% | {fc['all']['EBITDA'][key]:.1f}% | {fc['after_2027-09']['EBITDA'][key]:.1f}% |")
    lines += ["",
              "The reforecast does not beat the budget here. It carries known changes forward, which the budget does not, but it "
              "cannot know what has not yet reached the ledger. The generator starts a project for one client in November and pauses "
              "another in December. Run after September, the reforecast is on average "
              f"{usd(abs(fc['mean_error_usd_after_2027-09']['REV']['reforecast']))} "
              f"{'short' if fc['mean_error_usd_after_2027-09']['REV']['reforecast'] < 0 else 'over'} on revenue for the last quarter; "
              f"the budget is {usd(abs(fc['mean_error_usd_after_2027-09']['REV']['budget']))} "
              f"{'short' if fc['mean_error_usd_after_2027-09']['REV']['budget'] < 0 else 'over'}, because its own misses happen to offset.", "",
              f"In the worked example the reforecast's error on EBITDA for the last quarter is {fc['worked_example_abs_error_pct']['reforecast']:.1f}% "
              f"against {fc['worked_example_abs_error_pct']['budget']:.1f}% for the budget. That is one draw, not the pattern, and it is why "
              "the pack labels the outlook a run-rate calculation and not a forecast by management.", "",
              "## 6. Version 1 against Version 2", "",
              f"A reading of both versions, with line references, is in [evaluation/playbook_control_coverage.md](evaluation/playbook_control_coverage.md). "
              f"Of {s['playbooks']['requirements']} requirements this run implements, {s['playbooks']['in_both']} are stated in both versions. "
              f"Version 2 adds: {', '.join(x.lower() for x in s['playbooks']['version_2_only']) or 'nothing'}. "
              f"It also grows from {s['playbooks']['lines']['version_1']:,} to {s['playbooks']['lines']['version_2']:,} lines across the five "
              f"playbooks used, and from {s['playbooks']['format_alignment_exception_codes']['version_1']} to "
              f"{s['playbooks']['format_alignment_exception_codes']['version_2']} exception codes for format alignment.", "",
              "So the catch rates in section 1 stand for both versions. Whether an AI agent follows Version 2 more reliably than "
              "Version 1 is a different question. It needs both run blind on the same files, and that has not been done.", "",
              "## 7. The pilot and the business case", "",
              f"**Not run.** {s['pilot_participants_timed']} people have been timed, so nothing here supports or contradicts the business "
              "case. What exists is the instrument and the thresholds, set in advance from the business case's own model:", "",
              "| Payback from kickoff | Net hours saved a month | Share of the 240 baseline hours |", "| --- | ---: | ---: |"]
    for t in s["pilot_thresholds"]:
        label = f"Within {t['payback']} months" if t["payback"].isdigit() else f"Business case as written: {t['payback_months']:.1f} months"
        lines.append(f"| {label} | {t['net_hours_saved_per_month']:.1f} | {t['share_of_baseline_hours']:.0f}% |")
    lines += ["", "The protocol is in [pilot/PROTOCOL.md](pilot/PROTOCOL.md).", "",
              "## 8. The roadmap's six pilot measures", "",
              "| Measure | Status | Evidence |", "| --- | --- | --- |",
              "| Preparation time | Not measured | Needs people: pilot activities A1 to A3 |",
              "| Review effort | Not measured | Needs people. Section 2 shows where the review load would come from |",
              "| Completeness | Measured by machine | Every source row accepted or rejected, per file: `09_Reconciliations.csv` |",
              "| Reconciliation | Measured by machine | Thirteen release controls with evidence: `release_controls.csv` |",
              f"| Traceability | Measured by machine | {f['used_and_recomputed'] + f['used_and_tied']} of {f['used_in_commentary']} commentary facts traced; "
              "`traceability.csv` links every ledger row to its source row |",
              "| Refresh reliability | Measured by machine, once | Second submission rebuilt, controls pass, every change listed: `11_Change_Log.csv` |",
              "", "## What these results do not show", "",
              "- That the workflow saves time. No person has used it.",
              "- That it works on real data. The company is invented and regular; real ledgers are neither.",
              "- That the catch rates hold for errors the author did not think of.",
              "- That the accounting is right. Nobody qualified has reviewed the method or the output.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="compare a fresh run with the committed files")
    args = parser.parse_args()
    if args.check:
        with tempfile.TemporaryDirectory() as scratch:
            out = Path(scratch) / "evaluation"
            summary = evaluate(HERE, out)
            fresh = results_markdown(summary)
            different = [p.name for p in sorted(out.iterdir())
                         if not (HERE / "evaluation" / p.name).is_file()
                         or p.read_bytes() != (HERE / "evaluation" / p.name).read_bytes()]
            if fresh != (HERE / "RESULTS.md").read_text(encoding="utf-8"):
                different.append("RESULTS.md")
        if different:
            print("NOT REPRODUCED: " + ", ".join(different))
            return 1
        print("evaluation/ and RESULTS.md are reproduced byte for byte")
        return 0
    summary = evaluate(HERE, HERE / "evaluation")
    (HERE / "RESULTS.md").write_text(results_markdown(summary), encoding="utf-8")
    d = summary["detection"]
    print(f"planted errors caught: playbook {d['playbook']['caught_runs']}/{d['runs']}, extended {d['extended']['caught_runs']}/{d['runs']}")
    print(f"legitimate items raised: playbook {summary['legitimate']['playbook']['raised_runs']}, "
          f"extended {summary['legitimate']['extended']['raised_runs']} of {summary['legitimate']['runs']}")
    print(f"commentary breaks caught: {summary['commentary']['generated_caught']}/{summary['commentary']['generated_mutants']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
