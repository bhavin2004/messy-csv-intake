#!/usr/bin/env python3
"""
Messy CSV Intake Cleaner (original, standard-library only).

Reads a messy CSV, normalises headers and common field types, removes
empty and duplicate rows, blanks out values that fail validation, and
produces a cleaned CSV plus a JSON validation report.

Usage:
    python3 cleaner.py sample_messy.csv --out cleaned.csv --report report.json
    python3 cleaner.py sample_messy.csv --out cleaned.csv --report report.json \
        --dedupe-key email
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

# Headers that mean the same thing get one canonical name.
HEADER_ALIASES = {
    "full_name": "name",
    "customer_name": "name",
    "email_address": "email",
    "e_mail": "email",
    "mail": "email",
    "phone_number": "phone",
    "mobile": "phone",
    "mobile_number": "phone",
    "contact_number": "phone",
}

# If these columns exist, an empty value counts as a missing-value issue.
# Other columns are treated as optional, so blank does not raise an issue.
REQUIRED_FIELDS = {"name", "email"}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?\d{7,15}$")

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m/%d/%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%Y/%m/%d",
)

MAX_EXAMPLES = 20


# --------------------------------------------------------------------------
# Small field-level helpers (each one is easy to test on its own)
# --------------------------------------------------------------------------

def normalize_header(raw: str) -> str:
    """' Email Address ' -> 'email'; 'Amount (INR)' -> 'amount_inr'."""
    text = (raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    text = re.sub(r"_+", "_", text)
    if not text:
        text = "column"
    return HEADER_ALIASES.get(text, text)


def normalize_headers(raw_headers: list[str]) -> list[str]:
    """Normalise all headers; repeated names get _2, _3, ... suffixes."""
    seen: Counter[str] = Counter()
    headers: list[str] = []
    for raw in raw_headers:
        name = normalize_header(raw)
        seen[name] += 1
        if seen[name] > 1:
            name = f"{name}_{seen[name]}"
        headers.append(name)
    return headers


def collapse_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def clean_email(value: str) -> str | None:
    """Return the lower-cased email, or None if it does not look valid."""
    email = value.strip().lower()
    return email if EMAIL_RE.match(email) else None


def clean_phone(value: str) -> str | None:
    """Keep digits and one leading '+'; drop spaces, dashes, brackets."""
    text = value.strip()
    if not text:
        return None
    cleaned = re.sub(r"[\s\-()]", "", text)
    return cleaned if PHONE_RE.match(cleaned) else None


def clean_age(value: str) -> str | None:
    """'23', '23.0' -> '23'. Anything outside 0-120 is invalid."""
    text = value.strip()
    try:
        age = int(float(text))
    except ValueError:
        return None
    # Reject things like "23.5" rather than silently truncating them.
    if float(text) != age:
        return None
    return str(age) if 0 <= age <= 120 else None


def clean_date(value: str) -> str | None:
    """Try a few common formats; always output ISO YYYY-MM-DD."""
    text = collapse_spaces(value)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def clean_amount(value: str) -> str | None:
    """'₹1,200.5' / '$99' / '1200' -> '1200.50' / '99.00'. Negative = invalid."""
    text = value.strip().replace(",", "")
    text = re.sub(r"^[₹$€£]\s*", "", text)
    try:
        amount = float(text)
    except ValueError:
        return None
    if amount < 0:
        return None
    return f"{amount:.2f}"


def field_kind(header: str) -> str:
    """Decide how a column should be cleaned, based on its header name."""
    if header == "email":
        return "email"
    if header == "phone":
        return "phone"
    if header == "age":
        return "age"
    if header == "date" or header.endswith("_date"):
        return "date"
    if "amount" in header or "price" in header:
        return "amount"
    if header in {"name", "city"}:
        return "title"
    return "text"


_CLEANERS = {
    "email": clean_email,
    "phone": clean_phone,
    "age": clean_age,
    "date": clean_date,
    "amount": clean_amount,
}


# --------------------------------------------------------------------------
# Row / file level cleaning
# --------------------------------------------------------------------------

def clean_row(
    raw_row: dict[str, str], headers: list[str], line_number: int
) -> tuple[dict[str, str], list[dict]]:
    """
    Clean one row. Returns (cleaned_row, issues).

    A value that fails validation becomes "" in the output and is recorded
    as an issue, so bad data is visible in the report instead of silently
    passing through.
    """
    cleaned: dict[str, str] = {}
    issues: list[dict] = []

    for header in headers:
        raw_value = raw_row.get(header) or ""
        value = collapse_spaces(str(raw_value))
        kind = field_kind(header)

        if not value:
            cleaned[header] = ""
            if header in REQUIRED_FIELDS:
                issues.append(
                    {
                        "line": line_number,
                        "field": header,
                        "value": "",
                        "issue": "missing_value",
                    }
                )
            continue

        if kind in _CLEANERS:
            result = _CLEANERS[kind](value)
            if result is None:
                cleaned[header] = ""
                issues.append(
                    {
                        "line": line_number,
                        "field": header,
                        "value": value,
                        "issue": f"invalid_{kind}",
                    }
                )
            else:
                cleaned[header] = result
        elif kind == "title":
            cleaned[header] = value.title()
        else:
            cleaned[header] = value

    return cleaned, issues


def clean_csv(
    input_path: str | Path,
    output_path: str | Path,
    report_path: str | Path | None = None,
    dedupe_keys: list[str] | None = None,
) -> dict:
    """
    Clean `input_path`, write the result to `output_path`, optionally write
    a JSON report to `report_path`, and return the report as a dict.

    Deduplication:
      1. Exact duplicates (all cleaned values identical) are always removed.
      2. If `dedupe_keys` is given (e.g. ["email"]), later rows repeating a
         non-empty key value are also removed; the first row wins.
    """
    input_path = Path(input_path)
    output_path = Path(output_path)
    dedupe_keys = [normalize_header(k) for k in (dedupe_keys or [])]

    # utf-8-sig transparently handles the BOM Excel often adds.
    with input_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            raw_headers = next(reader)
        except StopIteration:
            raise ValueError(f"{input_path} is empty: no header row found") from None

        headers = normalize_headers(raw_headers)
        unknown_keys = [k for k in dedupe_keys if k not in headers]
        if unknown_keys:
            raise ValueError(
                f"dedupe key(s) not in CSV headers {headers}: {unknown_keys}"
            )

        report: dict = {
            "input_file": str(input_path),
            "output_file": str(output_path),
            "headers": headers,
            "dedupe_keys": dedupe_keys,
            "total_input_rows": 0,
            "output_rows": 0,
            "empty_rows_removed": 0,
            "duplicate_rows_removed": 0,
            "duplicate_key_rows_removed": 0,
            "rows_with_issues": 0,
            "issues_by_type": {},
            "missing_by_column": {h: 0 for h in headers},
            "issue_examples": [],
        }

        issues_counter: Counter[str] = Counter()
        seen_exact: set[tuple[str, ...]] = set()
        seen_keys: set[tuple[str, ...]] = set()
        output_rows: list[dict[str, str]] = []

        for line_number, cells in enumerate(reader, start=2):
            report["total_input_rows"] += 1

            # Pad short rows, ignore extra trailing cells.
            cells = (cells + [""] * len(headers))[: len(headers)]
            raw_row = dict(zip(headers, cells))

            if all(not c.strip() for c in cells):
                report["empty_rows_removed"] += 1
                continue

            for header in headers:
                if not (raw_row.get(header) or "").strip():
                    report["missing_by_column"][header] += 1

            cleaned, issues = clean_row(raw_row, headers, line_number)
            if issues:
                report["rows_with_issues"] += 1
                for issue in issues:
                    issues_counter[issue["issue"]] += 1
                    if len(report["issue_examples"]) < MAX_EXAMPLES:
                        report["issue_examples"].append(issue)

            exact_key = tuple(cleaned[h] for h in headers)
            if exact_key in seen_exact:
                report["duplicate_rows_removed"] += 1
                continue

            if dedupe_keys:
                key = tuple(cleaned[k] for k in dedupe_keys)
                if any(key) and key in seen_keys:
                    report["duplicate_key_rows_removed"] += 1
                    continue
                if any(key):
                    seen_keys.add(key)

            seen_exact.add(exact_key)
            output_rows.append(cleaned)

    report["output_rows"] = len(output_rows)
    report["issues_by_type"] = dict(sorted(issues_counter.items()))

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(output_rows)

    if report_path is not None:
        Path(report_path).write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return report


def format_summary(report: dict) -> str:
    lines = [
        f"Input rows:            {report['total_input_rows']}",
        f"Output rows:           {report['output_rows']}",
        f"Empty rows removed:    {report['empty_rows_removed']}",
        f"Exact duplicates:      {report['duplicate_rows_removed']}",
        f"Duplicate-key rows:    {report['duplicate_key_rows_removed']}",
        f"Rows with issues:      {report['rows_with_issues']}",
    ]
    if report["issues_by_type"]:
        lines.append("Issues by type:")
        for issue, count in report["issues_by_type"].items():
            lines.append(f"  {issue}: {count}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Clean a messy CSV and write a validation report."
    )
    parser.add_argument("input", help="Path to the messy input CSV")
    parser.add_argument("--out", default="cleaned.csv", help="Cleaned CSV path")
    parser.add_argument("--report", default="report.json", help="JSON report path")
    parser.add_argument(
        "--dedupe-key",
        action="append",
        default=[],
        metavar="COLUMN",
        help="Also dedupe on this column (repeatable), e.g. --dedupe-key email",
    )
    args = parser.parse_args(argv)

    try:
        report = clean_csv(
            args.input,
            args.out,
            report_path=args.report,
            dedupe_keys=args.dedupe_key or None,
        )
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(format_summary(report))
    print(f"\nCleaned CSV: {args.out}")
    print(f"Report:      {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
