import unittest
from decimal import Decimal

from tests.support import co, ds, er, planted, run, world
from harbor.ingest import parse_amount, parse_number

US = {"amount_convention": "parentheses_credit", "decimal_separator": ".", "thousands_separator": ",",
      "strip_tokens": ["$"]}


class Generator(unittest.TestCase):
    def test_same_seed_gives_same_books(self):
        a, b = co.Books(7), co.Books(7)
        self.assertEqual([(r.doc_no, r.amount) for r in a.records], [(r.doc_no, r.amount) for r in b.records])
        self.assertNotEqual([r.amount for r in a.records], [r.amount for r in co.Books(8).records])

    def test_budget_intercompany_nets_to_zero_in_group_currency(self):
        for month in range(1, 13):
            rows = [r for r in co.budget_rows() if r["period"] == co.period_label(month)]
            def usd(r):
                return Decimal(r["amount"]) * (co.BUDGET_FX if r["currency"] == "EUR" else 1)
            income = sum(usd(r) for r in rows if r["line"] == "ic_revenue")
            expense = sum(usd(r) for r in rows if r["line"] == "ic_expense")
            self.assertEqual(income, expense)

    def test_every_document_number_is_unique_within_an_entity(self):
        books, _closed, _clean = world()
        keys = [(r.entity, r.doc_no) for r in books.records]
        self.assertEqual(len(keys), len(set(keys)))


class Parsing(unittest.TestCase):
    def test_numbers_in_the_approved_notation(self):
        self.assertEqual(parse_number("1.234,50", ",", "."), Decimal("1234.50"))
        self.assertEqual(parse_number("-12", ".", ","), Decimal("-12"))
        self.assertEqual(parse_amount("($2,460.00)", US), Decimal("-2460.00"))
        self.assertEqual(parse_amount("$896.00", US), Decimal("896.00"))

    def test_malformed_numbers_are_refused_not_repaired(self):
        for text in ("12,34.50", "1.234,50", "TBC", "", "1,234.5.6", "-$5.00", "5 USD"):
            self.assertIsNone(parse_amount(text, US), text)
        self.assertIsNone(parse_number("19,516.80", ",", "."))        # US notation in a European file


class CleanMonth(unittest.TestCase):
    def test_the_aligned_ledger_equals_the_generator_truth(self):
        for seed, month in ((2027, 9), (5, 3), (11, 12)):
            books, _closed, clean = world(seed, month)
            result = run(clean, "extended", seed)
            truth = {(r.entity_id, r.doc_no): r for r in ds.truth_ledger(books, [month])}
            self.assertEqual(len(result.ledger), len(truth))
            for record in result.ledger:
                want = truth[(record.entity_id, record.doc_no)]
                for name in ("report_line", "group_account", "department", "client_id", "service_type",
                             "counterparty_entity_id", "posting_date", "quantity", "unit_price",
                             "functional_amount", "group_amount", "fx_rate_id", "functional_currency"):
                    self.assertEqual(getattr(record, name), getattr(want, name), (seed, month, record.doc_no, name))

    def test_a_clean_month_is_ready_for_review_and_rejects_nothing(self):
        _books, _closed, clean = world()
        for mode in ("playbook", "extended"):
            result = run(clean, mode)
            self.assertEqual(result.status, "Prepared — awaiting finance review")
            self.assertEqual(result.ingest.rejected, [])
            self.assertEqual({e.code for e in result.exceptions}, {"DUPLICATE_POSSIBLE"})

    def test_every_source_row_has_exactly_one_disposition(self):
        for error_id in er.CATALOG:
            scenario, _item = planted(error_id)
            result = run(scenario)
            for row in result.ingest.reconciliation:
                self.assertEqual(row["source_rows"], row["accepted_rows"] + row["rejected_rows"], error_id)
                self.assertEqual(row["source_absolute"], row["accepted_absolute"] + row["rejected_absolute"], error_id)
            read = sum(s["data_rows"] for s in result.ingest.sources if s["status"] == "read")
            self.assertEqual(read, len(result.ingest.traceability), error_id)
            self.assertEqual(len(result.ledger), sum(1 for t in result.ingest.traceability if t["disposition"] == "ACCEPTED"))


