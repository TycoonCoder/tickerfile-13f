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
import os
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

# The SEC fair-access gate refuses any User-Agent that contains a github.com
# address. It accepts a project name with a contact address at the project's
# own domain. The address is overridable so a runner can set it without a code
# change, but the default must stay a real, monitored mailbox.
PROJECT = "TickerFile 13F"
CONTACT = os.environ.get("SEC_CONTACT", "hello@tickerfile.com")
USER_AGENT = f"{PROJECT} {CONTACT}"

FIXTURES = ROOT / "fixtures" / "filings"
SUMMARY = ROOT / "fixtures" / "fetch-summary.json"

# Four requests a second. The SEC limit is ten; a fixture run has no reason to
# go near it.
MIN_INTERVAL = 0.25
_last_request = 0.0

# The getcurrent feed is Atom. An entry looks like:
#
#   <title>13F-HR - ALPHA ... LLC (0002167672) (Filer)</title>
#   <category scheme="https://www.sec.gov/" label="form type" term="13F-HR"/>
#   <id>urn:tag:sec.gov,2008:accession-number=0002167672-26-000010</id>
#   <updated>2026-12-08T16:40:13-05:00</updated>
#
# The form type has a hyphen, so the title is split on " - ", not on "-".
ATOM_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.S)
ATOM_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
ATOM_TERM_RE = re.compile(r'term="([^"]+)"')
ATOM_ACCESSION_RE = re.compile(r"accession-number=(\d{10}-\d{2}-\d{6})")
ATOM_UPDATED_RE = re.compile(r"<updated>([^<]+)</updated>")
ATOM_CIK_RE = re.compile(r"\((\d{10})\)")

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
            # EDGAR answers 403, not 404, for a daily index it has not published.
            # The User-Agent is already proven by the first request.
            if exc.code in {403, 404} and allow_404:
                return body, exc.code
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
        entry = parse_atom_entry(chunk)
        if entry is not None:
            filings.append(entry)
    return filings


def parse_atom_entry(chunk: str) -> dict | None:
    """One getcurrent Atom entry, or None when it is not a 13F filing."""
    title = ATOM_TITLE_RE.search(chunk)
    accession = ATOM_ACCESSION_RE.search(chunk)
    updated = ATOM_UPDATED_RE.search(chunk)
    if title is None or accession is None or updated is None:
        return None

    title_text = " ".join(title.group(1).split())
    if " - " not in title_text:
        return None
    title_form, rest = title_text.split(" - ", 1)

    term = ATOM_TERM_RE.search(chunk)
    form = (term.group(1) if term else title_form).strip().replace(" ", "")
    if not form.startswith("13F-"):
        return None

    cik = ATOM_CIK_RE.search(rest)
    if cik is None:
        return None

    # "ALPHA ... LLC (0002167672) (Filer)" -> "ALPHA ... LLC"
    name = ATOM_CIK_RE.split(rest, maxsplit=1)[0].strip(" -")

    return {
        "form": form,
        "cik": cik.group(1),
        "name": name,
        "filed": updated.group(1)[:10],
        "accession": accession.group(1),
    }


def latest_quarter_end(today: date) -> date:
    """The most recent 13F period end on or before today."""
    ends = [date(today.year, month, day) for month, day in ((3, 31), (6, 30), (9, 30), (12, 31))]
    earlier = [day for day in ends if day < today]
    return earlier[-1] if earlier else date(today.year - 1, 12, 31)


def filing_deadline(period_end: date) -> date:
    """The 13F deadline: 45 days after the period, moved off a weekend."""
    day = period_end + timedelta(days=45)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def daily_index(day: date) -> list[dict]:
    """13F rows from one EDGAR daily form index, or an empty list."""
    quarter = (day.month - 1) // 3 + 1
    url = (
        f"https://www.sec.gov/Archives/edgar/daily-index/{day.year}"
        f"/QTR{quarter}/form.{day.strftime('%Y%m%d')}.idx"
    )
    body, status = get(url, allow_404=True)
    if status != 200 or not body:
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
    parser.add_argument("--days", type=int, default=4, help="daily indexes to read")
    args = parser.parse_args(argv)

    def log(message: str) -> None:
        print(message, flush=True)

    log(f"User-Agent: {USER_AGENT}")

    candidates: list[dict] = []
    seen: set[str] = set()

    def add(rows: list[dict], day_size: int = 0) -> None:
        for row in rows:
            if row["accession"] in seen:
                continue
            seen.add(row["accession"])
            row["daySize"] = day_size
            candidates.append(row)

    try:
        add(recent_filings())
        log(f"getcurrent: {len(candidates)} filings")

        # The last few days: amendments have no deadline, so they keep coming.
        day = date.today()
        usable = 0
        checked = 0
        while usable < args.days and checked < 12:
            if day.weekday() >= 5:
                day -= timedelta(days=1)
                continue
            rows = daily_index(day)
            checked += 1
            if rows:
                usable += 1
                log(f"daily index {day}: {len(rows)} filings")
                add(rows, day_size=len(rows))
            day -= timedelta(days=1)

        # The deadline window holds the peak of the season and the big funds.
        period = latest_quarter_end(date.today())
        deadline = filing_deadline(period)
        log(f"period {period}, deadline {deadline}")
        for offset in (2, 1, 0):
            day = deadline - timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            rows = daily_index(day)
            if rows:
                log(f"deadline window {day}: {len(rows)} filings")
                add(rows, day_size=len(rows))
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
    # A big filing day holds the big funds, and the big funds are where bonds,
    # options and split CUSIPs appear. Order by day size before date.
    priority = {"13F-HR/A": 0, "13F-NT/A": 1, "13F-NT": 2, "13F-HR": 3}
    candidates.sort(
        key=lambda row: (
            priority.get(row["form"], 9),
            -row.get("daySize", 0),
            row["filed"],
        )
    )

    log(f"pool: {len(candidates)} filings, fetching up to {args.limit * 4}")

    # Amendments and notices first: they are the cases the tests need, and they
    # are rare in any single day. Then plain 13F-HR filings, which give the
    # realistic tables.
    special = [row for row in candidates if row["form"] in {"13F-NT", "13F-NT/A"}][:6]
    special += [row for row in candidates if row["form"] == "13F-HR/A"][:8]
    normal = sorted(
        (row for row in candidates if row["form"] == "13F-HR"),
        key=lambda row: (-row.get("daySize", 0), row["filed"]),
    )[:80]

    fetched: list[dict] = []
    for candidate in special + normal:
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
        if len(fetched) >= args.limit * 2:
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
