from __future__ import annotations

import unittest

from modules.barcode_decoder import (
    _barcode_type_for_symbology,
    _classify_and_parse_barcode,
    itf14_from_ocr_text,
)
from modules.gs1_parser import parse_gs1_payload


class BarcodeDecoderTests(unittest.TestCase):
    def test_gs1_code128_type(self) -> None:
        parsed = parse_gs1_payload("01095011015300031726093010BATCHA123")

        self.assertEqual(_barcode_type_for_symbology("CODE128", parsed), "GS1_128")

    def test_gs1_qr_type(self) -> None:
        parsed = parse_gs1_payload("(01)09501101530003(17)260930(10)BATCHA123")

        self.assertEqual(_barcode_type_for_symbology("QRCODE", parsed), "GS1_QR")

    def test_gs1_digital_link_qr_type(self) -> None:
        parsed = parse_gs1_payload(
            "https://example.com/01/09501101530003/10/BATCHA123?17=260930"
        )

        self.assertEqual(
            _barcode_type_for_symbology("QRCODE", parsed),
            "GS1_DIGITAL_LINK_QR",
        )

    def test_gs1_datamatrix_type(self) -> None:
        parsed = parse_gs1_payload("(01)09501101530003(17)260930(10)BATCHA123")

        self.assertEqual(
            _barcode_type_for_symbology("DATAMATRIX", parsed),
            "GS1_DATAMATRIX",
        )

    def test_gs1_digital_link_datamatrix_type(self) -> None:
        parsed = parse_gs1_payload(
            "https://example.com/01/09501101530003/10/BATCHA123?17=260930"
        )

        self.assertEqual(
            _barcode_type_for_symbology("DATAMATRIX", parsed),
            "GS1_DIGITAL_LINK_DATAMATRIX",
        )

    def test_ean13_type(self) -> None:
        parsed = parse_gs1_payload("8901234567890")

        self.assertEqual(_barcode_type_for_symbology("EAN13", parsed), "EAN_13")

    def test_itf14_i25_type(self) -> None:
        parsed = _classify_and_parse_barcode("18901234567897", "I25")

        self.assertEqual(parsed["barcode_type"], "ITF_14")
        self.assertEqual(parsed["gtin"], "18901234567897")
        self.assertIsNone(parsed["expiry_date"])
        self.assertEqual(parsed["pack_level"], "case")
        self.assertIsNone(parsed["parse_error"])

    def test_code128_plain_gtin14_is_not_itf14(self) -> None:
        parsed = _classify_and_parse_barcode("18901234567897", "CODE128")

        self.assertNotEqual(parsed["barcode_type"], "ITF_14")

    def test_itf14_from_ocr_text_fallback(self) -> None:
        parsed = itf14_from_ocr_text("18901234567897")

        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["barcode_type"], "ITF_14")
        self.assertEqual(parsed["gtin"], "18901234567897")
        self.assertEqual(parsed["decoder"], "ocr_text_fallback")
        self.assertEqual(parsed["symbology"], "ITF14_TEXT")

    def test_invalid_ocr_gtin14_is_not_used(self) -> None:
        self.assertIsNone(itf14_from_ocr_text("18901234567890"))


if __name__ == "__main__":
    unittest.main()
