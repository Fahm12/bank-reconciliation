"""Matching rules, strongest first, then a classification of what is left.

The reconciler is deliberately explainable: every pair it accepts carries the
rule that accepted it and a score, so an accountant can check the reason instead
of trusting a black box.

Text is compared on content words, not on the whole string. A bank writes
"شيك النور", the ledger writes "شيك شركة النور للتجارة INV-1364": the words that
identify the counterparty are النور, and the rest is noise that would otherwise
drag a character-level ratio below any useful threshold.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher

from .model import Match, Suggestion, Txn

# Words that appear in almost every line on both sides and say nothing about
# who was paid.
STOPWORDS = {
    "شيك", "سداد", "فاتوره", "تحويل", "بنكي", "دفعه", "مقدمه", "مستحق", "شهر",
    "فرع", "قيمه", "مبلغ", "من", "الى", "على", "عن", "شركه", "مؤسسه", "مصنع",
    "مخازن", "مورد", "موردين", "للتجاره", "للتوريدات", "inv", "دفعة", "فاتورة",
    "transfer", "payment", "cheque", "check", "invoice", "bank", "fee", "fees",
}
_NUMBERS = re.compile(r"\d+")


def _strip_article(token: str) -> str:
    """الامل and امل are the same vendor; the article is not part of the name."""
    if token.startswith("ال") and len(token) > 3:
        return token[2:]
    return token


def content_tokens(text: str) -> set[str]:
    """The words that identify the counterparty, after dropping the noise."""
    tokens = {t for t in text.split() if t and t not in STOPWORDS}
    tokens = {_strip_article(_NUMBERS.sub("", t)) for t in tokens}
    return {t for t in tokens if len(t) > 1}


def similarity(a: str, b: str) -> float:
    """Blend of content-word overlap and character similarity, 0 to 1."""
    if not a and not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = content_tokens(a), content_tokens(b)
    if ta or tb:
        dice = 2 * len(ta & tb) / (len(ta) + len(tb))
    else:
        dice = 0.0
    char_ratio = SequenceMatcher(None, a, b).ratio()
    return round(0.65 * dice + 0.35 * char_ratio, 4)


@dataclass
class ReconResult:
    matches: list[Match]
    suggestions: list[Suggestion]
    bank_only: list[Txn]
    ledger_only: list[Txn]
    duplicates: list[tuple[Txn, Txn]]

    @property
    def matched_bank_keys(self) -> set[str]:
        return {m.bank.key for m in self.matches}

    @property
    def matched_ledger_keys(self) -> set[str]:
        return {m.ledger.key for m in self.matches}


def _all_candidates(bank: list[Txn], ledger: list[Txn], window: int):
    by_amount: dict[Decimal, list[Txn]] = defaultdict(list)
    for txn in ledger:
        by_amount[txn.amount].append(txn)
    for b in bank:
        for l in by_amount.get(b.amount, ()):
            gap = abs((b.day - l.day).days)
            if gap <= window:
                yield similarity(b.text, l.text), gap, b, l


def reconcile(
    bank: list[Txn],
    ledger: list[Txn],
    window: int = 5,
    threshold: float = 0.55,
    amount_tolerance: Decimal = Decimal("0.05"),
) -> ReconResult:
    """Match statement lines to ledger entries, most confident pair first.

    Accepting pairs globally by score, instead of day-gap first, matters: a line
    whose true counterpart sits three days away with a near-identical text must
    win over a same-day stranger whose text only half matches.
    """
    matches: list[Match] = []
    used_bank: set[str] = set()
    used_ledger: set[str] = set()

    candidates = sorted(_all_candidates(bank, ledger, window), key=lambda p: (-p[0], p[1]))
    for score, gap, b, l in candidates:
        if score < threshold or b.key in used_bank or l.key in used_ledger:
            continue
        used_bank.add(b.key)
        used_ledger.add(l.key)
        rule = "same-day" if gap == 0 else "date-window"
        matches.append(Match(bank=b, ledger=l, rule=rule, score=score, day_gap=gap))

    # Amount-only: same amount, at most a day apart, and that amount appears
    # exactly once on each side, so there is nothing else it could be.
    bank_counts = defaultdict(int)
    ledger_counts = defaultdict(int)
    for txn in bank:
        bank_counts[txn.amount] += 1
    for txn in ledger:
        ledger_counts[txn.amount] += 1

    leftover_bank = [t for t in bank if t.key not in used_bank]
    leftover_ledger = [t for t in ledger if t.key not in used_ledger]
    for b in leftover_bank:
        if bank_counts[b.amount] != 1 or ledger_counts[b.amount] != 1:
            continue
        for l in leftover_ledger:
            if l.amount != b.amount or l.key in used_ledger:
                continue
            if abs((b.day - l.day).days) <= 1:
                used_bank.add(b.key)
                used_ledger.add(l.key)
                matches.append(Match(bank=b, ledger=l, rule="amount-only", score=0.0, day_gap=abs((b.day - l.day).days)))
                break

    leftover_bank = [t for t in bank if t.key not in used_bank]
    leftover_ledger = [t for t in ledger if t.key not in used_ledger]

    suggestions: list[Suggestion] = []
    for b in leftover_bank:
        best = None
        for l in leftover_ledger:
            gap = abs((b.day - l.day).days)
            if gap > window:
                continue
            score = similarity(b.text, l.text)
            if score < 0.8:
                continue
            diff = b.amount - l.amount
            if diff == 0 or abs(diff) > abs(l.amount) * amount_tolerance:
                continue
            if best is None or score > best.score:
                best = Suggestion(bank=b, ledger=l, amount_gap=diff, score=score)
        if best is not None:
            suggestions.append(best)

    return ReconResult(
        matches=matches,
        suggestions=suggestions,
        bank_only=leftover_bank,
        ledger_only=leftover_ledger,
        duplicates=_duplicates(bank),
    )


def _duplicates(txns: list[Txn]) -> list[tuple[Txn, Txn]]:
    """Same amount, same day, near-identical text on the same side.

    Checked on every line of that side, not only the unmatched ones: a payment
    booked twice at the bank still matches its ledger entry once, and the second
    statement line is exactly what an accountant needs to see.
    """
    found: list[tuple[Txn, Txn]] = []
    for i, a in enumerate(txns):
        for b in txns[i + 1:]:
            if a.amount != b.amount or a.day != b.day:
                continue
            if similarity(a.text, b.text) >= 0.85:
                found.append((a, b))
    return found
