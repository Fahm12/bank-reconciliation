"""Write the reconciliation workbook and the console summary."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pandas as pd

from .match import ReconResult


def summary(result: ReconResult, bank_total: Decimal, ledger_total: Decimal) -> dict:
    matched_bank = sum((m.bank.amount for m in result.matches), Decimal("0"))
    by_rule: dict[str, int] = {}
    for match in result.matches:
        by_rule[match.rule] = by_rule.get(match.rule, 0) + 1
    unmatched_bank = sum((t.amount for t in result.bank_only), Decimal("0"))
    unmatched_ledger = sum((t.amount for t in result.ledger_only), Decimal("0"))
    residual = bank_total - ledger_total - unmatched_bank + unmatched_ledger
    return {
        "matched_pairs": len(result.matches),
        "matched_by_rule": by_rule,
        "matched_value": str(matched_bank),
        "bank_only": len(result.bank_only),
        "bank_only_value": str(unmatched_bank),
        "ledger_only": len(result.ledger_only),
        "ledger_only_value": str(unmatched_ledger),
        "suggestions": len(result.suggestions),
        "duplicate_groups": len(result.duplicates),
        "bank_total": str(bank_total),
        "ledger_total": str(ledger_total),
        "residual": str(residual),
    }


def _txn_rows(txns, side: str) -> list[dict]:
    return [
        {
            "side": side,
            "date": t.day.isoformat(),
            "amount": str(t.amount),
            "text": t.text,
            **{f"raw_{k}": v for k, v in t.raw.items()},
        }
        for t in txns
    ]


def write_workbook(result: ReconResult, path: str | Path, bank_total: Decimal, ledger_total: Decimal) -> dict:
    """Write the five-sheet workbook and return the summary dict."""
    info = summary(result, bank_total, ledger_total)

    summary_frame = pd.DataFrame(
        [{"metric": k, "value": v if not isinstance(v, dict) else "; ".join(f"{a}={b}" for a, b in v.items())}
         for k, v in info.items()]
    )
    matched_frame = pd.DataFrame(
        [
            {
                "rule": m.rule,
                "score": m.score,
                "day_gap": m.day_gap,
                "bank_date": m.bank.day.isoformat(),
                "ledger_date": m.ledger.day.isoformat(),
                "amount": str(m.bank.amount),
                "bank_text": m.bank.text,
                "ledger_text": m.ledger.text,
            }
            for m in result.matches
        ]
    )
    unmatched_frame = pd.DataFrame(
        _txn_rows(result.bank_only, "bank") + _txn_rows(result.ledger_only, "ledger")
    )
    suggestion_frame = pd.DataFrame(
        [
            {
                "bank_date": s.bank.day.isoformat(),
                "ledger_date": s.ledger.day.isoformat(),
                "bank_amount": str(s.bank.amount),
                "ledger_amount": str(s.ledger.amount),
                "amount_gap": str(s.amount_gap),
                "score": s.score,
                "text": s.bank.text,
            }
            for s in result.suggestions
        ]
    )
    duplicate_frame = pd.DataFrame(
        [
            {
                "date": a.day.isoformat(),
                "amount": str(a.amount),
                "text_a": a.text,
                "text_b": b.text,
            }
            for a, b in result.duplicates
        ]
    )

    path = Path(path)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        summary_frame.to_excel(writer, sheet_name="Summary", index=False)
        matched_frame.to_excel(writer, sheet_name="Matched", index=False)
        unmatched_frame.to_excel(writer, sheet_name="Unmatched", index=False)
        suggestion_frame.to_excel(writer, sheet_name="Amount differences", index=False)
        duplicate_frame.to_excel(writer, sheet_name="Possible duplicates", index=False)
        for sheet in writer.book.worksheets:
            _format_sheet(sheet)
    return info


def _format_sheet(sheet, max_width: int = 60) -> None:
    """Readable columns, a frozen header row, and bold headers."""
    for column in sheet.columns:
        longest = max((len(str(cell.value)) for cell in column if cell.value is not None), default=8)
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(max(10, longest + 2), max_width)
    for cell in sheet[1]:
        cell.font = cell.font.copy(bold=True)
    sheet.freeze_panes = "A2"
