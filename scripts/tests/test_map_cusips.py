"""The picker must accept US ETFs and dot-normalize share-class tickers."""

import unittest

from scripts.map_cusips import pick


def row(ticker, security_type="Common Stock", exchange="US", description=None, figi="BBG000000001"):
    return {
        "ticker": ticker,
        "securityType": security_type,
        "exchCode": exchange,
        "figi": figi,
        "compositeFIGI": "BBG000000001",
        "shareClassFIGI": "BBG000000002",
        "securityDescription": description or ticker,
        "name": "Example",
        "marketSector": "Equity",
    }


class PickTest(unittest.TestCase):
    def test_etp_is_a_listed_fund(self):
        self.assertEqual(pick([row("IVV", "ETP")])["ticker"], "IVV")

    def test_slash_ticker_becomes_dot(self):
        self.assertEqual(pick([row("BRK/B")])["ticker"], "BRK.B")

    def test_unknown_type_is_rejected(self):
        self.assertIsNone(pick([row("XYZ", "Corporate Bond")]))

    def test_non_us_listing_is_rejected(self):
        self.assertIsNone(pick([row("XYZ", exchange="LN")]))

    def test_primary_listing_beats_currency_line(self):
        rows = [row("IVV", "ETP"), row("IVVGBP", "ETP", description="IVVGBP", figi="BBG000000003")]
        self.assertEqual(pick(rows)["ticker"], "IVV")

    def test_primary_listing_beats_foreign_line(self):
        rows = [row("BRK/B", description="BRK/B"), row("BRKCZ", description="BRKCZ", figi="BBG000000004")]
        self.assertEqual(pick(rows)["ticker"], "BRK.B")


if __name__ == "__main__":
    unittest.main()