class DuplicateRules(unittest.TestCase):
    def test_exact_copy_keeps_the_first_row_and_lists_the_other(self):
        scenario, item = planted("P01")
        result = run(scenario, "playbook")
        rejected = [r for r in result.ingest.rejected if r["error_codes"] == "DUPLICATE_EXACT"]
        self.assertEqual(len(rejected), 1)
        self.assertTrue(rejected[0]["retained_row"])
        _books, _closed, clean = world()
        self.assertEqual(result.consolidation.totals["EBITDA"], run(clean, "playbook").consolidation.totals["EBITDA"])

    def test_key_collision_holds_every_version(self):
        scenario, item = planted("P02")
        result = run(scenario, "playbook")
        held = [r for r in result.ingest.rejected if "DUPLICATE_CONFLICT" in r["error_codes"]]
        self.assertEqual(len(held), 2)
        self.assertEqual({r["business_key"] for r in held}, set(item.keys))

    def test_a_document_from_a_closed_period_is_held(self):
        books, closed, clean = world()
        scenario = clean.copy()
        table = scenario.tables["HBS-US_costs_2027-09.csv"]
        table.rows[0]["cells"]["Doc No"] = next(r.doc_no for r in closed if r.entity_id == "HBS-US" and r.report_line == "opex")
        co.refresh_trailer(table)
        codes = {e.code for e in run(scenario, "playbook").exceptions}
        self.assertIn("DUPLICATE_PRIOR_IMPORT", codes)


class Release(unittest.TestCase):
    def test_one_rejected_row_holds_the_batch_unless_partial_release_is_approved(self):
        scenario, _item = planted("P06")                         # an unmapped account: rejected, nothing blocking
        result = run(scenario, "playbook")
        self.assertEqual(len(result.ingest.rejected), 1)
        self.assertFalse([e for e in result.exceptions if e.severity == "blocking"])
        self.assertEqual(result.status, "Draft — incomplete")
        _books, closed, _clean = world()
        inputs = ds.memory_inputs(scenario.books, scenario.month, "playbook", tables=scenario.tables, closed=closed)
        inputs.engagement["allow_partial_batch_release"] = True
        from harbor.close import run_close
        self.assertEqual(run_close(inputs).status, "Prepared — awaiting finance review")


class FileLevelControls(unittest.TestCase):
    def test_rows_lost_after_the_total_block_the_file(self):
        scenario, item = planted("P09")
        result = run(scenario, "playbook")
        self.assertEqual(result.status, "Draft — incomplete")
        hit = [e for e in result.exceptions if e.code == "RECON_INCOMPLETE" and e.source_id == item.source_id]
        self.assertEqual([e.severity for e in hit], ["blocking"])

    def test_an_unreadable_amount_is_never_treated_as_zero(self):
        scenario, item = planted("P03")
        result = run(scenario, "playbook")
        row = next(r for r in result.ingest.reconciliation if r["source_id"] == item.source_id)
        self.assertEqual(row["unknown_amount_count"], 1)
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual(result.status, "Draft — incomplete")

    def test_a_changed_layout_blocks_the_file_and_reads_nothing_from_it(self):
        _books, _closed, clean = world()
        scenario = clean.copy()
        table = scenario.tables["HBS-EU_kosten_2027-09.csv"]
        table.header[table.header.index("Debet")] = "Bedrag"
        result = run(scenario, "playbook")
        self.assertIn("SCHEMA_MISMATCH", {e.code for e in result.exceptions})
        self.assertFalse([r for r in result.ledger if r.source_id == table.filename])
        self.assertEqual(result.status, "Draft — incomplete")

    def test_a_missing_file_is_reported_not_read_as_zero(self):
        _books, _closed, clean = world()
        scenario = clean.copy()
        del scenario.tables["HBS-AN_month_end_2027-09.csv"]
        result = run(scenario, "playbook")
        self.assertIn("SOURCE_MISSING", {e.code for e in result.exceptions})
        self.assertEqual(result.status, "Draft — incomplete")


if __name__ == "__main__":
    unittest.main()
