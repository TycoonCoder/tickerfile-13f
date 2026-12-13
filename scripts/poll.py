"""Poll EDGAR for new 13F filings and fold them into the database. Plan 6.3.

The bulk data set is the backfill: it arrives four times a year, after the
quarter's filing window closes. Between postings this job reads EDGAR's
quarterly full index, fetches each new 13F filing, and writes it into the same
SQLite database the backfill uses. The output tree is rebuilt from that
database, so the site reads one source of truth.

The full index is one request per quarter (`/full-index/2026/QTR4/form.idx`).
It lists every filing made in the quarter, so a run that starts after a gap
catches up with two requests, not two hundred daily indexes.

A filing already in the `filings` table is skipped, which makes a repeated run
cheap. Only the newest two periods keep detail rows: a filing for an older
period is counted and skipped, because its quarter is already aggregated.

An amendment changes the effective holding of one fund. The chain is the same
rule as `normalize.effective_filings`, applied per `(cik, period)` as each new
filing arrives, so a restatement replaces the base and a "new holdings"
amendment adds to it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

if __package__ in (None, ""):
    # Allow `python3 scripts/poll.py` as well as `python3 -m scripts.poll`.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import fetch, normalize, parse, state  # noqa: E402
from scripts.bootstrap import value_scale  # noqa: E402

FORMS = {"13F-HR", "13F-HR/A", "13F-NT", "13F-NT/A"}
FULL_INDEX = "https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{quarter}/form.idx"
ACCESSION_RE = re.compile(r"^\d{10}-\d{2}-\d{6}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Two periods of detail: the current one and the one before it. That is what
# the holders pages need: status per holder, exits, and the split test.
DETAIL_PERIODS = 2


def quarter_of(day: date) -> tuple[int, int]:
    return day.year, (day.month - 1) // 3 + 1


def quarters_between(start: date, end: date) -> list[tuple[int, int]]:
    """Every calendar quarter that touches the window, oldest first."""
    first = quarter_of(start)
    last = quarter_of(end)
    out = []
    year, quarter = first
    while (year, quarter) <= last:
        out.append((year, quarter))
        quarter += 1
        if quarter > 4:
            year, quarter = year + 1, 1
    return out


QUARTER_ENDS = {(3, 31), (6, 30), (9, 30), (12, 31)}


def quarter_end(day: date) -> date:
    """The last 13F period end on or before a day."""
    ends = [date(day.year, month, last) for month, last in QUARTER_ENDS]
    earlier = [end for end in ends if end <= day]
    return earlier[-1] if earlier else date(day.year - 1, 12, 31)


def is_quarter_end(value: str) -> bool:
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return (day.month, day.day) in QUARTER_ENDS


def index_rows(body: bytes, since: str) -> list[dict]:
    """13F rows from a full-index `form.idx`, filed on or after `since`.

    The file is fixed width, not delimited:

        0-17   form type, padded
        17-79  company name
        79-91  CIK
        91-103 date filed
        103-   path, e.g. edgar/data/107136/0001214659-26-014210.txt

    Rows are sorted oldest first so a base filing is written before the
    amendments that depend on it.
    """
    rows = []
    for line in body.decode("latin-1", "replace").splitlines():
        form = line[0:17].strip()
        if form not in FORMS:
            continue
        cik = line[79:91].strip()
        filed = line[91:103].strip()
        path = line[103:].strip()
        if not cik.isdigit() or not DATE_RE.match(filed) or filed < since or not path:
            continue
        accession = Path(path).stem
        if not ACCESSION_RE.match(accession):
            continue
        rows.append(
            {
                "form": form,
                "cik": cik.zfill(10),
                "name": line[17:79].strip(),
                "filed": filed,
                "accession": accession,
            }
        )
    rows.sort(key=lambda row: (row["filed"], row["accession"]))
    return rows


def get_index(year: int, quarter: int, getter=fetch.get) -> tuple[bytes, int]:
    """The body and status of one quarter's full index."""
    url = FULL_INDEX.format(year=year, quarter=quarter)
    return getter(url, allow_404=True)


def latest_periods(conn, count: int = DETAIL_PERIODS) -> list[str]:
    return [row[0] for row in conn.execute(
        "SELECT DISTINCT period FROM stock_period ORDER BY period DESC LIMIT ?", (count,))]


