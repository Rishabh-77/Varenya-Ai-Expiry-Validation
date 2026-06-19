from __future__ import annotations

import unittest
from datetime import date

from modules.validation_engine import validate_scan


TODAY = date(2026, 6, 19)
DAIRY_SKU = {
    "gtin": "09501101530003",
    "sku_name": "Chocolate Milkshake",
    "category": "Dairy Beverage",
    "min_shelf_life_days": 30,
}
DAIRY_CASE_SKU = {
    "gtin": "18901234567897",
    "sku_name": "Chocolate Milkshake 200ml Case",
    "category": "Dairy Beverage",
    "min_shelf_life_days": 30,
    "barcode_type": "ITF_14",
    "pack_level": "case",
    "units_per_case": 24,
    "parent_gtin": "09501101530003",
}


class ValidationEngineTests(unittest.TestCase):
    def test_accept_valid_product(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-09-30",
                "ocr_expiry_date": "2026-09-30",
                "barcode_expiry_date": "2026-09-30",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.92,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "ACCEPT")

    def test_reject_expired_product(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-01-10",
                "ocr_expiry_date": "2026-01-10",
                "barcode_expiry_date": "2026-01-10",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.95,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "REJECT")

    def test_quarantine_near_expiry_product(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-06-25",
                "ocr_expiry_date": "2026-06-25",
                "barcode_expiry_date": "2026-06-25",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.94,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "QUARANTINE")

    def test_block_barcode_ocr_mismatch(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-08-30",
                "ocr_expiry_date": "2026-08-30",
                "barcode_expiry_date": "2026-09-30",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.93,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "BLOCK")

    def test_missing_expiry_blocks(self) -> None:
        decision = validate_scan(
            {"expiry_date": None, "date_source": None, "ocr_confidence": 0.0},
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "BLOCK")

    def test_unlabelled_date_goes_to_supervisor_review(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": None,
                "unlabelled_date_candidate": "2025-05-31",
                "date_source": None,
                "ocr_confidence": 0.94,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "SUPERVISOR REVIEW")
        self.assertEqual(decision["exception_code"], "UNLABELLED_DATE_DETECTED")
        self.assertIn("past", decision["risk_warning"])

    def test_unknown_sku_goes_to_supervisor_review(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-09-30",
                "ocr_expiry_date": "2026-09-30",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.90,
            },
            None,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "SUPERVISOR REVIEW")

    def test_low_confidence_goes_to_supervisor_review(self) -> None:
        decision = validate_scan(
            {
                "expiry_date": "2026-09-30",
                "ocr_expiry_date": "2026-09-30",
                "date_source": "direct_expiry",
                "ocr_confidence": 0.40,
            },
            DAIRY_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "SUPERVISOR REVIEW")

    def test_itf14_plus_ocr_accepts(self) -> None:
        decision = validate_scan(
            {
                "barcode_type": "ITF_14",
                "expiry_date": "2026-09-30",
                "ocr_expiry_date": "2026-09-30",
                "barcode_expiry_date": None,
                "date_source": "direct_expiry",
                "ocr_confidence": 0.94,
                "source": "ITF14_PLUS_OCR",
            },
            DAIRY_CASE_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "ACCEPT")
        self.assertIn("ITF-14", decision["reason"])

    def test_itf14_missing_ocr_expiry_goes_to_supervisor_review(self) -> None:
        decision = validate_scan(
            {
                "barcode_type": "ITF_14",
                "expiry_date": None,
                "date_source": None,
                "ocr_confidence": 0.94,
                "source": "ITF14_NO_EXPIRY_EVIDENCE",
            },
            DAIRY_CASE_SKU,
            today=TODAY,
        )

        self.assertEqual(decision["decision"], "SUPERVISOR REVIEW")
        self.assertEqual(decision["exception_code"], "ITF14_NO_EXPIRY_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
