"""Cover page and information table parsers. Plan sections 6.3 and 12.1.

Status: skeleton. Phase 0 step 2 fills the bodies. The surface below is fixed
now so the other modules and the tests can import it.

Three rules from the plan shape this file:

1. The information table is found by its XML root tag, never by file name. A
   filer may call it `holdings.xml`, `infotable.xml`, `53405.xml`, or anything
   else. Plan section 6.3.
2. A parse failure raises `ParseError` and is quarantined and counted. It is
   never dropped silently and never patched into a guess. Plan section 12.5.
3. A 13F-NT has no information table. That is not an error.
"""

from __future__ import annotations


class ParseError(Exception):
    """The XML is not a 13F document this parser can read.

    Raised for a broken document, a missing required element, a negative value,
    or a root tag that is not a 13F cover page or information table.
    """


def parse_cover_page(xml: bytes) -> dict:
    """Read a `primary_doc.xml` cover page.

    Returns a dict with these keys:

        accession        filled by the caller from the index, not from the XML
        cik              from `filingManager`, zero padded to 10 digits
        name             `filingManager` name
        form             `formType`, for example 13F-HR
        period           `periodOfReport`, YYYY-MM-DD
        filed            filled by the caller from the index
        isAmendment      from `isAmendment`
        amendmentType    RESTATEMENT, NEW HOLDINGS, or None
        amendmentNo      from `amendmentNo`, or None
        reportType       `reportType`, for example `13F HOLDINGS REPORT`
        otherManagers    list of `otherManager` names, possibly empty
        signatureDate    `signatureBlock/signatureDate`, or None

    Raises `ParseError` when the root tag is not `edgarSubmission` or a required
    field is missing.
    """
    raise NotImplementedError("Phase 0 step 2")


def parse_information_table(xml: bytes) -> list[dict]:
    """Read an information table XML into position rows.

    Returns one dict per `infoTable` element, in document order, with these keys:

        cusip            `cusip`, 9 characters
        issuer           `nameOfIssuer`
        title            `titleOfClass`
        value            `value`, integer dollars
        shares           `shrsOrPrnAmt/sshPrnamt`, integer
        shareType        `shrsOrPrnAmt/sshPrnamtType`, SH or PRN
        putCall          `putCall`, Put or Call, or None
        discretion       `investmentDiscretion`, or None
        otherManager     `otherManager`, or None

    Duplicate rows are kept. Summing them is `scripts/normalize.py`, so the
    parser output stays a faithful copy of the filing.

    Raises `ParseError` when the root tag is not `informationTable`, a required
    element is missing, or a value is negative.
    """
    raise NotImplementedError("Phase 0 step 2")


def is_information_table(xml: bytes) -> bool:
    """True when the document's root tag is `informationTable`.

    Used to pick the table out of a filing index without trusting the file name.
    A document that cannot be read returns False; the caller quarantines it when
    no table is found at all.
    """
    raise NotImplementedError("Phase 0 step 2")
