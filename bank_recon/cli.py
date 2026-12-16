"""Command line entry point: reconcile two files and write the workbook."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from .load import LoadError, read_txns
from .match import reconcile
from .report import summary, write_workbook


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bank-recon",
        description="Match a bank statement export against an accounting ledger and explain every difference.",
    )
    parser.add_argument("statement", help="bank statement file (.csv or .xlsx)")
    parser.add_argument("ledger", help="accounting ledger export (.csv or .xlsx)")
    parser.add_argument("-o", "--out", default="reconciliation.xlsx", help="workbook to write")
    parser.add_argument("--window", type=int, default=5, help="days of tolerance between the two dates (default 5)")
    parser.add_argument("--threshold", type=float, default=0.55, help="text similarity needed to pair two lines (default 0.55)")
    parser.add_argument("--amount-tolerance", type=float, default=0.05, help="relative amount gap reported as a suggestion (default 0.05)")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON instead of text")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        bank = read_txns(args.statement, "bank")
        ledger = read_txns(args.ledger, "ledger")
    except LoadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    result = reconcile(
        bank,
        ledger,
        window=args.window,
        threshold=args.threshold,
        amount_tolerance=Decimal(str(args.amount_tolerance)),
    )
    bank_total = sum((t.amount for t in bank), Decimal("0"))
    ledger_total = sum((t.amount for t in ledger), Decimal("0"))
    info = write_workbook(result, args.out, bank_total, ledger_total)

    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print(f"statement lines : {len(bank):>5}   total {bank_total:>14,.2f}")
        print(f"ledger lines    : {len(ledger):>5}   total {ledger_total:>14,.2f}")
        print(f"matched pairs   : {info['matched_pairs']:>5}   ({', '.join(f'{k} {v}' for k, v in info['matched_by_rule'].items()) or 'none'})")
        print(f"statement only  : {info['bank_only']:>5}   total {Decimal(info['bank_only_value']):>14,.2f}")
        print(f"ledger only     : {info['ledger_only']:>5}   total {Decimal(info['ledger_only_value']):>14,.2f}")
        print(f"suggestions     : {info['suggestions']:>5}")
        print(f"possible dupes  : {info['duplicate_groups']:>5}")
        print(f"residual        : {Decimal(info['residual']):>19,.2f}  (0.00 means the two sides explain each other)")
        print(f"workbook        : {Path(args.out).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
