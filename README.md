# bank-reconciliation

**Built by Fahmy Waleed** · [LinkedIn](https://www.linkedin.com/in/fahmy-waleed/) · [GitHub](https://github.com/Fahm12)

Match a bank statement export against an accounting ledger, and explain every
line that does not match.

The manual version of this job is what most accountants actually do at month
end: open the statement next to the ledger, look for the same amount, check the
date, read the description, and hope nothing was paid twice. This tool does the
matching in one command, writes an exception workbook you can work through, and
prints the one number that matters at the end: the residual, which is `0.00`
when every difference on both sides has been accounted for.

---

## The problem

A statement and a ledger never line up on their own:

- the bank posts a payment 2-5 days after the ledger date
- the description is mangled: `شركة النور للتجارة` at the bank becomes `النور`
- the reference column is often empty at the bank
- the same amount really does go to two different vendors in the same week
- bank fees and transfers exist on one side only
- occasionally the same payment is booked twice

Matching on amount and date alone finds almost nothing; matching on description
text alone pairs the wrong vendors. The tool uses both, in the right order.

## What you get

One `.xlsx` workbook with five sheets:

| Sheet | Contents |
| --- | --- |
| `Summary` | counts, the value matched, and the residual |
| `Matched` | every pair, with the rule that accepted it and a score |
| `Unmatched` | statement-only and ledger-only lines, side by side |
| `Amount differences` | same description, amount off by a little (a suggestion, not a match) |
| `Possible duplicates` | the same amount, same day, same text, booked twice on one side |

Nothing is accepted silently: each matched pair carries `same-day`,
`date-window` or `amount-only`, so you can review the weak ones first.

## Measured accuracy

`benchmark.py` generates three datasets from different seeds, with a known
answer key, and scores the tool against the naive rule a spreadsheet uses
(amount, date and reference must all agree exactly):

| seed | statement lines | ledger lines | true pairs | precision | recall | naive recall |
| --- | --- | --- | --- | --- | --- | --- |
| 7 | 397 | 400 | 358 | 100.0% | 96.1% | 10.9% |
| 11 | 406 | 400 | 365 | 99.4% | 95.9% | 12.3% |
| 23 | 410 | 400 | 372 | 99.7% | 96.8% | 11.6% |

The residual was `0.00` on all three. The pairs it misses are the ones where the
bank kept only a short vendor name (`شيك النور`) and the ledger wrote the full
legal name (`شيك شركة النور للتجارة INV-1364`); those stay in `Unmatched` rather
than being guessed at. Precision below 100% on two of the three seeds is real:
when two vendors share an amount and a week, a wrong pair can score above the
threshold. That is why the workbook shows the score.

Run it yourself:

```bash
python3 benchmark.py
```

## Quick start

```bash
pip install -r requirements.txt

# the bundled demo: generated statement and ledger, no arguments needed
python3 data/generate.py
python3 -m bank_recon data/statement.csv data/ledger.csv -o reports/demo.xlsx
```

Output for the bundled demo (seed 7):

```
statement lines :   397   total  -7,703,833.23
ledger lines    :   400   total  -8,149,500.00
matched pairs   :   344   (same-day 64, date-window 279, amount-only 1)
statement only  :    53   total    -644,333.23
ledger only     :    56   total  -1,090,000.00
suggestions     :     8
possible dupes  :     1
residual        :                0.00  (0.00 means the two sides explain each other)
```

Your own files:

```bash
python3 -m bank_recon statement.xlsx ledger.xlsx -o november.xlsx --window 5 --threshold 0.55
```

`--window` is the number of days the bank is allowed to lag behind the ledger
(default 5), `--threshold` is the text similarity a pair needs (default 0.55),
and `--amount-tolerance` sets how large an amount gap still counts as a
suggestion (default 5%).

## Input files

`.csv` or `.xlsx`, one row per transaction. The columns are found by name, in
Arabic or English:

| field | accepted names |
| --- | --- |
| date | `date`, `value date`, `التاريخ`, `تاريخ` |
| description | `description`, `details`, `narration`, `البيان`, `الوصف` |
| reference | `reference`, `ref`, `المرجع`, `رقم المرجع` |
| debit / credit | `debit`, `withdrawal`, `مدين`, `مسحوبات` / `credit`, `deposit`, `دائن`, `ايداعات` |
| amount | `amount`, `value`, `المبلغ` (used when there is no debit/credit split) |

Values are normalised before anything is compared: Arabic-Indic digits
(`١٢٣٤`), Arabic decimal and thousands separators (`١٬٢٣٤٫٥٠`), currency
suffixes (`ج.م`, `EGP`), `(1,234.50)` and `1234.50-` for negatives, five date
layouts, and Arabic text with tatweel, harakat, or a different alef/ya/ta
marbuta.

## How the matching works

1. **Candidates.** Two lines can only pair if the signed amount is identical and
   the dates are within `--window` days.
2. **Text score.** Descriptions are compared on *content words*: statement
   boilerplate (`شيك`, `سداد فاتورة`, `تحويل بنكي`, `INV`, digits) is dropped,
   the Arabic article is stripped so `الامل` and `امل` are the same vendor, and
   the remaining words are scored with a Dice overlap blended with a character
   ratio. A short bank name therefore still matches its full legal name.
3. **Best pair first.** All candidates are accepted in descending score order,
   not by date. A line whose true counterpart is three days away with a
   near-identical description must beat a same-day stranger that only half
   matches.
4. **Amount-only fallback.** If the amount appears exactly once on each side and
   the dates are at most a day apart, the pair is accepted and labelled
   `amount-only` so it can be reviewed.
5. **What is left** goes to `Unmatched`, with near misses (same text, amount off
   by up to the tolerance) listed as suggestions rather than forced into a match.

## Tests

```bash
python3 -m unittest discover -s tests
```

40 tests: amount and date parsing (including Arabic-Indic input), header
detection, every matching rule, the refusal paths (amount ambiguity, outside the
window, one line used twice), the duplicate check, the workbook sheets, the
residual, and the command line end to end.

## Limits worth knowing

- The benchmark data is generated, not real customer data. It is built to be
  hard (name mangling, missing references, repeated amounts, late posting), but
  it is still generated.
- Matching is one-to-one. A single bank transfer that pays three invoices, or
  one invoice paid in three instalments, is left unmatched on purpose.
- The decimal separator must be `.` or `٫`; a comma is always read as a
  thousands separator, so `2 500,75` is not understood as 2,500.75.
- Duplicate detection compares lines within the same side only.
- Vendor names that share no word (`النور` vs `Al Nour`) will not match; the tool
  prefers to leave them unmatched rather than guess.

## Layout

```
bank_recon/
  normalize.py   amount, date and Arabic text normalisation
  load.py        column detection, reading csv/xlsx into transactions
  match.py       candidate generation, scoring, matching rules, duplicates
  report.py      the exception workbook and the summary
  cli.py         command line entry point
data/generate.py generated statement, ledger and answer key
benchmark.py     precision/recall against the answer key, plus the naive baseline
tests/           40 tests
```

MIT licensed. No data leaves the machine: no API calls, no network, standard
library plus pandas and openpyxl.
