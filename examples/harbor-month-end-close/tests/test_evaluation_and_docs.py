import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import ROOT, er, planted, run, world
import run_close
from harbor import evaluate as ev
from harbor import example, legit, playbooks

SUMMARY = json.loads((ROOT / "evaluation" / "summary.json").read_text(encoding="utf-8"))


class Planting(unittest.TestCase):
    def test_every_error_changes_the_files_and_is_reproducible(self):
        for error_id in er.CATALOG:
            first, item = planted(error_id)
            second, again = planted(error_id)
            self.assertEqual(er.fingerprint(first), er.fingerprint(second), error_id)
            self.assertEqual(item.detail, again.detail)
            _books, _closed, clean = world()
            self.assertNotEqual(er.fingerprint(first), er.fingerprint(clean), error_id)

    def test_an_error_can_be_planted_again_exactly_for_the_second_submission(self):
        books, clean, first = example.scenarios()
        for item in first.planted:
            alone = er.replant(clean, [item])
            self.assertEqual(alone.planted[0].detail, item.detail, item.error_id)

    def test_known_outcomes(self):
        expected = {"P01": ("stopped", "stopped"), "P10": ("missed", "flagged"), "P17": ("missed", "flagged"),
                    "P18": ("stopped", "stopped"), "P21": ("missed", "missed")}
        for error_id, (playbook, extended) in expected.items():
            scenario, item = planted(error_id)
            self.assertEqual(er.outcome(item, run(scenario, "playbook").exceptions)[0], playbook, error_id)
            self.assertEqual(er.outcome(item, run(scenario, "extended").exceptions)[0], extended, error_id)

    def test_an_exception_on_another_row_does_not_count_as_a_catch(self):
        scenario, item = planted("P21")
        other = [e for e in run(scenario, "extended").exceptions]
        self.assertTrue(other)                                   # the twin subscriptions are still flagged
        self.assertEqual(er.outcome(item, other)[0], "missed")

    def test_legitimate_items_plant_and_score(self):
        _books, _closed, clean = world()
        for item_id in legit.CATALOG:
            scenario = clean.copy()
            item = legit.plant(scenario, item_id, 2027)
            result = run(scenario, "none")
            self.assertTrue(item.name)
            self.assertLess(abs(result.consolidation.totals["IC_RESIDUAL"]), 1, item_id)   # still a consistent month


class Summary(unittest.TestCase):
    def test_one_seed_reproduces_its_rows_of_the_committed_results(self):
        rows, _alarms = ev.detection([101])
        import csv
        with (ROOT / "evaluation" / "detection_runs.csv").open(encoding="utf-8", newline="") as handle:
            committed = [r for r in csv.DictReader(handle) if r["seed"] == "101"]
        self.assertEqual(len(rows), len(committed))
        for mine, theirs in zip(rows, committed):
            for name in ("error_id", "detail", "playbook_outcome", "extended_outcome"):
                self.assertEqual(str(mine[name]), theirs[name])

    def test_headline_counts_are_internally_consistent(self):
        d = SUMMARY["detection"]
        self.assertEqual(d["runs"], d["error_types"] * d["seeds"])
        for mode in ("playbook", "extended"):
            self.assertEqual(d[mode]["stopped_runs"] + d[mode]["flagged_runs"] + d[mode]["missed_runs"], d["runs"])
            self.assertEqual(sum(e[f"{mode}_missed"] for e in d["by_error"]), d[mode]["missed_runs"])
        self.assertGreaterEqual(d["extended"]["caught_runs"], d["playbook"]["caught_runs"])
        self.assertEqual(SUMMARY["pilot_participants_timed"], 0)

    def test_the_worked_example_residual_is_what_the_outputs_show(self):
        with (ROOT / "outputs" / example.PERIOD / "submission-2" / "08_Group_Summary.csv").open(encoding="utf-8") as handle:
            ebitda = next(line for line in handle if line.startswith("EBITDA,")).rstrip().split(",")[-1]
        self.assertEqual(float(ebitda), SUMMARY["worked_example"]["extended"]["second_submission_ebitda_usd"])
        self.assertAlmostEqual(SUMMARY["worked_example"]["extended"]["left_in_ebitda_usd"],
                               float(ebitda) - SUMMARY["worked_example"]["true_ebitda_usd"], places=2)


