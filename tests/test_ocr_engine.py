from __future__ import annotations

import unittest

from modules.ocr_engine import _filter_low_confidence_blocks


class OcrEngineTests(unittest.TestCase):
    def test_low_confidence_blocks_are_filtered(self) -> None:
        lines, scores, ignored = _filter_low_confidence_blocks(
            ["EXP Date AI(17):", "30/09/2026", "shalfthfe 1:128 garbage"],
            [0.98, 0.99, 0.56],
        )

        self.assertEqual(lines, ["EXP Date AI(17):", "30/09/2026"])
        self.assertEqual(scores, [0.98, 0.99])
        self.assertEqual(ignored[0]["text"], "shalfthfe 1:128 garbage")


if __name__ == "__main__":
    unittest.main()
