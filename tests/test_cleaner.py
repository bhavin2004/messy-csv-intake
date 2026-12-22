"""Tests for cleaner.py — standard library unittest only, no installs."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cleaner  # noqa: E402


class TestFieldHelpers(unittest.TestCase):
    def test_normalize_header_and_aliases(self):
        self.assertEqual(cleaner.normalize_header(" Email Address "), "email")
        self.assertEqual(cleaner.normalize_header("Phone Number"), "phone")
        self.assertEqual(cleaner.normalize_header("Amount (INR)"), "amount_inr")
        self.assertEqual(cleaner.normalize_header("Signup Date"), "signup_date")
        self.assertEqual(cleaner.normalize_header(""), "column")

    def test_duplicate_headers_get_suffix(self):
        self.assertEqual(
            cleaner.normalize_headers(["Name", " name ", "Email"]),
            ["name", "name_2", "email"],
        )

    def test_email(self):
        self.assertEqual(
            cleaner.clean_email("  USER@Example.COM "), "user@example.com"
        )
        self.assertIsNone(cleaner.clean_email("rahul-at-example.com"))
        self.assertIsNone(cleaner.clean_email("a@b"))

    def test_phone(self):
        self.assertEqual(
            cleaner.clean_phone("+91 98765-43210"), "+919876543210"
        )
        self.assertEqual(cleaner.clean_phone("(022) 4890 1234"), "02248901234")
        self.assertIsNone(cleaner.clean_phone("123"))
        self.assertIsNone(cleaner.clean_phone("call-me"))

    def test_age(self):
        self.assertEqual(cleaner.clean_age("23"), "23")
        self.assertEqual(cleaner.clean_age("23.0"), "23")
        self.assertIsNone(cleaner.clean_age("23.5"))
        self.assertIsNone(cleaner.clean_age("thirty"))
        self.assertIsNone(cleaner.clean_age("150"))

    def test_date_formats_become_iso(self):
        self.assertEqual(cleaner.clean_date("05/01/2026"), "2026-01-05")
        self.assertEqual(cleaner.clean_date("2026-01-06"), "2026-01-06")
        self.assertEqual(cleaner.clean_date("08 Jan 2026"), "2026-01-08")
        self.assertIsNone(cleaner.clean_date("32/01/2026"))
        self.assertIsNone(cleaner.clean_date("not a date"))

    def test_amount(self):
        self.assertEqual(cleaner.clean_amount("₹1,200.5"), "1200.50")
        self.assertEqual(cleaner.clean_amount("$99"), "99.00")
        self.assertIsNone(cleaner.clean_amount("-250"))
        self.assertIsNone(cleaner.clean_amount("free"))


class TestCleanCsv(unittest.TestCase):
    def run_cleaner(self, csv_text, dedupe_keys=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        source = base / "in.csv"
        source.write_text(csv_text, encoding="utf-8")
        report = cleaner.clean_csv(
            source,
            base / "out.csv",
            report_path=base / "report.json",
            dedupe_keys=dedupe_keys,
        )
        with (base / "out.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        saved_report = json.loads((base / "report.json").read_text("utf-8"))
        return report, rows, saved_report

    def test_end_to_end_cleaning_and_report(self):
        report, rows, saved = self.run_cleaner(
            " Name ,Email Address,Age,Signup Date\n"
            "  aarav   sharma ,AARAV@Example.com,23,05/01/2026\n"
            "Bad Row,not-an-email,thirty,32/01/2026\n"
            "\n"
            "  aarav   sharma ,AARAV@Example.com,23,05/01/2026\n"
        )
        self.assertEqual(report, saved)
        self.assertEqual(report["headers"], ["name", "email", "age", "signup_date"])
        self.assertEqual(report["total_input_rows"], 4)
        self.assertEqual(report["output_rows"], 2)
        self.assertEqual(report["empty_rows_removed"], 1)
        self.assertEqual(report["duplicate_rows_removed"], 1)
        self.assertEqual(
            rows[0],
            {
                "name": "Aarav Sharma",
                "email": "aarav@example.com",
                "age": "23",
                "signup_date": "2026-01-05",
            },
        )
        # Invalid values are blanked, not passed through.
        self.assertEqual(rows[1]["email"], "")
        self.assertEqual(rows[1]["age"], "")
        self.assertEqual(rows[1]["signup_date"], "")
        self.assertEqual(report["issues_by_type"]["invalid_email"], 1)
        self.assertEqual(report["issues_by_type"]["invalid_age"], 1)
        self.assertEqual(report["issues_by_type"]["invalid_date"], 1)
        # Issue examples keep the original line number (header = line 1).
        self.assertEqual(report["issue_examples"][0]["line"], 3)

    def test_dedupe_by_email_key_first_row_wins(self):
        report, rows, _ = self.run_cleaner(
            "Name,Email,City\n"
            "Aarav,a@example.com,Pune\n"
            "Aarav S.,a@example.com,Mumbai\n"
            "No Email One,,Pune\n"
            "No Email Two,,Delhi\n",
            dedupe_keys=["email"],
        )
        self.assertEqual(report["duplicate_key_rows_removed"], 1)
        self.assertEqual([r["name"] for r in rows], ["Aarav", "No Email One", "No Email Two"])
        # Rows with an empty key are not treated as duplicates of each other,
        # but the missing required email is still reported.
        self.assertEqual(report["issues_by_type"]["missing_value"], 2)
        self.assertEqual(report["missing_by_column"]["email"], 2)

    def test_unknown_dedupe_key_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "in.csv"
            source.write_text("Name,Email\nA,a@example.com\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                cleaner.clean_csv(
                    source, Path(tmp) / "out.csv", dedupe_keys=["phone"]
                )

    def test_empty_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "in.csv"
            source.write_text("", encoding="utf-8")
            with self.assertRaises(ValueError):
                cleaner.clean_csv(source, Path(tmp) / "out.csv")


if __name__ == "__main__":
    unittest.main()
