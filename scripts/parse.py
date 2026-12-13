"""Cover page and information table parsers. Plan sections 6.3 and 12.1.

Three rules from the plan shape this file:

1. The information table is found by its XML root tag, never by file name. A
   filer may call it `holdings.xml`, `infotable.xml`, `53405.xml`, or anything
   else. Plan section 6.3.
2. A parse failure raises `ParseError` and is quarantined and counted. It is
   never dropped silently and never patched into a guess. Plan section 12.5.
3. A 13F-NT has no information table. That is not an error.

Namespaces: most 13F XML has no namespace, but some filers add a default one, so
every lookup matches on the local name. The rows keep the document order of the
filing. Duplicate rows are kept here; summing them is `scripts/normalize.py`.

Values are as filed. 13F values are whole dollars for periods from 2023-01-03
and thousands before. This parser does not scale them; the caller does.
"""

from __future__ import annotations

import re

from lxml import etree


class ParseError(Exception):
    """The XML is not a 13F document this parser can read.

    Raised for a broken document, a missing required element, a negative value,
    or a root tag that is not a 13F cover page or information table.
    """


COVER_PAGE_ROOT = "edgarSubmission"
INFORMATION_TABLE_ROOT = "informationTable"

# 13F-HR, 13F-HR/A, 13F-NT, 13F-NT/A. The form on the cover page is the source
# of truth; the index the filing came from is not trusted for the form.
FORM_RE = re.compile(r"^13F-(HR|NT)(/A)?$")

_WHITESPACE = re.compile(r"\s+")

# The 13F cover page schema uses MM-DD-YYYY. The output uses ISO 8601, so every
# date is converted here and a caller never sees the filing's format.
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Filers write the month and day with one or two digits ("11-2-2026"). The SEC
# schema shows two, but it does not enforce it, so accept both here.
_US_DATE = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})$")

# Some filing agents leave a space at the end of a namespace URI, which lxml
# rejects as "not a valid URI". The document is otherwise well formed, so a
# retry trims the space instead of throwing the filing away.
_XMLNS = re.compile(rb'(xmlns(?::[A-Za-z_][\w.-]*)?\s*=\s*)(["\'])([^"\']*)(\2)')


def _trim_namespace_uris(xml: bytes) -> bytes:
    def trim(match: re.Match) -> bytes:
        return match.group(1) + match.group(2) + match.group(3).strip() + match.group(2)

    return _XMLNS.sub(trim, xml)


def _root(xml: bytes) -> etree._Element:
    if not xml or not xml.strip():
        raise ParseError("empty document")
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        return etree.fromstring(xml, parser)
    except etree.XMLSyntaxError as exc:
        if "is not a valid URI" in str(exc):
            repaired = _trim_namespace_uris(xml)
            if repaired != xml:
                try:
                    return etree.fromstring(repaired, parser)
                except etree.XMLSyntaxError:
                    pass
        raise ParseError(f"not well-formed XML: {exc}") from exc


def _localname(node: etree._Element) -> str:
    """The local name of an element, or "" for a comment or processing instruction.

    A filing tool may leave comments in the XML. lxml gives those nodes a
    callable tag, so etree.QName rejects them. They never match an element.
    """
    tag = node.tag
    if not isinstance(tag, str):
        return ""
    return etree.QName(tag).localname


def _children(node: etree._Element, name: str) -> list[etree._Element]:
    """Direct children with this local name, in document order."""
    return [child for child in node if _localname(child) == name]


def _child(node: etree._Element, name: str) -> etree._Element | None:
    found = _children(node, name)
    return found[0] if found else None


def _child_text(node: etree._Element, name: str) -> str | None:
    found = _child(node, name)
    if found is None or found.text is None:
        return None
    text = _WHITESPACE.sub(" ", found.text).strip()
    return text or None


def _deep_text(node: etree._Element, *names: str) -> str | None:
    """First non-empty text for any of these local names, in document order."""
    for name in names:
        for found in node.xpath(f".//*[local-name()='{name}']"):
            if found.text and found.text.strip():
                return _WHITESPACE.sub(" ", found.text).strip()
    return None


