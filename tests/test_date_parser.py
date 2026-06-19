from __future__ import annotations

import unittest

from modules.date_parser import extract_dates_and_batch


class DateParserTests(unittest.TestCase):
    def test_direct_numeric_expiry(self) -> None:
        parsed = extract_dates_and_batch("EXP: 30/09/2026 LOT: B2431")

        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertEqual(parsed["batch"], "B2431")
        self.assertEqual(parsed["date_source"], "direct_expiry")

    def test_direct_month_name_expiry(self) -> None:
        parsed = extract_dates_and_batch("EXP DATE: 30 SEP 2026")

        self.assertEqual(parsed["expiry_date"], "2026-09-30")

    def test_calculated_best_before_from_mfg(self) -> None:
        parsed = extract_dates_and_batch(
            "MFG: 12/05/2026 BEST BEFORE 6 MONTHS FROM MFG LOT B2431"
        )

        self.assertEqual(parsed["mfg_date"], "2026-05-12")
        self.assertEqual(parsed["expiry_date"], "2026-11-12")
        self.assertEqual(parsed["date_source"], "calculated_from_mfg_best_before")
        self.assertEqual(parsed["batch"], "B2431")

    def test_packed_month_year_uses_first_day(self) -> None:
        parsed = extract_dates_and_batch("PKD: MAY 2026 BEST BEFORE 6 MONTHS")

        self.assertEqual(parsed["mfg_date"], "2026-05-01")
        self.assertEqual(parsed["expiry_date"], "2026-11-01")

    def test_unlabelled_date_and_time_are_candidates(self) -> None:
        parsed = extract_dates_and_batch("15:59 31/05/2025")

        self.assertIsNone(parsed["expiry_date"])
        self.assertTrue(parsed["unlabelled_date_detected"])
        self.assertEqual(parsed["date_candidates"][0]["date"], "2025-05-31")
        self.assertEqual(parsed["date_candidates"][0]["label"], "Unknown")
        self.assertEqual(parsed["time_candidates"], ["15:59"])

    def test_neighboring_line_expiry_and_batch_context(self) -> None:
        lines = [
            "Product:",
            "Chocolate Milkshake 200ml",
            "Batch AI (10):",
            "BATCHA123",
            "MFG Date:",
            "20/06/2026",
            "EXP Date AI(17):",
            "30/09/2026",
        ]

        parsed = extract_dates_and_batch("\n".join(lines), lines=lines)

        self.assertEqual(parsed["mfg_date"], "2026-06-20")
        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertEqual(parsed["batch"], "BATCHA123")
        self.assertEqual(parsed["date_source"], "direct_expiry")
        self.assertFalse(parsed["unlabelled_date_detected"])
        self.assertEqual(parsed["date_candidates"][0]["label"], "MFG")
        self.assertEqual(parsed["date_candidates"][1]["label"], "Expiry")

    def test_digital_link_url_path_is_not_date_candidate(self) -> None:
        lines = [
            "GS1 Digital Link:",
            "https://id.varenya.example/01/09501101530003/10/BATCHA123?17=260930",
            "EXP Date AI(17):",
            "30/09/2026",
        ]

        parsed = extract_dates_and_batch("\n".join(lines), lines=lines)

        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertNotIn("0950-01-31", [item["date"] for item in parsed["date_candidates"]])
        self.assertEqual(parsed["date_candidates"], [
            {"raw": "30/09/2026", "date": "2026-09-30", "label": "Expiry"}
        ])


if __name__ == "__main__":
    unittest.main()
