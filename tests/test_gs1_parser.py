from __future__ import annotations

import unittest

from modules.gs1_parser import parse_gs1_payload


class Gs1ParserTests(unittest.TestCase):
    def test_parenthesized_ai_payload(self) -> None:
        parsed = parse_gs1_payload("(01)09501101530003(17)260930(10)BATCHA123")

        self.assertTrue(parsed["barcode_found"])
        self.assertEqual(parsed["barcode_type"], "GS1_AI")
        self.assertEqual(parsed["gtin"], "09501101530003")
        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertEqual(parsed["batch"], "BATCHA123")

    def test_digital_link_payload(self) -> None:
        parsed = parse_gs1_payload(
            "https://example.com/01/09501101530003/10/BATCHA123?17=260930"
        )

        self.assertEqual(parsed["barcode_type"], "GS1_DIGITAL_LINK")
        self.assertEqual(parsed["gtin"], "09501101530003")
        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertEqual(parsed["batch"], "BATCHA123")

    def test_compact_gs1_128_payload(self) -> None:
        parsed = parse_gs1_payload("01095011015300031726093010BATCHA123")

        self.assertTrue(parsed["barcode_found"])
        self.assertEqual(parsed["barcode_type"], "GS1_128")
        self.assertEqual(parsed["gtin"], "09501101530003")
        self.assertEqual(parsed["expiry_date"], "2026-09-30")
        self.assertEqual(parsed["batch"], "BATCHA123")
        self.assertIsNone(parsed["parse_error"])

    def test_plain_numeric_barcode(self) -> None:
        parsed = parse_gs1_payload("8901234567890")

        self.assertEqual(parsed["barcode_type"], "EAN_UPC")
        self.assertEqual(parsed["gtin"], "8901234567890")
        self.assertIsNone(parsed["expiry_date"])


if __name__ == "__main__":
    unittest.main()
