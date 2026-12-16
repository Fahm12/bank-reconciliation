"""Measure the reconciler against the answer key, next to a naive baseline.

Both use the same two files. The baseline is what a spreadsheet does by hand:
match only when the amount, the date and the reference all agree exactly.

Three datasets are generated with different seeds, so the numbers below are not
one lucky draw.
"""

from __future__ import annotations

import csv
import json
import tempfile
from decimal import Decimal
from pathlib import Path

from bank_recon.load import read_txns
from bank_recon.match import reconcile
from bank_recon.report import summary
from data.generate import build

SEEDS = (7, 11, 23)


def load_truth(path: Path) -> set[tuple[str, str]]:
    with path.open(encoding="utf-8") as fh:
        return {(row["statement_id"], row["ledger_id"]) for row in csv.DictReader(fh)}


def naive_pairs(bank, ledger):
    """Amount + date + reference must agree exactly; first come, first served."""
    used: set[str] = set()
    pairs = []
    for b in bank:
        for l in ledger:
            if l.key in used:
                continue
            if b.amount == l.amount and b.day == l.day:
                b_ref = (b.raw.get("reference") or "").strip().upper()
                l_ref = (l.raw.get("reference") or "").strip().upper()
                if b_ref and b_ref == l_ref:
                    used.add(l.key)
                    pairs.append((b, l))
                    break
    return pairs


def score(pairs, truth) -> dict:
    correct = sum(1 for b, l in pairs if (b.raw["id"], l.raw["id"]) in truth)
    precision = correct / len(pairs) if pairs else 0.0
    recall = correct / len(truth) if truth else 0.0
    return {
        "pairs": len(pairs),
        "correct": correct,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
    }


def run_seed(seed: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        build(seed=seed, out_dir=tmp)
        folder = Path(tmp)
        bank = read_txns(folder / "statement.csv", "bank")
        ledger = read_txns(folder / "ledger.csv", "ledger")
        truth = load_truth(folder / "truth.csv")

    result = reconcile(bank, ledger)
    bank_total = sum((t.amount for t in bank), Decimal("0"))
    ledger_total = sum((t.amount for t in ledger), Decimal("0"))
    info = summary(result, bank_total, ledger_total)
    return {
        "seed": seed,
        "statement_rows": len(bank),
        "ledger_rows": len(ledger),
        "true_pairs": len(truth),
        "pipeline": score([(m.bank, m.ledger) for m in result.matches], truth),
        "naive_baseline": score(naive_pairs(bank, ledger), truth),
        "unmatched_statement": len(result.bank_only),
        "unmatched_ledger": len(result.ledger_only),
        "suggestions": len(result.suggestions),
        "duplicate_groups": len(result.duplicates),
        "residual": info["residual"],
        "matched_by_rule": info["matched_by_rule"],
    }


def main() -> dict:
    runs = [run_seed(seed) for seed in SEEDS]
    out = {
        "runs": runs,
        "pipeline_recall_range": [min(r["pipeline"]["recall"] for r in runs), max(r["pipeline"]["recall"] for r in runs)],
        "pipeline_precision_range": [min(r["pipeline"]["precision"] for r in runs), max(r["pipeline"]["precision"] for r in runs)],
        "naive_recall_range": [min(r["naive_baseline"]["recall"] for r in runs), max(r["naive_baseline"]["recall"] for r in runs)],
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return out


if __name__ == "__main__":
    main()
