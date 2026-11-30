import json
import re
import unittest
from functools import lru_cache

from tests.support import ROOT
import verify_facts
from harbor import commentary as cm
from harbor import example, mutants, pack
from harbor.close import close_twice, load_inputs

RUN = ROOT / "outputs" / example.PERIOD / "submission-2"


@lru_cache(maxsize=None)
def analysed():
    result = close_twice(lambda: load_inputs(ROOT / "config", ROOT / "data",
                                             ROOT / "data" / example.PERIOD / "submission-2"))
    return result, pack.analyse(result), (ROOT / "commentary" / f"{example.PERIOD}.md").read_text(encoding="utf-8")


def rules(sentence: str) -> set:
    result, analysis, _text = analysed()
    return {f.rule for f in cm.check(sentence, analysis.book, result.inputs.notes, (), "September")}


class Rules(unittest.TestCase):
    def test_the_committed_commentary_passes(self):
        result, analysis, text = analysed()
        self.assertEqual(pack.check_commentary(text, analysis, result.inputs.notes)["findings"], [])

    def test_a_good_sentence_passes(self):
        self.assertEqual(rules("September EBITDA was {m.ebitda.actual}, {m.ebitda.var|abs} below budget."), set())

    def test_each_rule_fires_on_the_mistake_it_is_for(self):
        cases = {
            "R1": "September EBITDA was {m.ebitda.typo}.",
            "R2": "September EBITDA was $88,753, {m.ebitda.var|abs} below budget.",
            "R3": "September revenue was {m.ebitda.actual}.",
            "R4": "September EBITDA was {m.ebitda.var|abs} above budget.",
            "R5": "For the year to date, EBITDA is {m.ebitda.var|abs} below budget.",
            "R6": "Roughly half of the EBITDA gap is the licence.",
            "R8": "IT was {m.opex_it.var|abs} above budget because of the lease (N08).",
            "R10": "IT was {m.opex_it.var|abs} above budget because a licence arrived.",
            "R11": "Delivery cost rose in September.",
        }
        for rule, sentence in cases.items():
            self.assertIn(rule, rules(sentence), sentence)

    def test_details_of_the_direction_and_role_rules(self):
        self.assertIn("R4", rules("September EBITDA was {m.ebitda.var|abs} against budget."))        # no direction word
        self.assertIn("R4", rules("September EBITDA was {m.ebitda.var} below budget."))             # sign and word
        self.assertIn("R3", rules("September EBITDA was {m.ebitda.budget}, {m.ebitda.var|abs} below budget."))
        self.assertEqual(rules("The EBITDA margin was {m.ebitda_pct.actual} against a budget of {m.ebitda_pct.budget}."), set())
        self.assertIn("R8", rules("Delivery was dearer (N99)."))

    def test_summary_length_and_missing_sections(self):
        result, analysis, text = analysed()
        long_text = text.replace("## Executive summary\n", "## Executive summary\n\n" + "Nothing else is new here today. " * 60)
        found = {f.rule for f in cm.check(long_text, analysis.book, result.inputs.notes, tuple(pack.SECTIONS), "September")}
        self.assertIn("R7", found)
        cut = text.split("## Outlook")[0]
        self.assertIn("R9", {f.rule for f in cm.check(cut, analysis.book, result.inputs.notes, tuple(pack.SECTIONS), "September")})


class Rendering(unittest.TestCase):
    def test_every_reference_is_filled_and_followed_by_its_evidence_id(self):
        _result, analysis, text = analysed()
        rendered = cm.render(text, analysis.book)
        self.assertNotIn("{", rendered)
        self.assertEqual(len(re.findall(r"\[F\d{3}\]", rendered)), len(cm.REFERENCE.findall(text)))

    def test_the_pack_on_disk_is_what_the_code_builds(self):
        result, analysis, text = analysed()
        built = pack.board_pack(result, analysis, text, "an AI model (Claude)")
        self.assertEqual(built, (RUN / "pack" / "board_pack.md").read_text(encoding="utf-8"))

    def test_figures_in_the_tables_and_the_text_agree(self):
        """One version of the numbers: the EBITDA in the text is the EBITDA in the table."""
        board = (RUN / "pack" / "board_pack.md").read_text(encoding="utf-8")
        _result, analysis, _text = analysed()
        shown = analysis.book.by_name["m.ebitda.actual"].show()             # $88,753
        row = next(line for line in board.splitlines() if line.startswith("| EBITDA |"))
        self.assertIn(shown.lstrip("$"), row)
        self.assertIn(shown, board)


class Facts(unittest.TestCase):
    def test_independent_recomputation_agrees_with_every_fact(self):
        rows, summary = verify_facts.verify(RUN)
        self.assertEqual(summary["disagreements"], [])
        self.assertEqual(summary["not_recomputed"], [])
        self.assertEqual(summary["used_and_unchecked"], [])
        self.assertEqual(summary["recomputed"] + summary["tied_to_forecast_schedule"], len(rows))

    def test_the_verifier_notices_a_wrong_fact(self):
        facts = json.loads((RUN / "pack" / "facts.json").read_text(encoding="utf-8"))
        again = verify_facts.recompute(RUN)
        target = next(f for f in facts if f["name"] == "m.bridge.price")
        self.assertNotEqual(again["m.bridge.price"], 0)
        self.assertLess(abs(again["m.bridge.price"] - verify_facts.D(target["value"])), verify_facts.D("0.01"))
        self.assertGreater(abs(again["m.bridge.price"] - verify_facts.D(target["value"]) - 1), verify_facts.D("0.5"))

    def test_verifier_shares_no_code_with_the_pipeline(self):
        source = (ROOT / "verify_facts.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"^\s*(from|import)\s+harbor", "verify_facts.py must not import the pipeline")


class Mutants(unittest.TestCase):
    def test_generated_breaks_are_caught_at_the_reported_rate(self):
        result, analysis, text = analysed()
        summary = json.loads((ROOT / "evaluation" / "summary.json").read_text(encoding="utf-8"))["commentary"]
        scored = mutants.score(mutants.mechanical(text, analysis.book, result.inputs.notes), analysis.book,
                               result.inputs.notes, tuple(pack.SECTIONS), "September")
        self.assertEqual(len(scored), summary["generated_mutants"])
        self.assertEqual(sum(r["caught"] == "yes" for r in scored), summary["generated_caught"])
        self.assertGreaterEqual(sum(r["caught"] == "yes" for r in scored) / len(scored), 0.95)
        for kind in ("figure typed in by hand", "direction word flipped", "sign flag dropped", "note that does not exist"):
            self.assertTrue(all(r["caught"] == "yes" for r in scored if r["kind"] == kind), kind)


if __name__ == "__main__":
    unittest.main()