def _deep_nodes(node: etree._Element, name: str) -> list[etree._Element]:
    return node.xpath(f".//*[local-name()='{name}']")


def _date(text: str | None, field: str, *, required: bool = True) -> str | None:
    """Return a YYYY-MM-DD date from the cover page's MM-DD-YYYY, or from ISO."""
    if text is None:
        if required:
            raise ParseError(f"missing {field}")
        return None
    if _ISO_DATE.match(text):
        return text
    match = _US_DATE.match(text)
    if match:
        month, day, year = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"
    raise ParseError(f"{field} is not a date: {text!r}")


def _integer(text: str | None, field: str, *, required: bool = True) -> int | None:
    if text is None:
        if required:
            raise ParseError(f"missing {field}")
        return None
    cleaned = text.replace(",", "").replace("$", "").strip()
    if cleaned == "":
        if required:
            raise ParseError(f"empty {field}")
        return None
    try:
        return int(cleaned)
    except ValueError as exc:
        raise ParseError(f"{field} is not a whole number: {text!r}") from exc


def root_tag(xml: bytes) -> str:
    """Return the local name of the root element, or "" when it cannot be read."""
    try:
        return _localname(_root(xml))
    except ParseError:
        return ""


def is_information_table(xml: bytes) -> bool:
    """True when the document's root tag is `informationTable`.

    Used to pick the table out of a filing index without trusting the file name.
    A document that cannot be read returns False; the caller quarantines the
    filing when no table is found at all.
    """
    return root_tag(xml) == INFORMATION_TABLE_ROOT


def is_cover_page(xml: bytes) -> bool:
    """True when the document's root tag is `edgarSubmission`."""
    return root_tag(xml) == COVER_PAGE_ROOT


def parse_cover_page(xml: bytes) -> dict:
    """Read a `primary_doc.xml` cover page.

    Returns a dict with these keys:

        cik              from the filer credentials, zero padded to 10 digits
        name             the filing manager name, else the filer company name
        form             `submissionType`, for example 13F-HR
        period           `periodOfReport`, YYYY-MM-DD
        isAmendment      True for a 13F-HR/A or 13F-NT/A
        amendmentType    RESTATEMENT, NEW HOLDINGS, or None
        amendmentNo      from `amendmentNo`, or None
        reportType       `reportType`, for example `13F HOLDINGS REPORT`
        combination      True when reportType is 13F COMBINATION REPORT
        otherManagers    list of other manager names, possibly empty
        signatureDate    `signatureBlock/signatureDate`, or None
        notice           True for a 13F-NT or 13F-NT/A

    `accession` and `filed` are not in the XML. The caller sets them from the
    filing index.

    Raises `ParseError` when the root tag is not `edgarSubmission`, the form is
    not a 13F form, or a required field is missing.
    """
    root = _root(xml)
    if _localname(root) != COVER_PAGE_ROOT:
        raise ParseError(f"not a cover page: root is {_localname(root)!r}")

    form = _deep_text(root, "submissionType")
    if form is None:
        raise ParseError("missing submissionType")
    form = form.upper().replace(" ", "")
    if not FORM_RE.match(form):
        raise ParseError(f"not a 13F form: {form!r}")

    cik = _deep_text(root, "cik")
    if cik is None or not cik.isdigit():
        raise ParseError(f"missing or invalid filer CIK: {cik!r}")
    cik = cik.zfill(10)

    # The filing manager name is the current name. The filer company name is the
    # legacy name on the account, which a rename leaves behind. Plan section 6.7.
    name = ""
    for manager in _deep_nodes(root, "filingManager"):
        label = _child_text(manager, "name")
        if label:
            name = label
            break
    if not name:
        name = _deep_text(root, "companyName") or ""
    if not name:
        raise ParseError("missing filer name")

    period = _date(
        _deep_text(root, "periodOfReport") or _deep_text(root, "reportCalendarOrQuarter"),
        "periodOfReport",
    )

    is_amendment = (_deep_text(root, "isAmendment") or "").upper() in {"Y", "YES", "TRUE"}
    amendment_type = _deep_text(root, "amendmentType")
    if amendment_type is not None:
        amendment_type = _WHITESPACE.sub(" ", amendment_type).strip().upper()
        if amendment_type not in {"RESTATEMENT", "NEW HOLDINGS"}:
            raise ParseError(f"unknown amendmentType: {amendment_type!r}")

    report_type = _deep_text(root, "reportType") or ""
    notice = form.startswith("13F-NT")
    combination = "COMBINATION" in report_type.upper()

    # A row in the information table also has an `otherManager` element, and it
    # holds a letter, not a name. Only the cover page lists the managers, and
    # only `otherManager2` (current) or `otherManagersInfo/otherManager` (older)
    # carry a name.
    other_managers = []
    manager_nodes = _deep_nodes(root, "otherManager2")
    if not manager_nodes:
        manager_nodes = root.xpath(
            ".//*[local-name()='otherManagersInfo']/*[local-name()='otherManager']"
        )
    for node in manager_nodes:
        label = _child_text(node, "name")
        if label and label not in other_managers:
            other_managers.append(label)

    return {
        "cik": cik,
        "name": name,
        "form": form,
        "period": period,
        "isAmendment": is_amendment,
        "amendmentType": amendment_type,
        "amendmentNo": _integer(_deep_text(root, "amendmentNo"), "amendmentNo", required=False),
        "reportType": report_type or None,
        "combination": combination,
        "notice": notice,
        "otherManagers": other_managers,
        "signatureDate": _date(
            _deep_text(root, "signatureDate"), "signatureDate", required=False
        ),
    }


