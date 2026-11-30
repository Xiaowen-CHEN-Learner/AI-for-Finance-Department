import unittest
from datetime import date
from decimal import Decimal as D

from tests.support import co, planted, run, world
from harbor import forecast as fc
from harbor import variance as va
from harbor.consolidate import bridge_checks
from harbor.model import LedgerRecord


def record(entity, line, account, amount, group, qty=None, price=None, client="", rate_id="USD-PAR"):
    sign = -1 if line == "revenue" else 1
    return LedgerRecord("r", "2027-01", entity, line, account, "", "", client, "", "S" if client else "", "",
                        "", "", "d", "INV", date(2027, 1, 15), None if qty is None else D(qty),
                        None if price is None else D(price), "USD" if rate_id == "USD-PAR" else "EUR",
                        sign * D(amount), "f", 1, "m", rate_id, sign * D(group))


class Consolidation(unittest.TestCase):
    def test_statement_ties_by_three_routes(self):
        _books, _closed, clean = world()
        result = run(clean)
        self.assertEqual(bridge_checks(result.consolidation, list(co.ENTITIES)), [])
        totals = result.consolidation.totals
        self.assertEqual(totals["EBITDA"], totals["REV"] - totals["DC"] - totals["OPEX"] + totals["IC_RESIDUAL"])
        third_party = sum(-r.group_amount for r in result.ledger if r.report_line == "revenue")
        self.assertEqual(third_party, totals["REV"])

    def test_intercompany_is_eliminated_only_where_both_sides_agree(self):
        scenario, item = planted("P12", label="example-2")       # the subsidiary books 8,100 against 9,000
        result = run(scenario, "playbook")
        match = next(m for m in result.consolidation.ic_matching if m["buyer_entity"] == "HBS-AN")
        self.assertEqual((match["seller_amount_usd"], match["buyer_amount_usd"]), (D("9000.00"), D("8100.00")))
        self.assertEqual(match["matched_amount_usd"], D("8100.00"))
        self.assertEqual(match["status"], "open: owner to resolve, no plug posted")
        _books, _closed, clean = world()
        self.assertEqual(result.consolidation.totals["IC_RESIDUAL"], D("900.00"))
        journals = result.consolidation.eliminations
        self.assertEqual(sum(j["debit_usd"] for j in journals), sum(j["credit_usd"] for j in journals))

    def test_exchange_rate_must_be_approved_and_quoted_the_configured_way(self):
        _books, _closed, clean = world()
        for change, expect in ((("quote_direction", "EUR per 1 USD"), "quoted"), (("approval_status", "draft"), "not approved"),
                               (("rate", "1"), "rate of 1"), (("period", "2099-01"), "No average")):
            scenario = clean.copy()
            row = next(r for r in scenario.fx if r["rate_id"] == "FX-EURUSD-2027-09-AVE")
            row[change[0]] = change[1]
            result = run(scenario, "playbook")
            hit = [e for e in result.exceptions if e.code == "FX_RATE_INVALID"]
            self.assertEqual(len(hit), 1, change)
            self.assertIn(expect, hit[0].reason)
            self.assertEqual(hit[0].severity, "blocking")
            self.assertTrue(all(r.group_amount is None for r in result.ledger if r.entity_id == "HBS-EU"))

    def test_superseded_budget_blocks_the_run(self):
        scenario, _item = planted("P18")
        result = run(scenario, "playbook")
        self.assertIn("BUDGET_VERSION", {e.code for e in result.exceptions if e.severity == "blocking"})


