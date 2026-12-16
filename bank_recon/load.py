"""Read statement and ledger files, find the columns, and build Txn rows."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .model import Txn
from .normalize import normalize_text, parse_date, signed_amount

ALIASES = {
    "date": ("date", "value date", "transaction date", "التاريخ", "تاريخ", "تاريخ العمليه"),
    "description": ("description", "details", "narration", "particulars", "البيان", "بيان", "الوصف", "التفاصيل"),
    "reference": ("reference", "ref", "reference no", "المرجع", "مرجع", "رقم المرجع"),
    "debit": ("debit", "withdrawal", "مدين", "مسحوبات"),
    "credit": ("credit", "deposit", "دائن", "ايداعات"),
    "amount": ("amount", "value", "المبلغ", "القيمه"),
}


class LoadError(ValueError):
    """The file could not be understood as a statement or a ledger."""


def _find_columns(frame: pd.DataFrame) -> dict[str, str]:
    found: dict[str, str] = {}
    normalised = {normalize_text(c): c for c in frame.columns}
    for field, names in ALIASES.items():
        for name in names:
            key = normalize_text(name)
            if key in normalised:
                found[field] = normalised[key]
                break
    return found


def read_txns(path: str | Path, source: str) -> list[Txn]:
    """Read one file into normalised transactions."""
    path = Path(path)
    if not path.exists():
        raise LoadError(f"file not found: {path}")
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        frame = pd.read_excel(path, dtype=str)
    else:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)

    cols = _find_columns(frame)
    if "date" not in cols:
        raise LoadError(f"{path.name}: no date column found (looked for {ALIASES['date']})")
    if not ({"debit", "credit", "amount"} & cols.keys()):
        raise LoadError(f"{path.name}: need debit/credit or amount columns")

    txns: list[Txn] = []
    for index, row in frame.iterrows():
        day = parse_date(row[cols["date"]])
        amount = signed_amount(
            row.get(cols.get("debit", ""), None) if "debit" in cols else None,
            row.get(cols.get("credit", ""), None) if "credit" in cols else None,
            row.get(cols.get("amount", ""), None) if "amount" in cols else None,
        )
        if day is None or amount is None:
            continue
        description = row.get(cols.get("description", ""), "") if "description" in cols else ""
        reference = row.get(cols.get("reference", ""), "") if "reference" in cols else ""
        text = normalize_text(f"{description} {reference}")
        raw = {str(k): ("" if pd.isna(v) else str(v)) for k, v in row.items()}
        txns.append(
            Txn(
                key=f"{source}:{index}",
                day=day,
                amount=amount,
                text=text,
                source=source,
                raw=raw,
            )
        )
    if not txns:
        raise LoadError(f"{path.name}: no usable rows (check the date and amount columns)")
    return txns
