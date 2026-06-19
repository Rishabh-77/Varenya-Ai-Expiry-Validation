from __future__ import annotations

import unittest

from modules.itf14_parser import (
    calculate_gtin14_check_digit,
    is_valid_gtin14,
    parse_itf14_payload,
)


class Itf14ParserTests(unittest.TestCase):
    def test_check_digit(self) -> None:
        self.assertEqual(calculate_gtin14_check_digit("1890123456789"), "7")

    def test_valid_itf14(self) -> None:
        parsed = parse_itf14_payload("18901234567897")

        self.assertTrue(parsed["barcode_found"])
        self.assertEqual(parsed["barcode_type"], "ITF_14")
        self.assertEqual(parsed["gtin"], "18901234567897")
        self.assertIsNone(parsed["expiry_date"])
        self.assertIsNone(parsed["batch"])
        self.assertEqual(parsed["pack_level"], "case")
        self.assertIsNone(parsed["parse_error"])

    def test_invalid_length(self) -> None:
        parsed = parse_itf14_payload("8901234567890")

        self.assertEqual(parsed["barcode_type"], "UNKNOWN")
        self.assertIsNotNone(parsed["parse_error"])

    def test_invalid_check_digit(self) -> None:
        parsed = parse_itf14_payload("18901234567890")

        self.assertEqual(parsed["barcode_type"], "ITF_14")
        self.assertEqual(parsed["gtin"], "18901234567890")
        self.assertFalse(is_valid_gtin14(parsed["gtin"]))
        self.assertEqual(parsed["parse_error"], "Invalid GTIN-14 check digit.")


if __name__ == "__main__":
    unittest.main()
