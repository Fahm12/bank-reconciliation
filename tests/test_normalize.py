import unittest
from datetime import date
from decimal import Decimal

from bank_recon.normalize import normalize_text, parse_amount, parse_date, signed_amount


class ParseAmountTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_amount("1234.50"), Decimal("1234.50"))

    def test_arabic_indic_digits_and_separators(self):
        self.assertEqual(parse_amount("١٬٢٣٤٫٥٠"), Decimal("1234.50"))

    def test_currency_suffix(self):
        self.assertEqual(parse_amount("1,234.50 ج.م"), Decimal("1234.50"))
        self.assertEqual(parse_amount("EGP 99"), Decimal("99.00"))

    def test_parentheses_negative(self):
        self.assertEqual(parse_amount("(1,234.50)"), Decimal("-1234.50"))

    def test_trailing_minus_negative(self):
        self.assertEqual(parse_amount("1234.50-"), Decimal("-1234.50"))

    def test_numeric_input(self):
        self.assertEqual(parse_amount(12), Decimal("12.00"))
        self.assertEqual(parse_amount(12.5), Decimal("12.50"))

    def test_blank_and_garbage(self):
        self.assertIsNone(parse_amount(""))
        self.assertIsNone(parse_amount(None))
        self.assertIsNone(parse_amount("n/a"))


class ParseDateTests(unittest.TestCase):
    def test_day_first(self):
        self.assertEqual(parse_date("01/12/2026"), date(2026, 12, 1))

    def test_iso(self):
        self.assertEqual(parse_date("2026-12-01"), date(2026, 12, 1))

    def test_month_name(self):
        self.assertEqual(parse_date("5 Dec 2026"), date(2026, 12, 5))

    def test_arabic_indic_digits(self):
        self.assertEqual(parse_date("٠١/١٢/٢٠٢٦"), date(2026, 12, 1))

    def test_unparseable(self):
        self.assertIsNone(parse_date("not a date"))
        self.assertIsNone(parse_date(""))


class NormalizeTextTests(unittest.TestCase):
    def test_unifies_letters_and_drops_decoration(self):
        self.assertEqual(normalize_text("شركة النَّور للتجارة ش.م.م"), "شركه النور للتجاره ش م م")

    def test_strips_punctuation_and_lowercases(self):
        self.assertEqual(normalize_text("INV-1023 / Ref: 45"), "inv 1023 ref 45")


class SignedAmountTests(unittest.TestCase):
    def test_debit_is_negative(self):
        self.assertEqual(signed_amount("100", ""), Decimal("-100.00"))

    def test_credit_is_positive(self):
        self.assertEqual(signed_amount("", "100"), Decimal("100.00"))

    def test_signed_amount_column(self):
        self.assertEqual(signed_amount("", "", "-45.25"), Decimal("-45.25"))

    def test_zeros_fall_through_to_amount(self):
        self.assertEqual(signed_amount("0.00", "0.00", "12.00"), Decimal("12.00"))


if __name__ == "__main__":
    unittest.main()
