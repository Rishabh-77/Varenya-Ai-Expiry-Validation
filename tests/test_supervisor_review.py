from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from modules.audit_logger import (
    apply_supervisor_correction,
    fetch_audit_events,
    fetch_scan,
    init_db,
    log_scan,
    update_supervisor_review,
)


class SupervisorReviewTests(unittest.TestCase):
    def test_approve_inward_updates_scan_and_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            init_db(db_path)
            log_scan(_scan_record("scan_review_1", parsed_expiry="2026-09-30"), db_path)

            update_supervisor_review(
                "scan_review_1",
                "APPROVE_INWARD",
                "sup-001",
                "Physical label checked.",
                db_path,
            )

            scan = fetch_scan("scan_review_1", db_path)
            assert scan is not None
            self.assertEqual(scan["review_status"], "Approved")
            self.assertEqual(scan["decision"], "ACCEPT")
            self.assertEqual(scan["risk_level"], "LOW")
            self.assertEqual(scan["supervisor_id"], "sup-001")
            self.assertEqual(scan["supervisor_action"], "APPROVE_INWARD")
            self.assertEqual(scan["manual_entry_status"], "LOCKED_SUPERVISOR_APPROVED")
            events = fetch_audit_events("scan_review_1", db_path)
            self.assertEqual(events[-1]["event_type"], "APPROVE_INWARD")

    def test_approve_inward_requires_confirmed_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            init_db(db_path)
            log_scan(_scan_record("scan_review_missing_expiry"), db_path)

            with self.assertRaisesRegex(ValueError, "Expiry must be confirmed"):
                update_supervisor_review(
                    "scan_review_missing_expiry",
                    "APPROVE_INWARD",
                    "sup-001",
                    "Physical label checked.",
                    db_path,
                )

    def test_reject_inward_updates_scan_and_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            init_db(db_path)
            log_scan(_scan_record("scan_review_2"), db_path)

            update_supervisor_review(
                "scan_review_2",
                "REJECT_INWARD",
                "sup-002",
                "Expiry evidence missing.",
                db_path,
            )

            scan = fetch_scan("scan_review_2", db_path)
            assert scan is not None
            self.assertEqual(scan["review_status"], "Rejected")
            self.assertEqual(scan["decision"], "REJECT")
            self.assertEqual(scan["risk_level"], "HIGH")
            self.assertEqual(scan["supervisor_action"], "REJECT_INWARD")
            self.assertEqual(scan["manual_entry_status"], "LOCKED_REJECTED")
            events = fetch_audit_events("scan_review_2", db_path)
            self.assertEqual(events[-1]["event_type"], "REJECT_INWARD")

    def test_supervisor_correction_updates_missing_fields_and_audit_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            init_db(db_path)
            log_scan(_scan_record("scan_review_3"), db_path)

            apply_supervisor_correction(
                "scan_review_3",
                "sup-003",
                {
                    "expiry_date": "2026-09-30",
                    "mfg_date": "2026-06-20",
                    "batch": "BATCHA123",
                    "gtin": "18901234567897",
                },
                "Expiry and batch verified on physical carton.",
                db_path,
            )

            scan = fetch_scan("scan_review_3", db_path)
            assert scan is not None
            self.assertEqual(scan["review_status"], "Pending")
            self.assertEqual(scan["parsed_expiry"], "2026-09-30")
            self.assertEqual(scan["parsed_mfg_date"], "2026-06-20")
            self.assertEqual(scan["parsed_batch"], "BATCHA123")
            self.assertEqual(scan["gtin"], "18901234567897")
            self.assertEqual(scan["manual_entry_status"], "LOCKED_SUPERVISOR_CORRECTED")
            self.assertEqual(scan["extraction_source"], "SUPERVISOR_CORRECTION")
            self.assertEqual(scan["manual_corrected_by"], "sup-003")
            events = fetch_audit_events("scan_review_3", db_path)
            self.assertEqual(events[-1]["event_type"], "SUPERVISOR_CORRECTION")


def _scan_record(scan_id: str, parsed_expiry: str | None = None) -> dict:
    return {
        "scan_id": scan_id,
        "operator_id": "operator-001",
        "location": "dark-store-001",
        "image_path": "image.png",
        "processed_image_path": "processed.png",
        "raw_ocr_text": "",
        "ocr_confidence": 0.9,
        "ocr_engine": "paddleocr",
        "barcode_payload": "18901234567897",
        "barcode_type": "ITF_14",
        "gtin": "18901234567897",
        "parsed_expiry": parsed_expiry,
        "parsed_mfg_date": None,
        "parsed_batch": None,
        "sku_name": "Chocolate Milkshake 200ml Case",
        "category": "Dairy Beverage",
        "min_shelf_life_days": 30,
        "remaining_shelf_life_days": None,
        "decision": "SUPERVISOR REVIEW",
        "reason": "ITF-14 identified carton SKU but expiry evidence is missing.",
        "risk_level": "MEDIUM",
        "processing_mode": "Real OCR/Barcode Mode",
        "extraction_source": "ITF14_NO_EXPIRY_EVIDENCE",
        "manual_entry_status": "LOCKED_REVIEW_REQUIRED",
        "review_status": "Pending",
        "extraction_json": {},
    }


if __name__ == "__main__":
    unittest.main()
