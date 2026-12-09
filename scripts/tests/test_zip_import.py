"""The streaming quarterly ZIP import. Plan sections 6.4 and 12.2.

The real data set is about 100 MB and its information table is about 400 MB
uncompressed. The reader streams rows out of the ZIP and never extracts it. The
committed slice in `fixtures/zip/slice/` proves the reader and the column names
without the download.

The accuracy check needs the real file:

    python3 scripts/compare_zip.py --zip /tmp/13f/2026q2.zip --period 2026-06-30

Its result is in `docs/phase0-report.md`.
"""

import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.bootstrap import (  # noqa: E402
    import_period,
    iter_rows,
    quarter_from_period,
    to_iso,
    value_scale,
)

SLICE = ROOT / "fixtures" / "zip" / "slice" / "13f-slice.zip"
PERIOD = "2026-06-30"


class Dates(unittest.TestCase):
    def test_day_month_year(self):
        # The data set writes 30-JUN-2026.
        self.assertEqual(to_iso("30-JUN-2026"), "2026-06-30")
        self.assertEqual(to_iso("01-JAN-2023"), "2023-01-01")

    def test_month_day_year(self):
        # The XML cover page writes 06-30-2026.
        self.assertEqual(to_iso("06-30-2026"), "2026-06-30")

    def test_already_iso(self):
        self.assertEqual(to_iso("2026-06-30"), "2026-06-30")

    def test_quarter_name(self):
        self.assertEqual(quarter_from_period("2026-06-30"), "2026q2")
        self.assertEqual(quarter_from_period("2026-09-30"), "2026q3")
        self.assertEqual(quarter_from_period("2026-12-31"), "2026q4")
        self.assertEqual(quarter_from_period("2026-03-31"), "2026q1")


class Values(unittest.TestCase):
    def test_dollars_from_2023(self):
        self.assertEqual(value_scale("2026-06-30"), 1)

    def test_thousands_before_2023(self):
        self.assertEqual(value_scale("2022-12-31"), 1000)


class Streaming(unittest.TestCase):
    def test_rows_come_out_of_the_zip_without_extraction(self):
        with zipfile.ZipFile(SLICE) as archive:
            names = set(archive.namelist())
        self.assertEqual(names, {"SUBMISSION.tsv", "COVERPAGE.tsv", "INFOTABLE.tsv"})
        rows = list(iter_rows(SLICE, "INFOTABLE"))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["CUSIP"], "037833100")

    def test_a_generator_stops_early_without_leaking(self):
        generator = iter_rows(SLICE, "INFOTABLE")
        first = next(generator)
        generator.close()
        self.assertEqual(first["CUSIP"], "037833100")

    def test_unknown_table_is_refused(self):
        with self.assertRaises(ValueError):
            list(iter_rows(SLICE, "NOT_A_TABLE"))


class Import(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = import_period(SLICE, PERIOD)

    def test_filing_and_fund_counts(self):
        # Three filings: the base, the notice and the restatement.
        self.assertEqual(self.result["filings"], 3)
        # Two filers. The restatement does not make a third.
        self.assertEqual(self.result["funds"], 2)

    def test_position_count_counts_every_row(self):
        # Duplicate CUSIP rows stay separate here; summing is normalize.py.
        self.assertEqual(self.result["positions"], 5)

    def test_value_buckets(self):
        fund = self.result["byCik"]["0000000001"]
        self.assertEqual(fund["positions"], 4)
        self.assertEqual(fund["reportedTotal"], 925000)
        self.assertEqual(fund["stockValue"], 750000)
        self.assertEqual(fund["optionValue"], 100000)
        self.assertEqual(fund["nonStockValue"], 75000)
        self.assertEqual(fund["optionCount"], 1)
        self.assertEqual(fund["bondCount"], 1)

    def test_the_total_identity_holds(self):
        fund = self.result["byCik"]["0000000001"]
        self.assertEqual(
            fund["reportedTotal"],
            fund["stockValue"] + fund["optionValue"] + fund["nonStockValue"],
        )
        self.assertEqual(
            self.result["reportedTotal"],
            self.result["stockValue"] + self.result["optionValue"] + self.result["nonStockValue"],
        )

    def test_an_amendment_does_not_count_as_a_fund_of_its_own(self):
        self.assertIn("0000000001-26-000003", self.result["byAccession"])
        self.assertTrue(self.result["byAccession"]["0000000001-26-000003"]["isAmendment"])
        self.assertEqual(
            self.result["byAccession"]["0000000001-26-000003"]["amendmentType"], "RESTATEMENT"
        )
        # One base filing for the fund. The restatement is a second filing of
        # the same fund, not a second fund.
        self.assertEqual(self.result["byCik"]["0000000001"]["filings"], 1)

    def test_a_notice_has_no_positions(self):
        notice = self.result["byCik"]["0000000002"]
        self.assertEqual(notice["positions"], 0)
        self.assertEqual(notice["reportedTotal"], 0)

    def test_another_period_is_empty(self):
        self.assertEqual(import_period(SLICE, "2026-09-30")["filings"], 0)


if __name__ == "__main__":
    unittest.main()

class NestedLayoutTest(unittest.TestCase):
    """One SEC window stores its tables inside a folder. The reader must cope."""

    def test_iter_rows_finds_a_table_in_a_folder(self):
        import io
        import zipfile
        from scripts.bootstrap import iter_rows

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("01JUN2025-31AUG2025_form13f/SUBMISSION.tsv",
                             "ACCESSION_NUMBER\tCIK\tPERIODOFREPORT\n"
                             "0000000001-25-000001\t0000000001\t30-JUN-2025\n")
        path = self.enterContext(__import__("tempfile").NamedTemporaryFile(suffix=".zip"))
        path.write(buffer.getvalue())
        path.flush()
        rows = list(iter_rows(path.name, "SUBMISSION"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["CIK"], "0000000001")
