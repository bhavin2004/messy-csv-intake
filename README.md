# Messy CSV Intake Cleaner

A small, original Python tool that takes a messy CSV — the kind you get from
forms, Excel exports, or manual data entry — and produces:

1. **`cleaned.csv`** — normalised headers and values, empty and duplicate
   rows removed, invalid values blanked out.
2. **`report.json`** — a validation report: how many rows came in, how many
   survived, what was removed, and exactly which values failed validation
   (with original line numbers).

**No dependencies.** Python 3.10+ standard library only (`csv`, `re`, `json`,
`argparse`, `datetime`, `pathlib`).

## Quick start

```bash
cd messy-csv-intake
python3 cleaner.py sample_messy.csv --out cleaned.csv --report report.json --dedupe-key email
```

Output on the included sample:

```text
Input rows:            12
Output rows:           9
Empty rows removed:    1
Exact duplicates:      1
Duplicate-key rows:    1
Rows with issues:      5
Issues by type:
  invalid_age: 2
  invalid_amount: 1
  invalid_date: 1
  invalid_email: 1
  invalid_phone: 1
  missing_value: 2
```

The generated `cleaned.csv` and `report.json` from this run are included in
the repo so you can see the result without running anything.

## What it cleans

| Messy input | Cleaned output | Rule |
|---|---|---|
| ` Email Address ` (header) | `email` | lowercase, non-alphanumerics → `_`, known aliases mapped (`phone_number` → `phone`, `full_name` → `name`, …) |
| `  aarav   sharma ` | `Aarav Sharma` | trim, collapse spaces, title-case name/city |
| `AARAV.Sharma@Example.com` | `aarav.sharma@example.com` | lowercase + basic format check |
| `+91 98765-43210` | `+919876543210` | strip spaces/dashes/brackets, keep leading `+`, 7–15 digits |
| `29.0` (age) | `29` | whole number, 0–120 only |
| `05/01/2026`, `08 Jan 2026` | `2026-01-05`, `2026-01-08` | several input formats → ISO `YYYY-MM-DD` |
| `₹1,200.50` | `1200.50` | strip currency symbol/commas, 2 decimals, negative = invalid |

Which rule applies is decided from the column name: `email`, `phone`, `age`,
any `*_date`, any column containing `amount`/`price`, and `name`/`city`.
Other columns just get trimmed and space-collapsed.

**Invalid values are blanked, not passed through** — and every one is listed
in the report with its original line number, field, value, and issue type, so
nothing disappears silently. Empty `name`/`email` counts as `missing_value`;
other columns are optional. The report also counts missing values per column.

## Deduplication

Two layers, both keeping the **first** occurrence:

1. **Exact duplicates** — rows that are identical *after* cleaning are always
   removed. (Two rows that look different raw but clean to the same values
   still count.)
2. **Key duplicates** (optional) — `--dedupe-key email` also removes later
   rows repeating a non-empty email, even if other fields differ. The flag is
   repeatable for multi-column keys. Rows with an empty key are never treated
   as duplicates of each other.

## Usage

```bash
python3 cleaner.py INPUT.csv [--out cleaned.csv] [--report report.json] [--dedupe-key COLUMN ...]
```

It can also be used as a library:

```python
from cleaner import clean_csv

report = clean_csv("sample_messy.csv", "cleaned.csv",
                   report_path="report.json", dedupe_keys=["email"])
print(report["output_rows"], report["issues_by_type"])
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

11 tests (stdlib `unittest`, no installs): field-level helpers
(header/email/phone/age/date/amount), end-to-end cleaning + report contents,
email-key dedupe, and error cases (empty file, unknown dedupe key).

## Project structure

```text
messy-csv-intake/
├── cleaner.py        # all logic + CLI (stdlib only)
├── sample_messy.csv  # deliberately messy sample input (12 rows)
├── cleaned.csv       # generated output from the sample
├── report.json       # generated validation report from the sample
├── tests/
│   └── test_cleaner.py
├── README.md
└── EXPLAIN.md        # 5-minute walkthrough + interview Q&A (Hinglish)
```

## Limitations (honest list)

- Email/phone checks are format checks, not proof the address/number exists.
- Date parsing assumes day-first for `DD/MM/YYYY`; a US `MM/DD/YYYY` date
  like `01/05/2026` would be read as 1 May. Ambiguous formats need a
  per-source setting — that's the first thing I'd add for a real client file.
- Rows are held in memory; fine for intake-sized files, but a multi-GB file
  would want streaming writes.
- Title-casing names is a display choice; it would mangle names like
  "McDonald", so it's easy to switch off per column if needed.