def parse_information_table(xml: bytes) -> list[dict]:
    """Read an information table XML into position rows.

    Returns one dict per `infoTable` element, in document order, with these keys:

        cusip            `cusip`, 9 characters
        issuer           `nameOfIssuer`
        title            `titleOfClass`
        value            `value`, integer dollars as filed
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
    root = _root(xml)
    if _localname(root) != INFORMATION_TABLE_ROOT:
        raise ParseError(f"not an information table: root is {_localname(root)!r}")

    rows = []
    placeholders = 0
    for row in _children(root, "infoTable"):
        cusip = _child_text(row, "cusip")
        if cusip is None:
            raise ParseError("information table row has no cusip")

        issuer = _child_text(row, "nameOfIssuer")
        amount = _child(row, "shrsOrPrnAmt")
        if amount is None:
            raise ParseError(f"row {cusip} has no shrsOrPrnAmt")

        shares = _integer(_child_text(amount, "sshPrnamt"), f"row {cusip} sshPrnamt")
        share_type = (_child_text(amount, "sshPrnamtType") or "SH").upper()
        if share_type not in {"SH", "PRN"}:
            raise ParseError(f"row {cusip} has an unknown sshPrnamtType: {share_type!r}")

        value = _integer(_child_text(row, "value"), f"row {cusip} value")
        if value < 0 or shares < 0:
            raise ParseError(f"row {cusip} has a negative value or share count")

        # Some filers emit one empty row (zero CUSIP, no name, zero value and
        # shares) when the fund held nothing. It is not a holding, so skip it.
        # A table made only of these rows is an empty table, not an error.
        if cusip == "000000000" and issuer is None and value == 0 and shares == 0:
            placeholders += 1
            continue

        if issuer is None:
            raise ParseError(f"row {cusip} has no nameOfIssuer")

        put_call = _child_text(row, "putCall")
        if put_call is not None:
            put_call = put_call.strip().title()
            if put_call not in {"Put", "Call"}:
                raise ParseError(f"row {cusip} has an unknown putCall: {put_call!r}")

        rows.append(
            {
                "cusip": cusip,
                "issuer": issuer,
                "title": _child_text(row, "titleOfClass"),
                "value": value,
                "shares": shares,
                "shareType": share_type,
                "putCall": put_call,
                "discretion": _child_text(row, "investmentDiscretion"),
                "otherManager": _child_text(row, "otherManager"),
            }
        )

    if not rows and not placeholders:
        raise ParseError("information table has no rows")

    return rows
