"""Fetch one filing from EDGAR. Plan section 6.3.

One filing is three requests: `index.json`, `primary_doc.xml`, and the
information table. The table's file name is filer-chosen, so it is found by its
root tag (see `parse.is_information_table`), never by its name.

The User-Agent names the project and carries a contact address. Requests stay
at or below 5 per second. 429 and 5xx retry with backoff. Plan section 12.5.

The archive path uses the accession with no dashes. EDGAR refuses the dashed
form of the same path with a 403 on some hosts, so a caller never builds a URL.
"""

from __future__ import annotations

import json
import os
import random
import time
from urllib import error, request

from scripts import parse

PROJECT = "TickerFile 13F"
CONTACT = os.environ.get("SEC_CONTACT", "hello@tickerfile.com")
USER_AGENT = f"{PROJECT} {CONTACT}"

ARCHIVE = "https://www.sec.gov/Archives/edgar/data"

# 8 requests a second. The SEC limit is 10, so this stays under it with
# headroom, and the first catch-up (about 35,000 requests) finishes in about
# 75 minutes instead of two hours.
MIN_INTERVAL = 0.125

# A cover page is a few KB. The largest information tables are a few MB, and a
# document past this size is not a 13F table. The cap keeps one bad index entry
# from filling the runner's disk.
MAX_BYTES = 64 * 1024 * 1024

_last_request = 0.0


class FetchFailed(Exception):
    """The SEC refused or failed a request."""


class NotPublished(Exception):
    """EDGAR has not published the document yet."""


def _pace() -> None:
    global _last_request
    wait = MIN_INTERVAL - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def get(url: str, *, tries: int = 6, allow_404: bool = False) -> tuple[bytes, int]:
    """GET a URL with the project User-Agent. Returns (body, status).

    EDGAR answers 502/504 under load. Six tries with a capped, jittered backoff
    ride out a slow minute without failing a filing for the day.
    """
    for attempt in range(tries):
        _pace()
        req = request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml,application/json;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with request.urlopen(req, timeout=90) as response:
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise FetchFailed(f"document too large: {url}")
                return body, response.status
        except error.HTTPError as exc:
            body = exc.read() or b""
            # EDGAR answers 403, not 404, for a page it has not published. The
            # caller decides whether a missing document is expected.
            if exc.code in {403, 404} and allow_404:
                return body, exc.code
            if exc.code in {429, 500, 502, 503, 504} and attempt + 1 < tries:
                time.sleep(min(2 ** attempt * 2, 30) + random.uniform(0, 1))
                continue
            if exc.code in {403, 404}:
                raise NotPublished(f"{exc.code} for {url}") from exc
            raise FetchFailed(f"{exc.code} for {url}") from exc
        except error.URLError as exc:
            if attempt + 1 < tries:
                time.sleep(min(2 ** attempt * 2, 30) + random.uniform(0, 1))
                continue
            raise FetchFailed(f"network error for {url}: {exc.reason}") from exc
    raise FetchFailed(f"gave up on {url}")


def filing_url(cik: str, accession: str) -> str:
    """Return the EDGAR filing index page for this accession."""
    return f"{archive_dir(cik, accession)}/{accession}-index.htm"


def archive_dir(cik: str, accession: str) -> str:
    """The filing's folder. The accession has no dashes in this path."""
    return f"{ARCHIVE}/{int(cik)}/{accession.replace('-', '')}"


def index_json(cik: str, accession: str) -> dict:
    """Return the filing's `index.json`."""
    body, _status = get(f"{archive_dir(cik, accession)}/index.json")
    try:
        return json.loads(body)
    except ValueError as exc:
        raise FetchFailed(f"index.json is not JSON for {accession}") from exc


def document_names(index: dict) -> list[str]:
    """The XML documents in a filing, with `primary_doc.xml` first."""
    items = index.get("directory", {}).get("item", []) if isinstance(index, dict) else []
    names = [str(item.get("name", "")) for item in items if isinstance(item, dict)]
    xml = [name for name in names if name.lower().endswith(".xml") and name]
    xml.sort(key=lambda name: (name.lower() != "primary_doc.xml", name))
    return xml


def primary_doc(cik: str, accession: str) -> bytes:
    """Return the cover page XML."""
    body, _status = get(f"{archive_dir(cik, accession)}/primary_doc.xml")
    return body


def information_table(cik: str, accession: str, index: dict) -> bytes:
    """Return the information table XML, found by root tag."""
    for name in document_names(index):
        if name.lower() == "primary_doc.xml":
            continue
        body, _status = get(f"{archive_dir(cik, accession)}/{name}")
        if parse.is_information_table(body):
            return body
    raise NotPublished(f"no information table in {accession}")


def fetch_filing(cik: str, accession: str) -> dict:
    """Fetch a filing's cover page and every information table.

    Returns `{"cik", "accession", "cover", "tables"}`, where `tables` is a list
    of XML documents. A 13F-HR usually has one; a filer that reports several
    managers can ship more, and the rows of all of them make the holding. A
    13F-NT notice has none.

    Raises `FetchFailed` when no document in the folder is a 13F cover page,
    and `NotPublished` when the filing is not on EDGAR yet.
    """
    index = index_json(cik, accession)
    cover = None
    tables: list[bytes] = []
    names = document_names(index)
    if not names:
        raise FetchFailed(f"no XML documents in {accession}")

    # The index lists file names, not root tags. A few filers name the cover
    # page something other than primary_doc.xml, and a filer with several
    # managers can ship several tables, so every document is opened and
    # identified by its root tag. Twelve is well past any real filing.
    for name in names[:12]:
        body, _status = get(f"{archive_dir(cik, accession)}/{name}")
        if cover is None and parse.is_cover_page(body):
            cover = body
        elif parse.is_information_table(body):
            tables.append(body)

    if cover is None:
        raise FetchFailed(f"no cover page in {accession}")
    return {"cik": cik, "accession": accession, "cover": cover, "tables": tables}
