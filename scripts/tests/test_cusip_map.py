"""The map must not hide a ticker behind a case-duplicate null entry."""

import unittest

from scripts.cusip_map import normalize, ticker_of


class NormalizeTest(unittest.TestCase):
    def test_null_lowercase_key_does_not_hide_ticker(self):
        raw = {
            "75734B100": {"ticker": "RDDT", "name": "REDDIT INC-CL A"},
            "75734b100": None,
        }
        self.assertEqual(normalize(raw)["75734B100"]["ticker"], "RDDT")

    def test_ticker_beats_null_in_either_order(self):
        raw = {"00123q104": None, "00123Q104": {"ticker": "A"}}
        self.assertEqual(normalize(raw)["00123Q104"]["ticker"], "A")

    def test_keys_are_upper_case(self):
        raw = {"00123q104": {"ticker": "A"}}
        self.assertEqual(list(normalize(raw)), ["00123Q104"])

    def test_first_ticker_wins(self):
        raw = {"00123Q104": {"ticker": "A"}, "00123q104": {"ticker": "B"}}
        self.assertEqual(normalize(raw)["00123Q104"]["ticker"], "A")

    def test_ticker_of_handles_none_and_blank(self):
        self.assertIsNone(ticker_of(None))
        self.assertIsNone(ticker_of({}))
        self.assertIsNone(ticker_of({"ticker": "  "}))
        self.assertEqual(ticker_of({"ticker": "rddt "}), "rddt")


if __name__ == "__main__":
    unittest.main()
