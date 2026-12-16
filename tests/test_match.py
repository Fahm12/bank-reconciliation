import unittest
from datetime import date
from decimal import Decimal

from bank_recon.match import content_tokens, reconcile, similarity
from bank_recon.model import Txn


def txn(key, day, amount, text, source="bank"):
    return Txn(key=key, day=day, amount=Decimal(amount), text=text, source=source, raw={"id": key})


class SimilarityTests(unittest.TestCase):
    def test_same_text(self):
        self.assertEqual(similarity("شيك النور", "شيك النور"), 1.0)

    def test_bank_short_form_matches_ledger_long_form(self):
        bank = "شيك النور"
        ledger = "شيك شركه النور للتجاره inv 1364"
        self.assertGreater(similarity(bank, ledger), 0.55)

    def test_article_is_ignored(self):
        self.assertEqual(content_tokens("الامل"), content_tokens("امل"))

    def test_different_vendors_score_low(self):
        self.assertLess(similarity("شيك السلام للنقل", "شيك الرياض للمقاولات"), 0.55)


class ReconcileTests(unittest.TestCase):
    def test_same_day_match(self):
        bank = [txn("b1", date(2026, 9, 2), "-100.00", "شيك النور")]
        ledger = [txn("l1", date(2026, 9, 2), "-100.00", "شيك شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(result.matches[0].rule, "same-day")
        self.assertEqual(result.bank_only, [])
        self.assertEqual(result.ledger_only, [])

    def test_late_posting_matches_inside_window(self):
        bank = [txn("b1", date(2026, 9, 6), "-100.00", "شيك النور")]
        ledger = [txn("l1", date(2026, 9, 2), "-100.00", "شيك شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(result.matches[0].rule, "date-window")
        self.assertEqual(result.matches[0].day_gap, 4)

    def test_outside_window_is_not_matched(self):
        bank = [txn("b1", date(2026, 9, 20), "-100.00", "شيك النور")]
        ledger = [txn("l1", date(2026, 9, 2), "-100.00", "شيك شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(result.matches, [])
        self.assertEqual(len(result.bank_only), 1)
        self.assertEqual(len(result.ledger_only), 1)

    def test_different_amount_is_not_matched(self):
        bank = [txn("b1", date(2026, 9, 2), "-100.00", "شيك النور")]
        ledger = [txn("l1", date(2026, 9, 2), "-101.00", "شيك شركه النور للتجاره", "ledger")]
        self.assertEqual(reconcile(bank, ledger).matches, [])

    def test_best_text_wins_over_nearest_date(self):
        bank = [txn("b1", date(2026, 9, 2), "-100.00", "شيك النور")]
        ledger = [
            txn("l1", date(2026, 9, 2), "-100.00", "شيك الرياض للمقاولات", "ledger"),
            txn("l2", date(2026, 9, 5), "-100.00", "شيك شركه النور للتجاره", "ledger"),
        ]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(result.matches[0].ledger.key, "l2")

    def test_one_line_cannot_be_used_twice(self):
        bank = [
            txn("b1", date(2026, 9, 2), "-100.00", "شيك النور"),
            txn("b2", date(2026, 9, 2), "-100.00", "شيك النور"),
        ]
        ledger = [txn("l1", date(2026, 9, 2), "-100.00", "شيك شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(len(result.bank_only), 1)

    def test_amount_only_rule_for_unambiguous_amounts(self):
        bank = [txn("b1", date(2026, 9, 2), "-777.00", "غير واضح")]
        ledger = [txn("l1", date(2026, 9, 2), "-777.00", "بيان مختلف تماما", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.matches), 1)
        self.assertEqual(result.matches[0].rule, "amount-only")

    def test_amount_only_refuses_ambiguous_amounts(self):
        bank = [
            txn("b1", date(2026, 9, 2), "-777.00", "غير واضح"),
            txn("b2", date(2026, 9, 2), "-777.00", "غير واضح"),
        ]
        ledger = [txn("l1", date(2026, 9, 2), "-777.00", "بيان مختلف", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(result.matches, [])

    def test_amount_difference_becomes_a_suggestion(self):
        bank = [txn("b1", date(2026, 9, 2), "-1000.00", "سداد فاتوره النور للتجاره")]
        ledger = [txn("l1", date(2026, 9, 2), "-1015.00", "سداد فاتوره شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(result.matches, [])
        self.assertEqual(len(result.suggestions), 1)
        self.assertEqual(result.suggestions[0].amount_gap, Decimal("15.00"))

    def test_duplicate_on_the_statement_is_reported(self):
        bank = [
            txn("b1", date(2026, 9, 2), "-100.00", "شيك النور"),
            txn("b2", date(2026, 9, 2), "-100.00", "شيك النور"),
        ]
        ledger = [txn("l1", date(2026, 9, 2), "-100.00", "شيك شركه النور للتجاره", "ledger")]
        result = reconcile(bank, ledger)
        self.assertEqual(len(result.duplicates), 1)


if __name__ == "__main__":
    unittest.main()
