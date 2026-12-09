#!/usr/bin/env python3
"""Download the Phase 0 fixture filings from EDGAR. Plan section 13.2.

This is a one-off tool, not part of the scheduled pipeline. It collects 20 real
filings that cover the Phase 0 cases and writes them to `fixtures/filings/` with
provenance. A person then reads each filing and commits the golden parser output
in `fixtures/expected/`.

It runs on a GitHub Actions runner because the SEC refuses requests from many
cloud ranges, including the development sandbox. The pipeline itself is designed
to run there too (plan section 6.3).

The User-Agent names the project and carries a contact address. Requests stay
well below the SEC limit of 10 per second.

Usage:

    python3 scripts/fetch_fixtures.py --limit 20
    python3 scripts/fetch_fixtures.py --limit 20 --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib import error, request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.parse import (  # noqa: E402
    ParseError,
    is_cover_page,
    is_information_table,
    parse_cover_page,
    parse_information_table,
)

REPO = "TycoonCoder/tickerfile-13f"
CONTACT = "174642966+TycoonCoder@users.noreply.github.com"
USER_AGENT = f"tickerfile-13f/0.1 (https://github.com/{REPO}; {CONTACT})"

FIXTURES = ROOT / "fixtures" / "filings"
SUMMARY = ROOT / "fixtures" / "fetch-summary.json"

# Four requests a second. The SEC limit is ten; a fixture run has no reason to
# go near it.
MIN_INTERVAL = 0.25
_last_request = 0.0

ATOM_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.S)
ATOM_FIELD_RE = {
    "form": re.compile(r"<form-name>([^<]+)</form-name>"),
    "cik": re.compile(r"<cik>(\d+)</cik>"),
    "name": re.compile(r"<company-name>([^<]+)</company-name>"),
    "filed": re.compile(r"<filing-date>([^<]+)</filing-date>"),
    "accession": re.compile(r"<accession-number>([^<]+)</accession-number>"),
}

IDX_ROW_RE = re.compile(
    r"^(13F-(?:HR|NT)(?:/A)?)\s+(.+?)\s+(\d+)\s+(\d{8})\s+(\S+)\s*$"
)


class FetchFailed(Exception):
    """The SEC refused or failed a request."""


def _pace() -> None:
    global _last_request
    wait = MIN_INTERVAL - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def get(url: str, *, tries: int = 4, allow_404: bool = False) -> tuple[bytes, int]:
    """GET a URL with the project User-Agent. Returns (body, status)."""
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
                return response.read(), response.status
        except error.HTTPError as exc:
            body = exc.read() or b""
            if exc.code == 404 and allow_404:
                return body, 404
            if exc.code in {429, 500, 502, 503, 504} and attempt + 1 < tries:
                time.sleep(2 ** attempt * 2)
                continue
            if exc.code == 403:
                raise FetchFailed(
                    "403 from SEC. The runner IP is refused, or the User-Agent "
                    "is not accepted. This is the fair-access gate, not a bug."
                ) from exc
            raise FetchFailed(f"{exc.code} for {url}") from exc
        except error.URLError as exc:
            if attempt + 1 < tries:
                time.sleep(2 ** attempt)
                continue
            raise FetchFailed(f"network error for {url}: {exc.reason}") from exc
    raise FetchFailed(f"gave up on {url}")


def recent_filings() -> list[dict]:
    """The 100 most recent 13F filings from the getcurrent Atom feed."""
    url = (
        "https://www.sec.gov/cgi-bin/browse-edgar"
        "?action=getcurrent&type=13F&count=100&output=atom"
    )
    body, status = get(url)
    if status != 200:
        return []
    text = body.decode("utf-8", "replace")
    filings = []
    for chunk in ATOM_ENTRY_RE.findall(text):
        row = {}
        for key, pattern in ATOM_FIELD_RE.items():
            match = pattern.search(chunk)
            if match:
                row[key] = match.group(1).strip()
        if {"form", "cik", "accession"} <= set(row):
            filings.append(row)
    return filings


def last_business_days(count: int) -> list[date]:
    day = date.today()
    days: list[date] = []
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return days


def daily_index(day: date) -> list[dict]:
    """13F rows from one EDGAR daily form index, or an empty list."""
    quarter = (day.month - 1) // 3 + 1
    url = (
        f"https://www.sec.gov/Archives/edgar/daily-index/{day.year}"
        f"/QTR{quarter}/form.{day.strftime('%Y%m%d')}.idx"
    )
    body, status = get(url, allow_404=True)
    if status != 200:
        return []
    rows = []
    for line in body.decode("latin-1").splitlines():
        match = IDX_ROW_RE.match(line)
        if not match:
            continue
        form, name, cik, filed, path = match.groups()
        # File name: edgar/data/1067983/0001193125-25-283776.txt
        accession = Path(path).stem
        if not re.match(r"^\d{10}-\d{2}-\d{6}$", accession):
            continue
        rows.append(
            {
                "form": form,
                "cik": cik.zfill(10),
                "name": name.strip(),
                "filed": f"{filed[:4]}-{filed[4:6]}-{filed[6:]}",
                "accession": accession,
            }
        )
    return rows


def archive_dir(cik: str, accession: str) -> str:
    return (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
        f"{accession.replace('-', '')}"
    )


def filing_documents(cik: str, accession: str) -> list[dict]:
    """The XML documents in a filing, from index.json."""
    url = f"{archive_dir(cik, accession)}/index.json"
    body, status = get(url)
    if status != 200:
        raise FetchFailed(f"index.json returned {status}")
    index = json.loads(body)
    items = index.get("directory", {}).get("item", [])
    documents = []
    for item in items:
        name = item.get("name", "")
        if not name.lower().endswith((".xml", ".txt")):
            continue
        if name.lower().endswith(".txt"):
            # The full submission text repeats every document. Skip it.
            continue
        documents.append({"name": name, "url": f"{archive_dir(cik, accession)}/{name}"})
    return documents


def fetch_filing(candidate: dict) -> dict | None:
    """Download one filing and describe it. Returns None when it is unusable."""
    cik, accession = candidate["cik"], candidate["accession"]
    documents = filing_documents(cik, accession)

    cover = None
    cover_name = None
    table = None
    table_name = None

    for document in documents:
        body, status = get(document["url"])
        if status != 200:
            continue
        if cover is None and is_cover_page(body):
            cover, cover_name = body, document["name"]
        elif table is None and is_information_table(body):
            table, table_name = body, document["name"]
        if cover is not None and table is not None:
            break

    if cover is None:
        return None

    try:
        parsed = parse_cover_page(cover)
    except ParseError as exc:
        return {"candidate": candidate, "error": str(exc), "cover": cover_name}

    rows = []
    if table is not None:
        try:
            rows = parse_information_table(table)
        except ParseError as exc:
            return {"candidate": candidate, "error": str(exc), "cover": cover_name}

    parsed["accession"] = accession
    parsed["filed"] = candidate.get("filed")
    parsed["coverFile"] = cover_name
    parsed["tableFile"] = table_name
    parsed["positionCount"] = len(rows)
    parsed["hasPutCall"] = any(row["putCall"] for row in rows)
    parsed["hasPrn"] = any(row["shareType"] == "PRN" for row in rows)
    cusips = [row["cusip"] for row in rows]
    parsed["hasDuplicateCusip"] = len(cusips) != len(set(cusips))
    return {
        "candidate": candidate,
        "parsed": parsed,
        "cover": cover,
        "table": table,
        "cases": case_tags(parsed),
    }


def case_tags(parsed: dict) -> list[str]:
    tags = []
    if parsed["notice"]:
        tags.append("notice")
    if parsed["isAmendment"] and parsed["amendmentType"] == "RESTATEMENT":
        tags.append("restatement")
    if parsed["isAmendment"] and parsed["amendmentType"] == "NEW HOLDINGS":
        tags.append("new-holdings")
    if parsed["hasPutCall"]:
        tags.append("option")
    if parsed["hasPrn"]:
        tags.append("bond")
    if parsed["hasDuplicateCusip"]:
        tags.append("split-cusip")
    if not tags:
        tags.append("normal")
    return tags


REQUIRED = [
    ("restatement", "13F-HR/A with an amendmentType of RESTATEMENT"),
    ("new-holdings", "13F-HR/A with an amendmentType of NEW HOLDINGS"),
    ("notice", "13F-NT, which has no information table"),
    ("option", "a share table with a put or call row"),
    ("bond", "a share table with a PRN row"),
    ("split-cusip", "one CUSIP across two or more rows"),
]


def select(pool: list[dict], limit: int, log) -> list[dict]:
    """Fetch candidates until every required case is covered, then fill to limit."""
    chosen: list[dict] = []
    missing = {tag for tag, _ in REQUIRED}
    seen_ciks: set[str] = set()

    def take(filing: dict) -> None:
        chosen.append(filing)
        missing.difference_update(filing["cases"])
        seen_ciks.add(filing["parsed"]["cik"])

    # Pass 1: the special cases, one big filing per case, distinct CIKs.
    for filing in pool:
        if not missing:
            break
        if filing.get("parsed") is None:
            continue
        wanted = missing & set(filing["cases"])
        if not wanted:
            continue
        if filing["parsed"]["cik"] in seen_ciks and len(seen_ciks) < 8:
            continue
        take(filing)

    # Pass 2: plain 13F-HR filings with the most rows, for realistic tables.
    for filing in pool:
        if len(chosen) >= limit:
            break
        if filing.get("parsed") is None or filing in chosen:
            continue
        if len(filing["cases"]) != 1 or filing["cases"][0] != "normal":
            continue
        if filing["parsed"]["cik"] in seen_ciks:
            continue
        if filing["parsed"]["positionCount"] < 20:
            continue
        take(filing)

    # Pass 3: anything readable, to reach the limit.
    for filing in pool:
        if len(chosen) >= limit:
            break
        if filing.get("parsed") is None or filing in chosen:
            continue
        if filing["parsed"]["cik"] in seen_ciks:
            continue
        take(filing)

    for tag, description in REQUIRED:
        if tag in missing:
            log(f"MISSING CASE: {tag} ({description})")
    return chosen[:limit]


def write_fixture(filing: dict) -> str:
    parsed = filing["parsed"]
    accession = parsed["accession"]
    target = FIXTURES / accession
    target.mkdir(parents=True, exist_ok=True)

    (target / "primary_doc.xml").write_bytes(filing["cover"])
    if filing["table"] is not None:
        (target / parsed["tableFile"]).write_bytes(filing["table"])

    provenance = {
        "accession": accession,
        "cik": parsed["cik"],
        "form": parsed["form"],
        "period": parsed["period"],
        "filed": parsed["filed"],
        "retrievedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": f"{archive_dir(parsed['cik'], accession)}/{accession}-index.htm",
        "cases": filing["cases"],
        "notes": (
            f"{parsed['positionCount']} information table rows. "
            f"Cover page file: {parsed['coverFile']}. "
            f"Information table file: {parsed['tableFile']}."
        ),
    }
    (target / "fixture.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    return accession


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--days", type=int, default=3, help="daily indexes to read")
    args = parser.parse_args(argv)

    def log(message: str) -> None:
        print(message, flush=True)

    log(f"User-Agent: {USER_AGENT}")

    candidates: list[dict] = []
    seen: set[str] = set()

    def add(rows: list[dict]) -> None:
        for row in rows:
            if row["accession"] in seen:
                continue
            seen.add(row["accession"])
            candidates.append(row)

    try:
        add(recent_filings())
        log(f"getcurrent: {len(candidates)} filings")
        for day in last_business_days(args.days):
            rows = daily_index(day)
            log(f"daily index {day}: {len(rows)} filings")
            add(rows)
    except FetchFailed as exc:
        log(f"FETCH FAILED: {exc}")
        SUMMARY.write_text(
            json.dumps(
                {"ok": False, "error": str(exc), "userAgent": USER_AGENT},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return 1

    # Amendments and notices are rare in any single day, so the pool is ordered
    # with them first.
    priority = {"13F-HR/A": 0, "13F-NT/A": 1, "13F-NT": 2, "13F-HR": 3}
    candidates.sort(key=lambda row: (priority.get(row["form"], 9), row["filed"]))

    log(f"pool: {len(candidates)} filings, fetching up to {args.limit * 4}")

    fetched: list[dict] = []
    for candidate in candidates[: args.limit * 4]:
        try:
            filing = fetch_filing(candidate)
        except FetchFailed as exc:
            log(f"  skip {candidate['accession']}: {exc}")
            continue
        if filing is None:
            continue
        if "error" in filing:
            log(f"  quarantine {candidate['accession']}: {filing['error']}")
            continue
        fetched.append(filing)
        if len(fetched) >= args.limit * 3:
            break

    chosen = select(fetched, args.limit, log)

    summary = {
        "ok": True,
        "userAgent": USER_AGENT,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "candidates": len(candidates),
        "read": len(fetched),
        "chosen": len(chosen),
        "missingCases": sorted(
            {tag for tag, _ in REQUIRED} - {tag for filing in chosen for tag in filing["cases"]}
        ),
        "filings": [],
    }

    for filing in chosen:
        parsed = filing["parsed"]
        entry = {
            "accession": parsed["accession"],
            "cik": parsed["cik"],
            "name": parsed["name"],
            "form": parsed["form"],
            "period": parsed["period"],
            "filed": parsed["filed"],
            "cases": filing["cases"],
            "positions": parsed["positionCount"],
        }
        summary["filings"].append(entry)
        log(
            f"  {parsed['form']:<9} {parsed['accession']} "
            f"{parsed['positionCount']:>5} rows  {parsed['name'][:44]:<44} "
            f"{','.join(filing['cases'])}"
        )
        if not args.dry_run:
            write_fixture(filing)

    if not args.dry_run:
        SUMMARY.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    log(f"chosen {len(chosen)} of {len(fetched)} read filings")
    return 0 if not summary["missingCases"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
