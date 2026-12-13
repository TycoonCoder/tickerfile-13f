"""The parser against 20 real SEC filings. Plan sections 12.5 and 13.2.

Each test names the case it covers, and the case tag is in the filing's
`fixture.json`. The golden files in `fixtures/expected/` are compared whole, so
a parser change that moves one row or one number fails here.

The filings come from EDGAR and are committed as downloaded. The information
table file names are the ones the filers chose, which is why the parser picks the
table by root tag.
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.parse import (  # noqa: E402
    ParseError,
    is_cover_page,
    is_information_table,
    parse_cover_page,
    parse_information_table,
)

FILINGS = ROOT / "fixtures" / "filings"
EXPECTED = ROOT / "fixtures" / "expected"
MALFORMED = ROOT / "fixtures" / "malformed"

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ACC_RESTATEMENT = "0002057637-26-000006"      # AMERIFLEX GROUP, 13F-HR/A RESTATEMENT
ACC_NEW_HOLDINGS = "0001193125-26-463479"     # Blackstone, 13F-HR/A NEW HOLDINGS
ACC_NOTICE = "0001467532-26-000007"           # Invesco (Bermuda), 13F-NT
ACC_OPTION_BOND_SPLIT = "0001404574-26-000027"  # 683 Capital, put, call, PRN, split CUSIP


def read(path: Path) -> bytes:
    return path.read_bytes()


def fixture_dirs() -> list[Path]:
    return sorted(path for path in FILINGS.iterdir() if path.is_dir())


def information_table_path(directory: Path) -> Path | None:
    """The information table in a filing, found by root tag rather than name."""
    for path in sorted(directory.glob("*.xml")):
        if path.name == "primary_doc.xml":
            continue
        if is_information_table(read(path)):
            return path
    return None


def parse_fixture(directory: Path) -> dict:
    provenance = json.loads((directory / "fixture.json").read_text(encoding="utf-8"))
    filing = parse_cover_page(read(directory / "primary_doc.xml"))
    table = information_table_path(directory)
    positions = parse_information_table(read(table)) if table else []
    return {
        "filing": {
            "accession": provenance["accession"],
            "cik": filing["cik"],
            "name": filing["name"],
            "form": filing["form"],
            "period": filing["period"],
            "filed": provenance["filed"],
            "isAmendment": filing["isAmendment"],
            "amendmentType": filing["amendmentType"],
            "reportType": filing["reportType"],
            "otherManagers": filing["otherManagers"],
            "signatureDate": filing["signatureDate"],
        },
        "positions": positions,
    }


class GoldenFiles(unittest.TestCase):
    def test_twenty_filings(self):
        self.assertEqual(len(fixture_dirs()), 20)

    def test_every_filing_matches_its_golden_file(self):
        for directory in fixture_dirs():
            with self.subTest(accession=directory.name):
                expected = json.loads(
                    (EXPECTED / f"{directory.name}.json").read_text(encoding="utf-8")
                )
                self.assertEqual(parse_fixture(directory), expected)

    def test_every_filing_has_a_golden_file(self):
        for directory in fixture_dirs():
            with self.subTest(accession=directory.name):
                self.assertTrue((EXPECTED / f"{directory.name}.json").exists())

    def test_dates_are_iso(self):
        for directory in fixture_dirs():
            filing = parse_fixture(directory)["filing"]
            with self.subTest(accession=directory.name):
                self.assertRegex(filing["period"], ISO_DATE)
                self.assertRegex(filing["filed"], ISO_DATE)


class Amendments(unittest.TestCase):
    def test_restatement(self):
        filing = parse_fixture(FILINGS / ACC_RESTATEMENT)["filing"]
        self.assertEqual(filing["form"], "13F-HR/A")
        self.assertTrue(filing["isAmendment"])
        self.assertEqual(filing["amendmentType"], "RESTATEMENT")

    def test_new_holdings(self):
        filing = parse_fixture(FILINGS / ACC_NEW_HOLDINGS)["filing"]
        self.assertEqual(filing["form"], "13F-HR/A")
        self.assertTrue(filing["isAmendment"])
        self.assertEqual(filing["amendmentType"], "NEW HOLDINGS")

    def test_every_amendment_declares_its_type(self):
        for directory in fixture_dirs():
            filing = parse_fixture(directory)["filing"]
            if not filing["isAmendment"]:
                continue
            with self.subTest(accession=directory.name):
                self.assertIn(filing["amendmentType"], {"RESTATEMENT", "NEW HOLDINGS"})


class Notices(unittest.TestCase):
    def test_notice_has_no_information_table(self):
        directory = FILINGS / ACC_NOTICE
        parsed = parse_fixture(directory)
        self.assertEqual(parsed["filing"]["form"], "13F-NT")
        self.assertEqual(parsed["filing"]["reportType"], "13F NOTICE")
        self.assertIsNone(information_table_path(directory))
        self.assertEqual(parsed["positions"], [])

    def test_notice_names_the_other_manager(self):
        filing = parse_fixture(FILINGS / ACC_NOTICE)["filing"]
        self.assertEqual(filing["otherManagers"], ["Invesco Ltd."])

    def test_notice_is_not_an_amendment(self):
        filing = parse_fixture(FILINGS / ACC_NOTICE)["filing"]
        self.assertFalse(filing["isAmendment"])


class RowTypes(unittest.TestCase):
    def test_put_and_call_rows_are_kept(self):
        positions = parse_fixture(FILINGS / ACC_OPTION_BOND_SPLIT)["positions"]
        puts = [row for row in positions if row["putCall"] == "Put"]
        calls = [row for row in positions if row["putCall"] == "Call"]
        self.assertEqual(len(puts), 22)
        self.assertEqual(len(calls), 4)
        # A 13F option row carries the underlying CUSIP and a share count.
        self.assertEqual(puts[0]["cusip"], "00287Y109")
        self.assertEqual(puts[0]["shareType"], "SH")
        self.assertGreater(puts[0]["shares"], 0)

        self.assertEqual(
            [row["putCall"] for row in parse_fixture(FILINGS / ACC_NEW_HOLDINGS)["positions"] if row["putCall"]],
            ["Call"],
        )

    def test_bond_rows_are_kept_with_their_share_type(self):
        positions = parse_fixture(FILINGS / ACC_OPTION_BOND_SPLIT)["positions"]
        bonds = [row for row in positions if row["shareType"] == "PRN"]
        self.assertEqual(len(bonds), 3)
        self.assertEqual(bonds[0]["cusip"], "10806XAJ1")
        self.assertTrue(bonds[0]["title"].startswith("NOTE"))
        self.assertIsNone(bonds[0]["putCall"])

    def test_split_cusip_rows_are_kept_separate(self):
        positions = parse_fixture(FILINGS / ACC_OPTION_BOND_SPLIT)["positions"]
        rows = [row for row in positions if row["cusip"] == "02043Q107"]
        self.assertEqual([row["shares"] for row in rows], [82000, 107500])
        self.assertEqual([row["value"] for row in rows], [20232680, 26524550])
        # The parser must not sum them. normalize.py does that.
        self.assertEqual(len(rows), 2)

    def test_large_table(self):
        positions = parse_fixture(FILINGS / ACC_RESTATEMENT)["positions"]
        self.assertEqual(len(positions), 1386)


class TableDiscovery(unittest.TestCase):
    def test_table_file_names_vary(self):
        names = {
            information_table_path(directory).name
            for directory in fixture_dirs()
            if information_table_path(directory) is not None
        }
        # Filer-chosen names. A reader that looked for "infotable.xml" would miss
        # most of these.
        self.assertGreaterEqual(len(names), 4)
        self.assertNotEqual(names, {"infotable.xml"})

    def test_a_cover_page_is_not_a_table(self):
        cover = read(FILINGS / ACC_OPTION_BOND_SPLIT / "primary_doc.xml")
        self.assertTrue(is_cover_page(cover))
        self.assertFalse(is_information_table(cover))


class Quarantine(unittest.TestCase):
    def test_malformed_documents_raise(self):
        files = sorted(MALFORMED.glob("*.xml"))
        self.assertGreaterEqual(len(files), 4)
        for path in files:
            note = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
            with self.subTest(fixture=path.name):
                # `wrong-root.xml` is a cover page read as a table, so it goes
                # through the table parser. Only the 10-K cover page is a cover
                # page test.
                parser = (
                    parse_cover_page
                    if path.name == "cover-not-13f.xml"
                    else parse_information_table
                )
                with self.assertRaises(ParseError):
                    parser(read(path))
                self.assertTrue(note["why"])
                self.assertTrue(note["expect"].startswith("ParseError"))

    def test_a_document_that_is_not_a_table_is_not_picked(self):
        # The table finder returns False instead of raising, so the caller can
        # quarantine the filing once no table is found at all. A document whose
        # root is right but whose rows are bad is still a table: it fails at
        # parse time, not at discovery.
        not_tables = {
            "truncated-information-table.xml",
            "wrong-root.xml",
            "cover-not-13f.xml",
        }
        tables_with_a_bad_row = {
            "empty-information-table.xml",
            "negative-shares.xml",
        }
        for name in not_tables:
            with self.subTest(fixture=name):
                self.assertFalse(is_information_table(read(MALFORMED / name)))
        for name in tables_with_a_bad_row:
            with self.subTest(fixture=name):
                self.assertTrue(is_information_table(read(MALFORMED / name)))
        self.assertEqual(
            not_tables | tables_with_a_bad_row,
            {path.name for path in MALFORMED.glob("*.xml")},
        )


class DateFormats(unittest.TestCase):
    """Filers write one-digit months and days. The SEC schema shows two."""

    COVER = b"""<edgarSubmission>
  <headerData>
    <submissionType>13F-HR</submissionType>
    <filerInfo><filer><credentials><cik>1643792</cik></credentials></filer></filerInfo>
  </headerData>
  <formData>
    <coverPage>
      <reportCalendarOrQuarter>09-30-2026</reportCalendarOrQuarter>
      <filingManager><name>TEST FUND</name></filingManager>
      <signatureBlock><signatureDate>11-2-2026</signatureDate></signatureBlock>
    </coverPage>
  </formData>
