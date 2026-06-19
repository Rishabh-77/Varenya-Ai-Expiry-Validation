from __future__ import annotations

import unittest

from modules.data_fusion import fuse_extraction_data


class DataFusionTests(unittest.TestCase):
    def test_real_mode_uses_machine_evidence_source(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={"expiry_date": "2026-09-30", "batch": "BATCHA123"},
            barcode={"gtin": "09501101530003", "expiry_date": "2026-09-30"},
            ocr={"confidence": 1.0},
        )

        self.assertEqual(fused["extraction_source"], "OCR_AND_BARCODE_MATCH")
        self.assertEqual(fused["final_expiry"], "2026-09-30")
        self.assertEqual(fused["mismatch_status"], "MATCH")

    def test_ocr_and_barcode_match(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={"expiry_date": "2026-09-30"},
            barcode={"gtin": "09501101530003", "expiry_date": "2026-09-30"},
            ocr={"confidence": 0.92},
        )

        self.assertEqual(fused["extraction_source"], "OCR_AND_BARCODE_MATCH")
        self.assertEqual(fused["mismatch_status"], "MATCH")

    def test_ocr_and_barcode_mismatch(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={"expiry_date": "2026-08-30"},
            barcode={"gtin": "09501101530003", "expiry_date": "2026-09-30"},
            ocr={"confidence": 0.92},
        )

        self.assertEqual(fused["extraction_source"], "OCR_BARCODE_MISMATCH")
        self.assertEqual(fused["mismatch_status"], "MISMATCH")
        self.assertEqual(fused["final_expiry"], "2026-08-30")

    def test_barcode_only_source(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={},
            barcode={"gtin": "09501101530003", "expiry_date": "2026-09-30"},
            ocr={"confidence": 0.0},
        )

        self.assertEqual(fused["extraction_source"], "BARCODE_GS1")
        self.assertEqual(fused["final_expiry"], "2026-09-30")

    def test_barcode_batch_takes_priority_over_ocr_noise(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={"batch": "PRODUCT", "expiry_date": "2026-09-30"},
            barcode={
                "gtin": "09501101530003",
                "expiry_date": "2026-09-30",
                "batch": "BATCHA123",
            },
            ocr={"confidence": 0.95},
        )

        self.assertEqual(fused["batch"], "BATCHA123")

    def test_missing_expiry_evidence(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={},
            barcode={},
            ocr={"confidence": 0.0},
        )

        self.assertEqual(fused["extraction_source"], "NO_EXPIRY_EVIDENCE")
        self.assertEqual(fused["manual_entry_status"], "LOCKED_REVIEW_REQUIRED")

    def test_unlabelled_date_source(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={
                "date_candidates": [{"raw": "31/05/2025", "date": "2025-05-31", "label": "Unknown"}],
                "time_candidates": ["15:59"],
            },
            barcode={},
            ocr={"confidence": 0.94},
        )

        self.assertEqual(fused["extraction_source"], "UNLABELLED_DATE_DETECTED")
        self.assertEqual(fused["unlabelled_date_candidate"], "2025-05-31")
        self.assertEqual(fused["time_candidates"], ["15:59"])

    def test_itf14_plus_ocr_source(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={"expiry_date": "2026-09-30", "batch": "BATCHA123"},
            barcode={
                "barcode_type": "ITF_14",
                "gtin": "18901234567897",
                "expiry_date": None,
                "batch": None,
            },
            ocr={"confidence": 0.96},
        )

        self.assertEqual(fused["extraction_source"], "ITF14_PLUS_OCR")
        self.assertEqual(fused["gtin"], "18901234567897")
        self.assertEqual(fused["final_expiry"], "2026-09-30")
        self.assertEqual(fused["batch"], "BATCHA123")
        self.assertEqual(fused["mismatch_status"], "NOT_APPLICABLE")

    def test_itf14_without_ocr_expiry_source(self) -> None:
        fused = fuse_extraction_data(
            parsed_ocr={},
            barcode={
                "barcode_type": "ITF_14",
                "gtin": "18901234567897",
                "expiry_date": None,
                "batch": None,
            },
            ocr={"confidence": 0.96},
        )

        self.assertEqual(fused["extraction_source"], "ITF14_NO_EXPIRY_EVIDENCE")
        self.assertIsNone(fused["final_expiry"])


if __name__ == "__main__":
    unittest.main()
