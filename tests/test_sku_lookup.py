from __future__ import annotations

import unittest

from modules.sku_lookup import find_sku


class SkuLookupTests(unittest.TestCase):
    def test_itf14_case_sku_metadata_loads(self) -> None:
        sku = find_sku("18901234567897")

        self.assertIsNotNone(sku)
        assert sku is not None
        self.assertEqual(sku["sku_name"], "Chocolate Milkshake 200ml Case")
        self.assertEqual(sku["barcode_type"], "ITF_14")
        self.assertEqual(sku["pack_level"], "case")
        self.assertEqual(sku["units_per_case"], 24)
        self.assertEqual(sku["parent_gtin"], "09501101530003")


if __name__ == "__main__":
    unittest.main()