</edgarSubmission>"""

    def test_one_digit_month_and_day(self):
        filing = parse_cover_page(self.COVER)
        self.assertEqual(filing["period"], "2026-09-30")
        self.assertEqual(filing["signatureDate"], "2026-11-02")

    def test_two_digits_still_parse(self):
        filing = parse_cover_page(self.COVER.replace(b"11-2-2026", b"11-20-2026"))
        self.assertEqual(filing["signatureDate"], "2026-11-20")


class TableDefects(unittest.TestCase):
    """Two defects in real filings: a bad namespace URI and an empty row."""

    INVALID_URI = b"""<?xml version="1.0"?>
<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance ">
  <infoTable>
    <nameOfIssuer>3M CO</nameOfIssuer><titleOfClass>COM</titleOfClass>
    <cusip>88579Y101</cusip><value>1430896</value>
    <shrsOrPrnAmt><sshPrnamt>8717</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
</informationTable>"""

    PLACEHOLDER = b"""<informationTable>
  <infoTable>
    <nameOfIssuer> </nameOfIssuer><titleOfClass>COM</titleOfClass>
    <cusip>000000000</cusip><value>0</value>
    <shrsOrPrnAmt><sshPrnamt>0</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
</informationTable>"""

    def test_a_trailing_space_in_a_namespace_uri_is_repaired(self):
        self.assertTrue(is_information_table(self.INVALID_URI))
        rows = parse_information_table(self.INVALID_URI)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cusip"], "88579Y101")

    def test_an_empty_filing_is_an_empty_table(self):
        self.assertEqual(parse_information_table(self.PLACEHOLDER), [])

    def test_a_placeholder_row_is_not_a_holding(self):
        table = self.PLACEHOLDER.replace(
            b"</informationTable>",
            b"<infoTable><nameOfIssuer>ACME CORP</nameOfIssuer>"
            b"<cusip>000000001</cusip><value>1000</value>"
            b"<shrsOrPrnAmt><sshPrnamt>10</sshPrnamt></shrsOrPrnAmt></infoTable>"
            b"</informationTable>",
        )
        rows = parse_information_table(table)
        self.assertEqual([row["cusip"] for row in rows], ["000000001"])


class CommentsAndInstructions(unittest.TestCase):
    """Filers leave comments and processing instructions in the XML.

    lxml gives those nodes a callable tag, so etree.QName rejects them. They
    are not rows and must be skipped.
    """

    XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<!-- A filing agent may leave comments around the rows. -->
<informationTable>
  <!-- and inside the table -->
  <infoTable>
    <nameOfIssuer>ACME CORP</nameOfIssuer>
    <titleOfClass>COM</titleOfClass>
    <cusip>000000000</cusip>
    <value>1000</value>
    <shrsOrPrnAmt>
      <!-- a nested note -->
      <sshPrnamt>10</sshPrnamt>
      <sshPrnamtType>SH</sshPrnamtType>
    </shrsOrPrnAmt>
    <?filing-agent note?>
  </infoTable>
</informationTable>
"""

    def test_comments_and_instructions_are_skipped(self):
        self.assertTrue(is_information_table(self.XML))
        rows = parse_information_table(self.XML)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cusip"], "000000000")
        self.assertEqual(rows[0]["value"], 1000)
        self.assertEqual(rows[0]["shares"], 10)


if __name__ == "__main__":
    unittest.main()
