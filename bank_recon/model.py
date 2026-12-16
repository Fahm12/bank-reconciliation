"""Transaction and match records shared by the matching rules and the report."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass
class Txn:
    """One line from a statement or a ledger, already normalised."""

    key: str
    day: date
    amount: Decimal
    text: str
    source: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Match:
    """A pair the reconciler believes is the same payment."""

    bank: Txn
    ledger: Txn
    rule: str
    score: float
    day_gap: int


@dataclass
class Suggestion:
    """A near miss: same description, amount off by a little."""

    bank: Txn
    ledger: Txn
    amount_gap: Decimal
    score: float
