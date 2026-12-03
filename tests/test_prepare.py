"""Unit tests for Solr document preparation helpers."""

import unittest

from pri_battles.indexing.prepare import parse_years, unique


class TestPrepare(unittest.TestCase):
    def test_parse_years(self) -> None:
        self.assertEqual(parse_years("1015-07/1016-04"), (1015, 1016))
        self.assertEqual(parse_years("1071-01-18"), (1071, 1071))
        self.assertEqual(parse_years("-218/201"), (-218, 201))
        self.assertEqual(parse_years(None), (None, None))
        self.assertEqual(parse_years("unknown"), (None, None))

    def test_unique_preserves_order_case_insensitive(self) -> None:
        items = ["D. Afonso Henriques", "d. afonso henriques", "", None, "  Wellington ", "wellington"]
        self.assertEqual(unique(items), ["D. Afonso Henriques", "Wellington"])


if __name__ == "__main__":
    unittest.main()