class BridgeByHand(unittest.TestCase):
    """Two entities, two currencies, figures small enough to work out on paper."""

    def setUp(self):
        self.engagement = {"run": {"group_currency": "USD"},
                           "entities": {"A": {"functional_currency": "USD"}, "B": {"functional_currency": "EUR"}}}
        self.fx = [{"rate_id": "BUD", "from_currency": "EUR", "to_currency": "USD", "period": "2027", "rate_type": "budget", "rate": "1.10"},
                   {"rate_id": "R1", "from_currency": "EUR", "to_currency": "USD", "period": "2027-01", "rate_type": "average", "rate": "1.00"}]

        def plan(entity, line, account, hours, rate, amount, currency, client=""):
            return {"period": "2027-01", "entity_id": entity, "line": line, "group_account": account, "client_id": client,
                    "service_type": "S" if client else "", "hours": hours, "rate": rate, "amount": amount, "currency": currency}
        self.budget = [plan("A", "revenue", "4000", "100", "200", "20000", "USD", "X"),
                       plan("B", "revenue", "4000", "100", "100", "10000", "EUR", "Y"),
                       plan("A", "direct_cost", "5000", "100", "50", "5000", "USD"),
                       plan("B", "direct_cost", "5000", "100", "40", "4000", "EUR"),
                       plan("A", "opex", "6100", "", "", "1000", "USD"), plan("B", "opex", "6100", "", "", "1000", "EUR")]
        self.ledger = [record("A", "revenue", "4000", 23100, 23100, 110, 210, "X"),
                       record("B", "revenue", "4000", 9000, 9000, 90, 100, "Y", "R1"),
                       record("A", "direct_cost", "5000", 6600, 6600, 120, 55),
                       record("B", "direct_cost", "5000", 3600, 3600, 90, 40, rate_id="R1"),
                       record("A", "opex", "6100", 1200, 1200), record("B", "opex", "6100", 900, 900, rate_id="R1")]

    def test_each_effect_matches_the_paper_calculation(self):
        bridge = va.month_bridge("2027-01", self.ledger, self.budget, self.fx, self.engagement)
        self.assertEqual((bridge.budget["EBITDA"], bridge.actual["EBITDA"]), (D("19500"), D("19800")))
        want = {"rev_volume": 0, "rev_mix": 900, "rev_price": 1100, "rev_fx": -900, "del_volume": 60,
                "del_efficiency": 500, "del_rate": 600, "del_fx": -360, "spend|OPEX_SALES": 90, "opex_fx": -90,
                "rounding": 0}
        for name, value in want.items():
            self.assertEqual(bridge.effects[name], D(value), name)
        steps = {r["step"]: r["effect_on_ebitda_usd"] for r in va.walk(bridge)}
        self.assertEqual(steps["fx"], D("-450"))
        self.assertEqual(sum(v for k, v in steps.items() if k != "actual"), steps["actual"])

    def test_a_client_outside_the_budget_has_no_price_effect(self):
        ledger = self.ledger + [record("A", "revenue", "4000", 3000, 3000, 20, 150, "NEW")]
        bridge = va.month_bridge("2027-01", ledger, self.budget, self.fx, self.engagement)
        self.assertEqual(bridge.clients[("NEW", "S")]["price"], 0)
        self.assertEqual(bridge.effects["rev_price"], D("1100"))
        self.assertEqual(bridge.effects["rev_volume"] + bridge.effects["rev_mix"], D("900") + D("3000"))


class BridgeOnTheCompany(unittest.TestCase):
    def test_walk_adds_up_to_actual_ebitda_every_month_and_year_to_date(self):
        for seed in (2027, 3):
            books, closed, clean = world(seed)
            result = run(clean, "extended", seed)
            inputs = result.inputs
            total = None
            for month in range(1, 10):
                period = co.period_label(month)
                ledger = result.ledger if month == 9 else [r for r in closed if r.fiscal_period == period]
                bridge = va.month_bridge(period, ledger, inputs.budget, inputs.fx, inputs.engagement)
                rows = va.walk(bridge)
                self.assertEqual(sum(r["effect_on_ebitda_usd"] for r in rows[:-1]), rows[-1]["effect_on_ebitda_usd"])
                self.assertLess(abs(bridge.effects["rounding"]), D("1"))
                total = bridge if total is None else total + bridge
            rows = va.walk(total)
            self.assertEqual(sum(r["effect_on_ebitda_usd"] for r in rows[:-1]), rows[-1]["effect_on_ebitda_usd"])
            self.assertEqual(va.month_bridge("2027-09", result.ledger, inputs.budget, inputs.fx, inputs.engagement,
                                             result.consolidation.totals).actual["EBITDA"], result.consolidation.totals["EBITDA"])

    def test_labels_and_percentages_follow_the_playbook(self):
        self.assertEqual(va.percent(D("5"), D("0")), "N/M")
        self.assertEqual(va.percent(D("-5"), D("-50")), "-10.0%")
        self.assertEqual(va.label("REV", D("-1")), "unfavourable")
        self.assertEqual(va.label("DC", D("-1")), "favourable")
        self.assertEqual(va.label("OPEX_IT", D("0")), "on budget")


class Reforecast(unittest.TestCase):
    def test_outlook_is_actual_to_date_plus_forecast(self):
        books, closed, clean = world()
        result = run(clean)
        inputs = result.inputs
        rows = fc.reforecast("2027-09", closed + result.ledger, inputs.budget, inputs.fx, inputs.engagement)
        self.assertEqual(sorted({r["period"] for r in rows}), ["2027-10", "2027-11", "2027-12"])
        by = {(r["period"], r["line_id"]): r["forecast_usd"] for r in rows}
        for period in ("2027-10", "2027-11", "2027-12"):
            self.assertLessEqual(abs(by[(period, "REV")] - by[(period, "DC")] - by[(period, "OPEX")] - by[(period, "EBITDA")]), D("0.02"))

    def test_one_large_document_does_not_become_a_run_rate(self):
        books, closed, clean = world()
        result = run(clean)
        inputs = result.inputs
        rows = fc.reforecast("2027-09", closed + result.ledger, inputs.budget, inputs.fx, inputs.engagement)
        it = next(r["forecast_usd"] for r in rows if r["period"] == "2027-10" and r["line_id"] == "OPEX_IT")
        september = result.consolidation.totals["OPEX_IT"]
        self.assertLess(it, september - D("20000"))            # the 24,000 licence is not carried forward


if __name__ == "__main__":
    unittest.main()
