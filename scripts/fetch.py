"""Fetch one filing from EDGAR. Plan section 6.3.

Status: skeleton. Phase 1 fills the bodies.

One filing is three requests: `index.json`, `primary_doc.xml`, and the
information table. The table's file name is filer-chosen, so it is found by its
root tag (see `parse.is_information_table`), never by its name.

The User-Agent names the project and carries a contact address. Requests stay at
or below 5 per second. 429 and 5xx retry with backoff. Plan section 12.5.
"""

from __future__ import annotations


def index_json(cik: str, accession: str) -> dict:
    """Return the filing's `index.json`."""
    raise NotImplementedError("Phase 1")


def primary_doc(cik: str, accession: str) -> bytes:
    """Return the cover page XML."""
    raise NotImplementedError("Phase 1")


def information_table(cik: str, accession: str, index: dict) -> bytes:
    """Return the information table XML, found by root tag."""
    raise NotImplementedError("Phase 1")


def filing_url(cik: str, accession: str) -> str:
    """Return the EDGAR filing index page for this accession."""
    raise NotImplementedError("Phase 1")
