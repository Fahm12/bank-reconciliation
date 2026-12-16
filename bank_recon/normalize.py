"""Parsing and normalising helpers for Arabic/English bank and ledger exports.

The same values arrive in wildly different shapes: Arabic-Indic digits, Arabic
decimal and thousands separators, currency suffixes, parentheses for negatives,
five different date layouts, and company names written with or without tatweel,
harakat, or a different alef. Everything here is pure standard library.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
AR_DECIMAL = "٫"
AR_THOUSANDS = "٬"

_CURRENCY = re.compile(
    r"(egp|usd|eur|le|j\.?m|£|\$|€|ج\.?\s?م|جنيه|ريال|درهم|دولار)", re.IGNORECASE
)
_TATWEEL = "\u0640"
_HARAKAT = re.compile(r"[\u064b-\u065f\u0670]")
_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")

_CHAR_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه",
}

DATE_FORMATS = (
    "%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y",
    "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%m/%d/%Y",
)


def normalize_text(value: object) -> str:
    """Lower-case, strip Arabic decoration and punctuation, unify letters."""
    if value is None:
        return ""
    text = str(value).translate(DIGITS)
    text = text.replace(_TATWEEL, "")
    text = _HARAKAT.sub("", text)
    for src, dst in _CHAR_MAP.items():
        text = text.replace(src, dst)
    text = _NON_WORD.sub(" ", text)
    text = _SPACES.sub(" ", text).strip().lower()
    return text


def parse_amount(value: object) -> Decimal | None:
    """Parse '١٬٢٣٤٫٥٠ ج.م', '(1,234.50)', '1 234,50-' or a number."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(Decimal("0.01"))

    text = str(value).strip()
    if not text:
        return None
    text = text.translate(DIGITS).replace(AR_THOUSANDS, "").replace(AR_DECIMAL, ".")
    text = _CURRENCY.sub("", text)

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    if text.endswith("-") or text.startswith("-"):
        negative = True
        text = text.strip("-")
    text = text.replace(",", "").replace(" ", "").replace("\u00a0", "")
    text = text.replace("−", "").replace("–", "")
    if not text:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    if negative:
        amount = -amount
    return amount.quantize(Decimal("0.01"))


def parse_date(value: object, dayfirst: bool = True) -> date | None:
    """Parse the date layouts seen in Egyptian bank and ERP exports."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = str(value).translate(DIGITS).strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return None

    formats = DATE_FORMATS if dayfirst else tuple(
        f for f in DATE_FORMATS if f not in ("%m/%d/%Y",)
    ) + ("%m/%d/%Y",)
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    # 2026-12-01T00:00:00 and other ISO-ish timestamps
    try:
        return datetime.fromisoformat(text.replace("Z", "")).date()
    except ValueError:
        return None


def signed_amount(debit: object, credit: object, amount: object = None) -> Decimal | None:
    """Return a signed amount from debit/credit columns or a signed amount."""
    d = parse_amount(debit)
    c = parse_amount(credit)
    if d not in (None, Decimal("0.00")):
        return -abs(d)
    if c not in (None, Decimal("0.00")):
        return abs(c)
    if amount is not None:
        a = parse_amount(amount)
        if a is not None:
            return a
    if d is not None:
        return d
    if c is not None:
        return c
    return None