def known_accessions(conn) -> set[str]:
    return {row[0] for row in conn.execute("SELECT accession FROM filings")}


def db_start(conn) -> str:
    """The day after the newest period in the database."""
    newest = conn.execute("SELECT max(period) FROM stock_period").fetchone()[0]
    if not newest:
        raise SystemExit("the database has no periods: run the ZIP backfill first")
    return (date.fromisoformat(newest) + timedelta(days=1)).isoformat()


def resolve_since(conn, explicit: str | None, state_path: str | Path) -> str:
    """Where to start.

    An explicit date wins. Otherwise the earlier of two safe floors:

      * the day after the newest period in the database, so a cold cache never
        skips the filings that followed the quarter it holds;
      * three days before the saved check, so a failed run is retried.

    Taking the earlier one costs only index rows: an accession already in the
    database is skipped before any download. That is the price of never
    skipping a filing after an interrupted catch-up.
    """
    if explicit:
        return explicit
    start = db_start(conn)
    saved = state.read_last_check(state_path).get("lastCheck")
    if not saved:
        return start
    try:
        candidate = state.overlaps(saved)
    except ValueError:
        return start
    return min(start, candidate)


def refresh_effective(conn, cik: str, period: str) -> set[str]:
    """Re-apply the amendment chain for one fund and one period.

    Returns the accessions that make the effective holding. Position rows for
    the fund's other filings are deleted: a restatement replaces the base, and
    a new-holdings amendment that a later restatement replaces is dropped.
    """
    rows = conn.execute(
        "SELECT accession, filed, amendment_type FROM filings WHERE cik = ? AND period = ?",
        (cik, period)).fetchall()
    effective = normalize.effective_filings(
        [{"accession": accession, "filed": filed, "amendment_type": kind}
         for accession, filed, kind in rows])
    conn.executemany(
        "UPDATE filings SET effective = ? WHERE accession = ?",
        [(1 if accession in effective else 0, accession) for accession, *_ in rows])
    if effective:
        marks = ",".join("?" for _ in effective)
        conn.execute(
            f"DELETE FROM positions WHERE period = ? AND cik = ? AND accession NOT IN ({marks})",
            (period, cik, *effective))
    else:
        conn.execute("DELETE FROM positions WHERE period = ? AND cik = ?", (period, cik))
    return effective


