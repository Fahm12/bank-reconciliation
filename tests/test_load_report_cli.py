import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd

from bank_recon.cli import main
from bank_recon.load import LoadError, read_txns
from bank_recon.match import reconcile
from bank_recon.model import Txn
from bank_recon.report import write_workbook


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> Path:
    frame = pd.DataFrame(rows, columns=header)
    frame.to_csv(path, index=False, encoding="utf-8")
    return path


class LoadTests(unittest.TestCase):
    def test_english_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv(
                Path(tmp) / "s.csv",
                ["date", "description", "reference", "debit", "credit"],
                [["01/12/2026", "شيك النور", "INV-1", "100.00", ""]],
            )
            txns = read_txns(path, "bank")
        self.assertEqual(len(txns), 1)
        self.assertEqual(txns[0].amount, Decimal("-100.00"))
        self.assertEqual(txns[0].day, date(2026, 12, 1))

    def test_arabic_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv(
                Path(tmp) / "s.csv",
                ["التاريخ", "البيان", "المرجع", "مدين", "دائن"],
                [["٠١/١٢/٢٠٢٦", "شيك النور", "INV-1", "", "١٬٢٣٤٫٥٠"]],
            )
            txns = read_txns(path, "ledger")
        self.assertEqual(txns[0].amount, Decimal("1234.50"))

    def test_missing_date_column_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv(Path(tmp) / "s.csv", ["foo", "debit"], [["a", "1"]])
            with self.assertRaises(LoadError):
                read_txns(path, "bank")

    def test_missing_file_is_an_error(self):
        with self.assertRaises(LoadError):
            read_txns("/tmp/does-not-exist-1234.csv", "bank")

    def test_unusable_rows_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv(
                Path(tmp) / "s.csv",
                ["date", "description", "debit"],
                [["bad date", "x", "1"], ["01/12/2026", "y", "2"]],
            )
            txns = read_txns(path, "bank")
        self.assertEqual(len(txns), 1)


class ReportTests(unittest.TestCase):
    def test_workbook_sheets_and_residual(self):
        bank = [Txn("b1", date(2026, 9, 2), Decimal("-100.00"), "شيك النور", "bank", {"id": "b1"})]
        ledger = [
            Txn("l1", date(2026, 9, 2), Decimal("-100.00"), "شيك شركه النور", "ledger", {"id": "l1"}),
            Txn("l2", date(2026, 9, 3), Decimal("-50.00"), "عموله بنكيه", "ledger", {"id": "l2"}),
        ]
        result = reconcile(bank, ledger)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.xlsx"
            info = write_workbook(
                result,
                out,
                sum((t.amount for t in bank), Decimal("0")),
                sum((t.amount for t in ledger), Decimal("0")),
            )
            sheets = set(pd.ExcelFile(out).sheet_names)
        self.assertEqual(
            sheets,
            {"Summary", "Matched", "Unmatched", "Amount differences", "Possible duplicates"},
        )
        self.assertEqual(info["matched_pairs"], 1)
        self.assertEqual(info["ledger_only"], 1)
        # every difference is explained, so the two sides reconcile to zero
        self.assertEqual(info["residual"], "0.00")


class CliTests(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_csv(
                folder / "bank.csv",
                ["date", "description", "reference", "debit"],
                [["02/09/2026", "شيك النور", "", "100.00"]],
            )
            write_csv(
                folder / "ledger.csv",
                ["date", "description", "reference", "debit"],
                [["02/09/2026", "شيك شركة النور للتجارة", "INV-1", "100.00"]],
            )
            out = folder / "report.xlsx"
            code = main([str(folder / "bank.csv"), str(folder / "ledger.csv"), "-o", str(out), "--json"])
            self.assertEqual(code, 0)
            self.assertTrue(out.exists())

    def test_missing_input_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = main([str(Path(tmp) / "nope.csv"), str(Path(tmp) / "nope2.csv"), "-o", str(Path(tmp) / "r.xlsx")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
