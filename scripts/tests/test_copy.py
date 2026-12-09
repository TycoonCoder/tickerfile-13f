"""Golden tests for the fixed copy rules. Plan section 8.6.

Every string here is asserted byte for byte. A change to a template has to
change this file too, which is the point: the text is a rule, not a model.
"""

import unittest

from scripts import copy as rules

FACTS = {
    "period": "2026-06-30",
    "periodStatus": "complete",
    "deadline": "2026-08-14",
    "holders": 4321,
    "prevHolders": 4209,
    "shares": 3610000000,
    "value": 928000000000,
    "top10Share": 0.284,
    "added": [{"name": "Vanguard Group Inc.", "deltaShares": 12345678, "weight": 0.062}],
    "trimmed": [{"name": "Berkshire Hathaway Inc.", "deltaShares": -2000000, "weight": 0.281}],
    "new": 0,
    "exited": 0,
    "largestNew": None,
    "largestExit": None,
    "comparable": {"count": 4000, "change": 0.012, "addedShare": 0.55},
    "netChange": 0.012,
}


class FormatTest(unittest.TestCase):
    def test_shares(self):
        self.assertEqual(rules.fmt_shares(3610000000), "3.61 billion")
        self.assertEqual(rules.fmt_shares(12340000), "12.3 million")
        self.assertEqual(rules.fmt_shares(1234), "1,234")

    def test_money(self):
        self.assertEqual(rules.fmt_money(928000000000), "$928 billion")
        self.assertEqual(rules.fmt_money(2696579543580), "$2.70 trillion")
        self.assertEqual(rules.fmt_money(412000000), "$412 million")
        self.assertEqual(rules.fmt_money(8400), "$8,400")

    def test_pct(self):
        self.assertEqual(rules.fmt_pct(0.034), "3.4%")
        self.assertEqual(rules.fmt_pct(-0.0123), "1.2%")

    def test_date(self):
        self.assertEqual(rules.fmt_date("2026-09-30"), "30 September 2026")


class StockChangedTest(unittest.TestCase):
    def test_bullets(self):
        self.assertEqual(rules.stock_changed(FACTS), [
            "4,321 funds reported 3.61 billion shares worth $928 billion at 30 June 2026.",
            "112 more funds reported a position than in the prior quarter.",
            "Funds that filed both quarters held 1.2% more shares.",
            "The largest increase was Vanguard Group Inc., with 12,345,678 more shares.",
            "The largest decrease was Berkshire Hathaway Inc., with 2,000,000 fewer shares.",
            "The 10 largest holders hold 28.4% of reported shares.",
        ])

    def test_cap_is_six(self):
        facts = dict(FACTS, exited=17, largestExit={"name": "Icahn Enterprises LP", "value": 800000000})
        self.assertLessEqual(len(rules.stock_changed(facts)), 6)

    def test_no_prior_quarter(self):
        facts = dict(FACTS, prevHolders=0, comparable={}, added=[], trimmed=[], top10Share=None)
        self.assertEqual(rules.stock_changed(facts), [])

    def test_open_period(self):
        facts = dict(FACTS, periodStatus="open", expected=4500, filedCount=4321)
        first = rules.stock_changed(facts)[0]
        self.assertEqual(first,
                         "4,321 of 4,500 funds have reported so far. "
                         "The deadline is 14 August 2026.")


class InterpretationTest(unittest.TestCase):
    def test_stable_shape(self):
        self.assertEqual(
            rules.stock_interpretation(FACTS),
            "Reported ownership was close to unchanged. "
            "112 more funds reported a position than in the prior quarter. "
            "The funds that filed both quarters held 1.2% more shares.",
        )

    def test_accumulation_shape(self):
        facts = dict(FACTS, netChange=0.034, comparable={"count": 4000, "change": 0.034, "addedShare": 0.7})
        self.assertTrue(rules.stock_interpretation(facts).startswith("Reported ownership rose."))

    def test_reduction_shape(self):
        facts = dict(FACTS, netChange=-0.03, comparable={"count": 4000, "change": -0.03, "addedShare": 0.2})
        self.assertTrue(rules.stock_interpretation(facts).startswith("Reported ownership fell."))

    def test_thin_shape(self):
        self.assertTrue(rules.stock_interpretation(dict(FACTS, holders=3)).startswith(
            "Few institutions report a position"))

    def test_first_shape(self):
        self.assertTrue(rules.stock_interpretation(dict(FACTS, prevHolders=0)).startswith(
            "This is the first quarter"))

    def test_concentrated_shape(self):
        facts = dict(FACTS, top10Share=0.62, netChange=0.0, comparable={}, added=[], trimmed=[])
        self.assertTrue(rules.stock_interpretation(facts).startswith("Ownership is concentrated."))

    def test_limit(self):
        facts = dict(FACTS, added=[{"name": "X" * 120, "deltaShares": 999999999, "weight": 0.1}],
                     trimmed=[{"name": "Y" * 120, "deltaShares": -1, "weight": 0.1}])
        text = rules.stock_interpretation(facts)
        self.assertLessEqual(len(text), 420)
        self.assertTrue(text.endswith("."))

    def test_deterministic(self):
        self.assertEqual(rules.stock_changed(FACTS), rules.stock_changed(dict(FACTS)))
        self.assertEqual(rules.stock_interpretation(FACTS), rules.stock_interpretation(dict(FACTS)))


class LanguageTest(unittest.TestCase):
    BANNED = ("bought", "sold", "bullish", "bearish", "because", "due to", "driven by",
              "signals", "suggests", "likely", "expect", "should")

    def test_no_banned_words(self):
        facts = dict(FACTS, exited=17, largestExit={"name": "Icahn Enterprises LP", "value": 8e8},
                     netChange=0.05, comparable={"count": 4000, "change": 0.05, "addedShare": 0.8})
        text = " ".join(rules.stock_changed(facts) + [rules.stock_interpretation(facts)])
        lowered = text.lower()
        for word in self.BANNED:
            self.assertNotIn(word, lowered, word)


if __name__ == "__main__":
    unittest.main()
