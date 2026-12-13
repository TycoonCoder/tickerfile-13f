"""The daily EDGAR poll: index parsing, the since rule, and the amendment chain.

The network is never touched. A full index line is a string, and a filing is a
document the parser already has fixtures for, so the test runs the same code on
a database it builds in a temporary folder.
"""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import fetch, normalize, poll, state  # noqa: E402
from scripts.bootstrap import recent_quarter_ends, window_for  # noqa: E402


def index_line(form: str, name: str, cik: str, filed: str, path: str) -> str:
    """One fixed-width line, built the way the SEC builds it."""
    return f"{form:<17}{name:<62}{cik:>12}{filed:>12}  {path}"


class WindowTest(unittest.TestCase):
    def test_window_for_maps_each_quarter(self):
        self.assertEqual(window_for("2026-06-30"), "01jun2026-31aug2026")
        self.assertEqual(window_for("2026-03-31"), "01mar2026-31may2026")
        self.assertEqual(window_for("2025-09-30"), "01sep2025-30nov2025")
        self.assertEqual(window_for("2025-12-31"), "01dec2025-28feb2026")

    def test_recent_quarter_ends_skips_today(self):
        ends = recent_quarter_ends(date(2026, 12, 11), 3)
        self.assertEqual([day.isoformat() for day in ends],
                         ["2026-09-30", "2026-06-30", "2026-03-31"])
        self.assertEqual(recent_quarter_ends(date(2026, 9, 30), 2)[0].isoformat(),
                         "2026-06-30")


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.body = (
            "Description:           Master Index of EDGAR Dissemination Feed by Form Type\n"
            "Form Type   Company Name                                                  CIK"
            "         Date Filed  File Name\n"
            "-------------------------------------------------------------------------------\n"
            + index_line("13F-HR", "&PARTNERS", "107136", "2026-11-16",
                         "edgar/data/107136/0001214659-26-014210.txt")
            + "\n"
            + index_line("13F-HR/A", "ACME CAPITAL LLC", "1234567", "2026-11-20",
                         "edgar/data/1234567/0001234567-26-000001.txt")
            + "\n"
            + index_line("13F-NT", "A NOTICE FUND", "7654321", "2026-11-21",
                         "edgar/data/7654321/0007654321-26-000002.txt")
            + "\n"
            + index_line("10-K", "NOT A 13F", "999999", "2026-11-22",
                         "edgar/data/999999/0009999999-26-000003.txt")
            + "\n"
        ).encode("latin-1")

    def test_rows_are_13f_only_and_zero_padded(self):
        rows = poll.index_rows(self.body, "2026-11-01")
        self.assertEqual([row["form"] for row in rows], ["13F-HR", "13F-HR/A", "13F-NT"])
        self.assertEqual(rows[0]["cik"], "0000107136")
        self.assertEqual(rows[0]["accession"], "0001214659-26-014210")
        self.assertEqual(rows[0]["name"], "&PARTNERS")

    def test_since_drops_older_rows(self):
        rows = poll.index_rows(self.body, "2026-11-20")
        self.assertEqual([row["accession"] for row in rows],
                         ["0001234567-26-000001", "0007654321-26-000002"])

    def test_rows_are_oldest_first(self):
        rows = poll.index_rows(self.body, "2026-11-01")
        self.assertEqual([row["filed"] for row in rows],
                         sorted(row["filed"] for row in rows))

    def test_bad_lines_are_ignored(self):
        body = b"13F-HR broken\n" + self.body
        self.assertEqual(len(poll.index_rows(body, "2026-11-01")), 3)


