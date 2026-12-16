"""Generate a statement/ledger pair with a known answer key.

The data is synthetic on purpose: it lets the benchmark say exactly how many
true pairs exist. Amounts, vendors and dates are made up; nothing here is real
customer data.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

VENDORS = [
    "شركة النور للتجارة",
    "مؤسسة الأمل للتوريدات",
    "الشركة المصرية للأغذية",
    "مصنع الدلتا للبلاستيك",
    "شركة الرياض للمقاولات",
    "مورد القاهرة للورق",
    "شركة السلام للنقل",
    "مخازن الجيزة للتوزيع",
]
KINDS = ["سداد فاتورة", "تحويل بنكي", "شيك", "دفعة مقدمة"]
FEES = ["مصاريف تحويل", "عمولة بنكية", "رسوم إدارة حساب", "دمغة"]

# A small pool on purpose: the same amount really does go to different vendors
# in the same week, which is what makes matching by amount alone fail.
AMOUNTS = [round(500 + 250 * i, 2) for i in range(1, 160)]


SHORT = {
    "شركة النور للتجارة": "النور",
    "مؤسسة الأمل للتوريدات": "الأمل",
    "الشركة المصرية للأغذية": "المصرية للأغذية",
    "مصنع الدلتا للبلاستيك": "الدلتا",
    "شركة الرياض للمقاولات": "الرياض",
    "مورد القاهرة للورق": "القاهرة للورق",
    "شركة السلام للنقل": "السلام",
    "مخازن الجيزة للتوزيع": "الجيزة",
}


def _noisy(vendor: str, kind: str, reference: str, rng: random.Random) -> str:
    """Same payment, written the way a bank statement tends to write it."""
    name = SHORT[vendor] if rng.random() < 0.3 else vendor
    name = name.replace("شركة ", "").replace("مؤسسة ", "")
    if rng.random() < 0.25:
        name += " ش.م.م"
    if rng.random() < 0.2:
        name = name.replace("ال", "", 1)
    parts = [kind, name]
    if rng.random() < 0.25:
        parts.append(reference)
    if rng.random() < 0.15:
        parts.append(rng.choice(["فرع القاهرة", "دفعة 2", "شهر 9", "مستحق"]))
    return " ".join(parts)


def build(seed: int = 7, rows: int = 400, out_dir: str | Path = "data") -> dict:
    rng = random.Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    start = date(2026, 9, 1)

    ledger_rows, statement_rows, truth = [], [], []
    statement_id = 0
    for i in range(rows):
        day = start + timedelta(days=rng.randint(0, 60))
        vendor = rng.choice(VENDORS)
        kind = rng.choice(KINDS)
        amount = float(rng.choice(AMOUNTS))
        reference = f"INV-{1000 + i}"
        description = f"{kind} {vendor}"
        ledger_rows.append(
            {
                "date": day.strftime("%d/%m/%Y"),
                "description": description,
                "reference": reference,
                "debit": f"{amount:.2f}",
                "credit": "",
            }
        )

        roll = rng.random()
        if roll < 0.05:            # never reached the bank yet
            continue
        if roll < 0.09:            # bank paid a different amount
            bank_amount = round(amount * rng.uniform(0.93, 1.04), 2)
        else:
            bank_amount = amount
        bank_day = day + timedelta(days=rng.randint(0, 4))
        bank_description = _noisy(vendor, kind, reference, rng)
        bank_reference = reference if rng.random() < 0.55 else ""
        statement_rows.append(
            {
                "date": bank_day.strftime("%d/%m/%Y"),
                "description": bank_description,
                "reference": bank_reference,
                "debit": f"{bank_amount:.2f}",
                "credit": "",
                "id": f"S{statement_id}",
            }
        )
        if bank_amount == amount:
            truth.append({"statement_id": f"S{statement_id}", "ledger_id": f"L{i}"})
        statement_id += 1

    # bank-only lines: fees and transfers the ledger has not recorded
    for _ in range(int(rows * 0.06)):
        day = start + timedelta(days=rng.randint(0, 63))
        statement_rows.append(
            {
                "date": day.strftime("%d/%m/%Y"),
                "description": rng.choice(FEES),
                "reference": "",
                "debit": f"{round(rng.uniform(5, 250), 2):.2f}",
                "credit": "",
                "id": f"S{statement_id}",
            }
        )
        statement_id += 1

    # a deliberate duplicate: the same payment booked twice at the bank
    dup = statement_rows[3]
    statement_rows.append({**dup, "id": f"S{statement_id}"})

    with (out / "statement.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["date", "description", "reference", "debit", "credit", "id"])
        writer.writeheader()
        writer.writerows(statement_rows)
    with (out / "ledger.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["date", "description", "reference", "debit", "credit", "id"])
        writer.writeheader()
        writer.writerows({**row, "id": f"L{i}"} for i, row in enumerate(ledger_rows))
    with (out / "truth.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["statement_id", "ledger_id"])
        writer.writeheader()
        writer.writerows(truth)

    return {
        "statement_rows": len(statement_rows),
        "ledger_rows": len(ledger_rows),
        "true_pairs": len(truth),
    }


if __name__ == "__main__":
    print(build())
