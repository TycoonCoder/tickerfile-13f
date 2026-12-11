"""Download and import the quarterly 13F data sets. Plan sections 6.4 and 12.1.

One ZIP per three-month window, about 100 MB, holding SUBMISSION, COVERPAGE,
INFOTABLE and a few smaller tables. The INFOTABLE table alone is about 400 MB
uncompressed. The reader streams the rows out of the ZIP, so memory stays small
and the whole archive is never extracted.

Values are whole dollars for periods from 2023-01-03 and thousands before. The
12-quarter window starts after that change, so the default path needs no
conversion. `value_scale` keeps the branch for older data.

Column names are the ones the SEC data sets use. They are not the XML element
names: INFOTABLE uses SSHPRNAMT for the share count and SSHPRNAMTTYPE for SH or
PRN, where the XML uses shrsOrPrnAmt/sshPrnamt.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path
from urllib import error, request

TABLES = ("SUBMISSION", "COVERPAGE", "INFOTABLE")

USER_AGENT = f"TickerFile 13F {os.environ.get('SEC_CONTACT', 'hello@tickerfile.com')}"

# The SEC moved the newest windows to a different path prefix. Both are the same
# files, so a download tries each in turn.
DATASET_PREFIXES = (
    "https://www.sec.gov/files/datastandardsinnovation/data/form-13f-data-sets",
    "https://www.sec.gov/files/structureddata/data/form-13f-data-sets",
)

# Filings from 2023-01-03 onward report whole dollars. Older ones report
# thousands. A three-year window starts after the change.
DOLLAR_FROM = "2023-01-03"


def quarter_from_period(period: str) -> str:
    """Return the data set name for a period, e.g. 2026-06-30 -> 2026q2."""
    year, month, _ = period.split("-")
    return f"{year}q{(int(month) - 1) // 3 + 1}"


MONTHS = {
    "JAN": "01", "FEB": "02", "MAR": "03", "APR": "04", "MAY": "05", "JUN": "06",
    "JUL": "07", "AUG": "08", "SEP": "09", "OCT": "10", "NOV": "11", "DEC": "12",
}

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DAY_MONTH_YEAR = re.compile(r"^(\d{2})-([A-Za-z]{3})-(\d{4})$")
MONTH_DAY_YEAR = re.compile(r"^(\d{2})-(\d{2})-(\d{4})$")


def to_iso(value: str) -> str:
    """Return YYYY-MM-DD from any date format the data set uses.

    The data set writes DD-MON-YYYY, as in 30-JUN-2026. The XML cover page writes
    MM-DD-YYYY. Both arrive here, so both are accepted and neither format leaves
    this function.
    """
    value = (value or "").strip()
    if ISO_DATE.match(value):
        return value
    match = DAY_MONTH_YEAR.match(value)
    if match:
        day, month, year = match.groups()
        return f"{year}-{MONTHS[month.upper()]}-{day}"
    match = MONTH_DAY_YEAR.match(value)
    if match:
        month, day, year = match.groups()
        return f"{year}-{month}-{day}"
    return value


def value_scale(period: str) -> int:
    """1 for dollars, 1000 for the pre-2023 thousands. Applied by the caller."""
    return 1 if period >= DOLLAR_FROM else 1000


def iter_rows(zip_path: str | Path, table: str):
    """Yield one dict per TSV row for a named table, straight from the ZIP.

    The file handle is closed when the loop ends or raises. A caller that stops
    early must close the generator, or use it to the end.
    """
    if table not in TABLES:
        raise ValueError(f"unknown table {table!r}")
    with zipfile.ZipFile(zip_path) as archive:
        # One window (01jun2025-31aug2025) nests the tables in a folder named
        # after the window. Match the file name at any depth.
        wanted = f"{table.lower()}.tsv"
        member = next(
            (name for name in archive.namelist()
             if name.rsplit("/", 1)[-1].lower() == wanted), None)
        if member is None:
            raise KeyError(f"{table}.tsv is not in {zip_path}")
        with archive.open(member) as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            for row in csv.DictReader(stream, delimiter="\t"):
                yield row


class NotPublished(Exception):
    """The SEC has not posted this window yet. The caller may skip it."""


def download_quarter(window: str, dest: str | Path) -> Path:
    """Download one data set ZIP and return its path. Skips a file already there."""
    target = Path(dest)
    if target.exists() and target.stat().st_size > 0:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    last_error = None
    missing = True
    for prefix in DATASET_PREFIXES:
        url = f"{prefix}/{window}_form13f.zip"
        req = request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with request.urlopen(req, timeout=300) as response:
                with partial.open("wb") as handle:
                    while True:
                        chunk = response.read(1 << 20)
                        if not chunk:
                            break
                        handle.write(chunk)
            partial.replace(target)
            return target
        except error.HTTPError as exc:
            last_error = f"{exc.code} for {url}"
            if exc.code not in {403, 404}:
                missing = False
            continue
        except error.URLError as exc:
            missing = False
            last_error = f"{exc.reason} for {url}"
            continue
    partial.unlink(missing_ok=True)
    if missing:
        raise NotPublished(window)
    raise RuntimeError(f"could not download {window}: {last_error}")


def window_for(period: str) -> str:
    """The data set window name for a period, e.g. 2026-06-30 -> 01jun2026-31aug2026.

    A window runs from the first day of the period's month to the last day two
    months later. A 31 December period is covered by 01dec-28feb (or 29feb).
    """
    year, month, _ = (int(part) for part in period.split("-"))
    names = ("jan", "feb", "mar", "apr", "may", "jun",
             "jul", "aug", "sep", "oct", "nov", "dec")
    # Zero-based month of the first day after the window: three months on.
    end_index = month - 1 + 3
    end_year = year + end_index // 12
    end_month = end_index % 12 + 1
    end = date(end_year, end_month, 1) - timedelta(days=1)
    return f"01{names[month - 1]}{year}-{end.day:02d}{names[end.month - 1]}{end.year}"


QUARTER_ENDS = ((12, 31), (9, 30), (6, 30), (3, 31))


def recent_quarter_ends(today: date, count: int) -> list[date]:
    """The most recent quarter ends before today, newest first."""
    out = []
    year = today.year
    while len(out) < count:
        for month, last in QUARTER_ENDS:
            day = date(year, month, last)
            if day < today:
                out.append(day)
        year -= 1
    return out[:count]


def download_recent(count: int, workdir: str | Path, *,
                    today: date | None = None, log=print) -> list[str]:
    """Download the newest published windows, named by period, newest first.

    The newest window can be weeks behind the calendar: the SEC posts a window
    after the quarter's filing deadline, so one or two of the newest periods
    are usually not there yet. Those are skipped, not guessed.
    """
    work = Path(workdir)
    work.mkdir(parents=True, exist_ok=True)
    today = today or date.today()
    kept: list[str] = []
    for period_day in recent_quarter_ends(today, count + 2):
        if len(kept) == count:
            break
        period = period_day.isoformat()
        target = work / f"{period}.zip"
        try:
            download_quarter(window_for(period), target)
        except NotPublished:
            log(f"{period}: window not published yet, skip")
            continue
        kept.append(period)
        log(f"{period}: {target.stat().st_size / 1_000_000:.0f} MB")
    if not kept:
        raise SystemExit("no data set ZIPs downloaded")
    return kept


def _empty_totals() -> dict:
    return {
        "positions": 0,
        "reportedTotal": 0,
        "stockValue": 0,
        "optionValue": 0,
        "nonStockValue": 0,
        "optionCount": 0,
        "bondCount": 0,
    }


def import_period(zip_path: str | Path, period: str) -> dict:
    """Import one period from a data set ZIP.

    Returns:

        period        the period, YYYY-MM-DD
        filings       accessions for the period
        funds         distinct filer CIKs
        positions     information table rows for the period
        reportedTotal every row's value, including amendment rows
        stockValue    share rows only: no put or call, SSHPRNAMTTYPE SH
        optionValue   put and call rows
        nonStockValue PRN rows: bonds and preferred
        byCik         base filings only: {cik: name, filings, positions, ...}
        byAccession   {accession: cik, name, form, amendment, positions, ...}

    The top-level totals count every filing, so an amendment's rows are in them.
    `byCik` counts base filings only, because an amendment is a second filing by
    the same fund. Applying the amendment chain is `scripts/normalize.py`, which
    is Phase 1; this importer is a faithful copy of the file.

    A row with a put or call marker is an option, whatever its share type.
    A row with SSHPRNAMTTYPE PRN is a bond or preferred, and it is not stock.
    """
    scale = value_scale(period)

    submissions: dict[str, dict] = {}
    for row in iter_rows(zip_path, "SUBMISSION"):
        if to_iso(row.get("PERIODOFREPORT", "")) != period:
            continue
        accession = row["ACCESSION_NUMBER"]
        submissions[accession] = {
            "cik": (row.get("CIK") or "").strip().zfill(10),
            "form": (row.get("SUBMISSIONTYPE") or "").strip(),
            "filed": to_iso(row.get("FILING_DATE", "")),
        }

    covers: dict[str, dict] = {}
    for row in iter_rows(zip_path, "COVERPAGE"):
        accession = row.get("ACCESSION_NUMBER")
        if accession not in submissions:
            continue
        covers[accession] = {
            "name": (row.get("FILINGMANAGER_NAME") or "").strip(),
            "isAmendment": (row.get("ISAMENDMENT") or "").strip().lower() in {"y", "true"},
            "amendmentType": (row.get("AMENDMENTTYPE") or "").strip().upper() or None,
            "reportType": (row.get("REPORTTYPE") or "").strip(),
        }

    by_accession: dict[str, dict] = {}
    for accession, submission in submissions.items():
        cover = covers.get(accession, {})
        by_accession[accession] = {
            "cik": submission["cik"],
            "name": cover.get("name", ""),
            "form": submission["form"],
            "filed": submission["filed"],
            "isAmendment": cover.get("isAmendment", False),
            "amendmentType": cover.get("amendmentType"),
            "reportType": cover.get("reportType", ""),
            **_empty_totals(),
        }

    by_cik: dict[str, dict] = {}
    for accession, entry in by_accession.items():
        if entry["isAmendment"]:
            continue
        fund = by_cik.setdefault(
            entry["cik"],
            {"cik": entry["cik"], "name": entry["name"], "filings": 0, **_empty_totals()},
        )
        fund["filings"] += 1

    totals = {"filings": len(by_accession), "positions": 0, "reportedTotal": 0,
              "stockValue": 0, "optionValue": 0, "nonStockValue": 0}

    for row in iter_rows(zip_path, "INFOTABLE"):
        accession = row.get("ACCESSION_NUMBER")
        entry = by_accession.get(accession)
        if entry is None:
            continue
        value = int(row.get("VALUE") or 0) * scale
        put_call = (row.get("PUTCALL") or "").strip()
        share_type = (row.get("SSHPRNAMTTYPE") or "").strip().upper() or "SH"

        entry["positions"] += 1
        entry["reportedTotal"] += value
        if put_call:
            entry["optionValue"] += value
            entry["optionCount"] += 1
        elif share_type == "PRN":
            entry["bondCount"] += 1
        else:
            entry["stockValue"] += value

        totals["positions"] += 1
        totals["reportedTotal"] += value
        if put_call:
            totals["optionValue"] += value
        elif share_type == "PRN":
            totals["nonStockValue"] += value
        else:
            totals["stockValue"] += value

        if not entry["isAmendment"]:
            fund = by_cik[entry["cik"]]
            fund["positions"] += 1
            fund["reportedTotal"] += value
            if put_call:
                fund["optionValue"] += value
                fund["optionCount"] += 1
            elif share_type == "PRN":
                fund["bondCount"] += 1
            else:
                fund["stockValue"] += value

    for entry in by_accession.values():
        entry["nonStockValue"] = entry["reportedTotal"] - entry["stockValue"] - entry["optionValue"]
    for fund in by_cik.values():
        fund["nonStockValue"] = fund["reportedTotal"] - fund["stockValue"] - fund["optionValue"]

    return {
        "period": period,
        "filings": totals["filings"],
        "funds": len(by_cik),
        "positions": totals["positions"],
        "reportedTotal": totals["reportedTotal"],
        "stockValue": totals["stockValue"],
        "optionValue": totals["optionValue"],
        "nonStockValue": totals["nonStockValue"],
        "byCik": by_cik,
        "byAccession": by_accession,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import one 13F data set window.")
    parser.add_argument("--zip", help="path to the data set ZIP")
    parser.add_argument("--period", help="YYYY-MM-DD")
    parser.add_argument("--recent", type=int, default=0,
                        help="download the newest published windows instead of importing one")
    parser.add_argument("--workdir", default="/tmp/13f",
                        help="where --recent keeps the ZIPs")
    parser.add_argument("--out", help="write the per-filer summary as JSON")
    parser.add_argument("--top", type=int, default=10, help="how many funds to print")
    args = parser.parse_args(argv)

    if args.recent:
        periods = download_recent(args.recent, args.workdir)
        print(json.dumps({"periods": periods}, indent=1))
        return 0
    if not args.zip or not args.period:
        parser.error("--zip and --period are required without --recent")

    result = import_period(args.zip, args.period)

    print(f"period          {result['period']}")
    print(f"filings         {result['filings']:,}")
    print(f"funds           {result['funds']:,}")
    print(f"positions       {result['positions']:,}")
    print(f"reported value  ${result['reportedTotal']:,}")
    print(f"stock value     ${result['stockValue']:,}")
    print(f"option value    ${result['optionValue']:,}")
    print(f"non-stock value ${result['nonStockValue']:,}")

    top = sorted(result["byCik"].values(), key=lambda f: -f["reportedTotal"])[: args.top]
    print("\nlargest funds")
    for fund in top:
        print(f"  {fund['cik']}  {fund['reportedTotal']:>16,}  {fund['positions']:>6}  {fund['name'][:44]}")

    if args.out:
        payload = {key: value for key, value in result.items() if key not in {"byCik", "byAccession"}}
        payload["funds"] = sorted(result["byCik"].values(), key=lambda f: -f["reportedTotal"])
        Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