class DateTest(unittest.TestCase):
    def test_quarter_end(self):
        self.assertEqual(poll.quarter_end(date(2026, 12, 11)), date(2026, 9, 30))
        self.assertEqual(poll.quarter_end(date(2026, 9, 30)), date(2026, 9, 30))
        self.assertEqual(poll.quarter_end(date(2027, 1, 4)), date(2026, 12, 31))

    def test_quarter_end_predicate(self):
        self.assertTrue(poll.is_quarter_end("2026-06-30"))
        self.assertFalse(poll.is_quarter_end("2026-06-29"))
        self.assertFalse(poll.is_quarter_end("not a date"))

    def test_quarters_between_spans_the_new_year(self):
        self.assertEqual(
            poll.quarters_between(date(2026, 11, 1), date(2027, 2, 1)),
            [(2026, 4), (2027, 1)])


class DbTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Path(self.folder.name) / "13f.sqlite"
        self.conn = normalize.open_db(self.db)
        for period in ("2026-03-31", "2026-06-30"):
            self.conn.execute(
                "INSERT INTO stock_period VALUES (?,?,?,?,?,?)",
                (period, "75734B100", "REDDIT INC", 10, 100, 1000))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def _filing(self, accession, filed, amendment_type=None, is_amendment=0):
        self.conn.execute(
            "INSERT INTO filings (accession, cik, name, form, period, filed,"
            " is_amendment, amendment_type, report_type, other_managers, effective)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,0)",
            (accession, "0000107136", "TEST FUND", "13F-HR", "2026-06-30", filed,
             is_amendment, amendment_type, "13F HOLDINGS REPORT", ""))

    def _position(self, accession, cusip, shares):
        self.conn.execute(
            "INSERT INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("2026-06-30", accession, "0000107136", cusip, "ISSUER", "COM",
             shares * 10, shares, "SH", "", "", ""))

    def test_restatement_replaces_the_base_positions(self):
        from scripts.poll import refresh_effective
        self._filing("A", "2026-08-10")
        self._position("A", "75734B100", 100)
        refresh_effective(self.conn, "0000107136", "2026-06-30")

        self._filing("B", "2026-08-20", "RESTATEMENT", 1)
        self._position("B", "75734B100", 90)
        effective = refresh_effective(self.conn, "0000107136", "2026-06-30")

        self.assertEqual(effective, {"B"})
        rows = self.conn.execute(
            "SELECT accession, shares FROM positions WHERE period = ?", ("2026-06-30",)).fetchall()
        self.assertEqual(rows, [("B", 90)])
        flags = dict(self.conn.execute("SELECT accession, effective FROM filings").fetchall())
        self.assertEqual(flags, {"A": 0, "B": 1})

    def test_new_holdings_adds_to_the_base(self):
        from scripts.poll import refresh_effective
        self._filing("A", "2026-08-10")
        self._position("A", "75734B100", 100)
        refresh_effective(self.conn, "0000107136", "2026-06-30")

        self._filing("B", "2026-08-20", "NEW HOLDINGS", 1)
        self._position("B", "594918104", 5)
        effective = refresh_effective(self.conn, "0000107136", "2026-06-30")

        self.assertEqual(effective, {"A", "B"})
        rows = self.conn.execute(
            "SELECT accession FROM positions WHERE period = ? ORDER BY accession",
            ("2026-06-30",)).fetchall()
        self.assertEqual(rows, [("A",), ("B",)])

    def test_since_is_the_newest_period_when_the_check_is_later(self):
        # The database has Q3. A saved check in December must not hide the
        # Q3 filings that were never imported: start the day after Q3.
        path = Path(self.folder.name) / "last-check.json"
        self.conn.execute(
            "INSERT INTO stock_period VALUES (?,?,?,?,?,?)",
            ("2026-09-30", "75734B100", "REDDIT INC", 10, 100, 1000))
        self.conn.commit()
        state.write_last_check({"lastCheck": "2026-12-10"}, path)
        self.assertEqual(poll.resolve_since(self.conn, None, path), "2026-10-01")

    def test_since_is_the_saved_check_when_it_is_older(self):
        # A failed run left the check behind the database. The overlap date is
        # earlier, so the retry starts there.
        path = Path(self.folder.name) / "last-check.json"
        self.conn.execute(
            "INSERT INTO stock_period VALUES (?,?,?,?,?,?)",
            ("2026-09-30", "75734B100", "REDDIT INC", 10, 100, 1000))
        self.conn.commit()
        state.write_last_check({"lastCheck": "2026-09-25"}, path)
        self.assertEqual(poll.resolve_since(self.conn, None, path), "2026-09-22")

    def test_since_falls_back_to_the_database_when_the_cache_is_cold(self):
        path = Path(self.folder.name) / "last-check.json"
        # The saved check is December but the newest period is June: the
        # database cannot support the saved date, so start after June.
        state.write_last_check({"lastCheck": "2026-12-10"}, path)
        self.assertEqual(poll.resolve_since(self.conn, None, path), "2026-07-01")

    def test_explicit_since_wins(self):
        self.assertEqual(poll.resolve_since(self.conn, "2026-01-05", "seen/none.json"),
                         "2026-01-05")

    def test_a_failed_filing_is_recorded_and_not_written(self):
        from unittest.mock import patch
        body = (index_line("13F-HR", "BROKEN FUND", "107136", "2026-11-16",
                           "edgar/data/107136/0001214659-26-014210.txt") + "\n")

        def getter(url, allow_404=False):
            return body.encode("latin-1"), 200

        with patch("scripts.poll.fetch.fetch_filing",
                   side_effect=fetch.FetchFailed("boom")):
            result = poll.run(self.conn, since="2026-11-16", until="2026-11-17",
                              getter=getter, log=lambda *_: None)

        self.assertEqual(result["new"], 0)
        self.assertEqual(len(result["failed"]), 1)
        self.assertEqual(result["failed"][0]["accession"], "0001214659-26-014210")
        self.assertEqual(
            self.conn.execute("SELECT count(*) FROM filings").fetchone()[0], 0)