class Documents(unittest.TestCase):
    def test_readme_figures_match_the_results(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        d, lg, c, w = SUMMARY["detection"], SUMMARY["legitimate"], SUMMARY["commentary"], SUMMARY["worked_example"]
        fc, pb = SUMMARY["forecast"]["all"]["EBITDA"], SUMMARY["playbooks"]
        for expected in (
            f"{d['playbook']['caught_runs']} of {d['runs']} runs ({d['playbook']['caught_share'] * 100:.0f}%)",
            f"{len(d['playbook']['types_never_caught'])} of {d['error_types']} kinds of error are never caught",
            f"{d['extended']['caught_runs']} of {d['runs']} ({d['extended']['caught_share'] * 100:.0f}%)",
            f"on {lg['extended']['raised_share'] * 100:.0f}% of legitimate unusual documents",
            f"do so on {lg['playbook']['raised_share'] * 100:.0f}%",
            f"${abs(w['extended']['left_in_ebitda_usd']):,.0f} of EBITDA",
            f"{c['figures_in_commentary']} figures",
            f"{c['generated_caught']} of {c['generated_mutants']} mechanical breaks",
            f"{c['hand_written_caught']} of {len(c['hand_written'])} sentences",
            f"{fc['reforecast']:.1f}% mean error on EBITDA against {fc['budget']:.1f}%",
            f"{pb['in_both']} of {pb['requirements']} requirements are in both",
        ):
            self.assertIn(expected, readme)

    def test_relative_links_resolve(self):
        files = [ROOT / n for n in ("README.md", "RESULTS.md", "ENGAGEMENT_BRIEF.md")] + sorted((ROOT / "docs").glob("*.md")) \
            + sorted((ROOT / "pilot").glob("*.md")) + [ROOT / "evaluation" / "playbook_control_coverage.md"]
        for path in files:
            for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", path.read_text(encoding="utf-8")):
                if not target.startswith(("http://", "https://", "mailto:")):
                    self.assertTrue((path.parent / target).exists(), f"{path.name}: {target}")

    def test_every_playbook_reference_still_resolves(self):
        rows, _extra, summary = playbooks.coverage()
        self.assertEqual(summary["not_found"], [])
        self.assertEqual(summary, {k: v for k, v in SUMMARY["playbooks"].items()})
        for row in rows:
            for column in ("version_1", "version_2"):
                if row[column] != "not found":
                    name, line = row[column].rsplit(":", 1)
                    self.assertTrue((playbooks.REPO / name).is_file())
                    self.assertGreater(int(line), 0)

    def test_every_party_in_the_data_carries_a_synthetic_name(self):
        import csv
        allowed = re.compile(r"^(Client|CLIENT|Vendor|Leverancier) \d\d\b|^(Payroll journal|Salarisjournaal)$|^Harbor ")
        with (ROOT / "data" / "closed_periods.csv").open(encoding="utf-8", newline="") as handle:
            names = {row["counterparty"] for row in csv.DictReader(handle)}
        with (ROOT / "outputs" / example.PERIOD / "submission-2" / "05_Combined_Data.csv").open(encoding="utf-8", newline="") as handle:
            names |= {row["counterparty"] for row in csv.DictReader(handle)}
        self.assertGreater(len(names), 40)
        for name in names:
            self.assertRegex(name, allowed)
        self.assertTrue(json.loads((ROOT / "config" / "engagement.json").read_text(encoding="utf-8"))["run"]["synthetic"])


class Pilot(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "pilot"))
        import compare_to_business_case as pilot
        self.pilot = pilot
        self.module, self.config = pilot.load_case()

    def test_thresholds_agree_with_the_business_case(self):
        base = self.module.evaluate(self.config, "B")
        self.assertEqual(base["net_hours_saved"], 110)
        self.assertAlmostEqual(float(base["kickoff_payback_months"]), 10.5, places=1)
        needed = self.pilot.hours_for_payback(self.module, self.config, 12)
        self.assertAlmostEqual(float(needed), 96.3, places=1)           # 48.15 supplier hours at a 50% cash share
        result = self.module.evaluate(self.config, "B", time_multiplier=needed / 110)
        self.assertLessEqual(result["kickoff_payback_months"], 12)

    def test_activity_baseline_adds_up_to_the_business_case(self):
        hours = sum(int(r["baseline_hours_per_month"]) for r in self.pilot.baseline().values())
        self.assertEqual(hours, self.config["baseline"]["monthly_workflow_hours"])

    def test_timings_convert_as_documented_and_the_illustration_says_what_it_is(self):
        found = self.pilot.from_timings(ROOT / "pilot" / "illustration_not_measured.csv", self.module, self.config)
        self.assertTrue(found["illustration"])
        self.assertAlmostEqual(float(found["implied_net_hours"]), 50 * 0.75 + 95 * 0.5 + 55 / 3 + 40 * (2 / 3), places=6)
        out = subprocess.run([sys.executable, str(ROOT / "pilot" / "compare_to_business_case.py"),
                              str(ROOT / "pilot" / "illustration_not_measured.csv")], capture_output=True, text=True, check=True)
        self.assertIn("ILLUSTRATION ONLY", out.stdout)
        nothing = subprocess.run([sys.executable, str(ROOT / "pilot" / "compare_to_business_case.py")],
                                 capture_output=True, text=True, check=True)
        self.assertIn("Nothing has been measured yet", nothing.stdout)

    def test_pilot_material_can_be_built_for_another_seed(self):
        with tempfile.TemporaryDirectory() as scratch:
            code = f"from harbor import example; example.SEED = 3031; example.build({scratch!r})"
            subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)
            self.assertTrue((Path(scratch) / "data" / "2027-09" / "submission-2" / "exports").is_dir())


class Reproducible(unittest.TestCase):
    def test_config_data_and_outputs_are_rebuilt_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as scratch:
            fresh = Path(scratch)
            example.build(fresh)
            (fresh / "commentary").mkdir()
            name = f"{example.PERIOD}.md"
            (fresh / "commentary" / name).write_bytes((ROOT / "commentary" / name).read_bytes())
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                run_close.run(fresh, fresh / "outputs")
            for folder in ("config", "data", "outputs"):
                self.assertEqual(run_close.same(fresh / folder, ROOT / folder), [], folder)


if __name__ == "__main__":
    unittest.main()