def write_positions(conn, period: str, accession: str, cik: str, rows: list[dict], scale: int) -> int:
    conn.execute("DELETE FROM positions WHERE accession = ?", (accession,))
    batch = [
        (period, accession, cik, (row["cusip"] or "").strip().upper(),
         (row["issuer"] or "").strip(), (row["title"] or "").strip(),
         int(row["value"]) * scale, int(row["shares"]), row["shareType"],
         row["putCall"] or "", row["discretion"] or "", row["otherManager"] or "")
        for row in rows
    ]
    for start in range(0, len(batch), 20_000):
        conn.executemany("INSERT INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         batch[start:start + 20_000])
    return len(batch)


def run(conn, *, since: str, until: str, limit: int = 0, getter=fetch.get,
        log=print) -> dict:
    """Poll EDGAR and write every new filing into the database.

    `conn` is an open database with the schema and at least one aggregated
    period. The caller builds the output tree after this returns.
    """
    if date.fromisoformat(until) < date.fromisoformat(since):
        raise ValueError("until is before since")

    periods = latest_periods(conn)
    latest = periods[0] if periods else None
    known = known_accessions(conn)
    stats = {"index_rows": 0, "known": 0, "new": 0, "stale": 0, "off_period": 0,
             "failed": [], "periods": [], "latest": latest}
    written_periods: set[str] = set()

    for year, quarter in quarters_between(date.fromisoformat(since), date.fromisoformat(until)):
        body, status = get_index(year, quarter, getter)
        rows = index_rows(body, since) if status == 200 and body else []
        # A quarter with no filings yet is normal on its first day. A large
        # index that yields no 13F rows is a format change, and a silent zero
        # would look like "no new filings" every day. Fail instead.
        if status == 200 and body and not rows and len(body) > 1_000_000:
            raise SystemExit(f"{year} QTR{quarter}: the index has no 13F rows; format changed?")
        stats["index_rows"] += len(rows)
        log(f"index {year} QTR{quarter}: {len(rows):,} filings since {since}")
        if limit and stats["new"] >= limit:
            break
        for row in rows:
            if row["accession"] in known:
                stats["known"] += 1
                continue
            if limit and stats["new"] >= limit:
                log(f"limit reached: {limit} new filings")
                break
            try:
                fetched = fetch.fetch_filing(row["cik"], row["accession"])
                cover = parse.parse_cover_page(fetched["cover"])
                period = cover["period"]
                if not is_quarter_end(period):
                    stats["off_period"] += 1
                    log(f"skip {row['accession']}: period {period} is not a quarter end")
                    known.add(row["accession"])
                    continue
                keep = sorted(set(periods) | {period}, reverse=True)[:DETAIL_PERIODS]
                if period not in keep:
                    stats["stale"] += 1
                    known.add(row["accession"])
                    continue
                if cover["notice"]:
                    positions: list[dict] = []
                elif not fetched["tables"]:
                    raise parse.ParseError("13F-HR has no information table")
                else:
                    positions = []
                    for table in fetched["tables"]:
                        positions.extend(parse.parse_information_table(table))
            except (fetch.FetchFailed, fetch.NotPublished, parse.ParseError) as exc:
                stats["failed"].append({"accession": row["accession"], "cik": row["cik"],
                                        "error": str(exc)[:200]})
                log(f"failed {row['accession']}: {exc}")
                continue

            conn.execute(
                "INSERT OR REPLACE INTO filings (accession, cik, name, form, period, filed,"
                " is_amendment, amendment_type, report_type, other_managers, effective)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,0)",
                (row["accession"], cover["cik"], cover["name"], cover["form"], period,
                 row["filed"], int(bool(cover["isAmendment"])), cover["amendmentType"],
                 cover["reportType"] or "", "; ".join(cover["otherManagers"])))
            effective = refresh_effective(conn, cover["cik"], period)
            if row["accession"] in effective and positions:
                write_positions(conn, period, row["accession"], cover["cik"], positions,
                                value_scale(period))
            conn.commit()

            known.add(row["accession"])
            stats["new"] += 1
            written_periods.add(period)
            if period not in periods:
                periods = sorted(set(periods) | {period}, reverse=True)[:DETAIL_PERIODS]
            if stats["new"] % 25 == 0:
                log(f"  {stats['new']:,} new filings")

    for period in sorted(written_periods):
        aggregate = normalize.aggregate_period(conn, period)
        log(f"aggregated {period}: {aggregate['stocks']:,} stocks, {aggregate['funds']:,} funds")

    periods = latest_periods(conn)
    if len(periods) >= 2:
        splits = normalize.detect_splits(conn, periods[0], periods[1])
        log(f"split test {periods[0]}: {splits} found")
    normalize.drop_detail_before(conn, tuple(periods))
    stats["periods"] = periods
    stats["latest"] = periods[0] if periods else latest
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Poll EDGAR for new 13F filings.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--since", help="YYYY-MM-DD; default is the saved check or the database")
    parser.add_argument("--until", default=date.today().isoformat())
    parser.add_argument("--state", default=state.DEFAULT_PATH)
    parser.add_argument("--limit", type=int, default=0, help="stop after this many new filings")
    parser.add_argument("--summary", help="write the run result as JSON")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="exit 0 when some filings failed; the caller builds from the rest",
    )
    args = parser.parse_args(argv)

    path = Path(args.db)
    if not path.exists():
        raise SystemExit(f"no database at {path}: run the ZIP backfill first")
    conn = normalize.open_db(path)
    since = resolve_since(conn, args.since, args.state)
    print(json.dumps({"since": since, "until": args.until}, indent=1))
    result = run(conn, since=since, until=args.until, limit=args.limit)
    conn.close()
    print(json.dumps(result, indent=2))
    if args.summary:
        target = Path(args.summary)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    if result["failed"]:
        # A missing filing makes the quarter's totals wrong, so the default is
        # still to stop. The daily job passes --allow-partial: it builds from
        # the filings that parsed, writes the failures to seen/quarantine.json,
        # and keeps the saved check in place so the next run retries them.
        print(f"{len(result['failed'])} filing(s) failed", file=sys.stderr)
        if not args.allow_partial:
            print("the tree was not built", file=sys.stderr)
            return 1
        print("building from the filings that parsed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