class AllowPartialTest(unittest.TestCase):
    """One bad filing must not stop the daily tree."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Path(self.folder.name) / "13f.sqlite"
        conn = normalize.open_db(self.db)
        conn.execute(
            "INSERT INTO stock_period VALUES (?,?,?,?,?,?)",
            ("2026-09-30", "75734B100", "REDDIT INC", 10, 100, 1000))
        conn.commit()
        conn.close()
        self.summary = Path(self.folder.name) / "poll.json"
        self.failed = {
            "new": 0,
            "failed": [{"accession": "A", "cik": "1", "error": "boom"}],
            "latest": "2026-09-30",
        }

    def tearDown(self):
        self.folder.cleanup()

    def _main(self, *extra):
        from unittest.mock import patch
        argv = ["--db", str(self.db), "--summary", str(self.summary), *extra]
        with patch("scripts.poll.run", return_value=self.failed):
            return poll.main(argv)

    def test_default_stops_on_a_failed_filing(self):
        self.assertEqual(self._main(), 1)

    def test_allow_partial_lets_the_build_run(self):
        self.assertEqual(self._main("--allow-partial"), 0)
        self.assertEqual(json.loads(self.summary.read_text())["failed"][0]["accession"], "A")


class StateTest(unittest.TestCase):
    def test_roundtrip_and_overlap(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "seen" / "last-check.json"
            self.assertEqual(state.read_last_check(path), {})
            state.write_last_check({"lastCheck": "2026-12-10"}, path)
            self.assertEqual(state.read_last_check(path)["lastCheck"], "2026-12-10")
            self.assertEqual(state.overlaps("2026-12-10"), "2026-12-07")
            json.loads(path.read_text(encoding="utf-8"))

    def test_bad_date_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "last-check.json"
            state.write_last_check({"lastCheck": "yesterday"}, path)
            self.assertEqual(state.read_last_check(path)["lastCheck"], "yesterday")


if __name__ == "__main__":
    unittest.main()
