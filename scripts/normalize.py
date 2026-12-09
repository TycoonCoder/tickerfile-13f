"""Apply the amendment chain, keep two periods of detail, aggregate the rest.

Plan sections 6.7 and 12.2.

The data set stores every filing as it arrived. A fund that restates a quarter
files again, and the second file holds the full quarter. A fund that adds a
position files a "new holdings" amendment that holds only the addition. The
effective position is the base, plus each addition, or the last restatement plus
each addition after it.

The detail table keeps two periods: the current one and the one before it. That
is all the site needs: status per holder, exits, and the split test. Older
quarters are aggregated to one row per (period, cusip) and one row per
(period, cik), which is what the history lists read.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from scripts.bootstrap import iter_rows, to_iso, value_scale

SCHEMA = """
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;

CREATE TABLE IF NOT EXISTS filings (
    accession TEXT PRIMARY KEY,
    cik TEXT NOT NULL,
    name TEXT,
    form TEXT,
    period TEXT NOT NULL,
    filed TEXT NOT NULL,
    is_amendment INTEGER NOT NULL DEFAULT 0,
    amendment_type TEXT,
    report_type TEXT,
    other_managers TEXT,
    effective INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS filings_period ON filings(period, cik);

CREATE TABLE IF NOT EXISTS positions (
    period TEXT NOT NULL,
    accession TEXT NOT NULL,
    cik TEXT NOT NULL,
    cusip TEXT,
    issuer TEXT,
    title TEXT,
    value INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    share_type TEXT,
    put_call TEXT,
    discretion TEXT,
    other_manager TEXT
);

CREATE TABLE IF NOT EXISTS stock_period (
    period TEXT NOT NULL,
    cusip TEXT NOT NULL,
    issuer TEXT,
    holders INTEGER NOT NULL,
    shares INTEGER NOT NULL,
    value INTEGER NOT NULL,
    PRIMARY KEY (period, cusip)
);

CREATE TABLE IF NOT EXISTS fund_period (
    period TEXT NOT NULL,
    cik TEXT NOT NULL,
    name TEXT,
    filed TEXT,
    form TEXT,
    amendment_type TEXT,
    report_type TEXT,
    combination INTEGER NOT NULL DEFAULT 0,
    other_managers TEXT,
    amended INTEGER NOT NULL DEFAULT 0,
    filings INTEGER NOT NULL DEFAULT 0,
    reported_total INTEGER NOT NULL DEFAULT 0,
    stock_value INTEGER NOT NULL DEFAULT 0,
    option_value INTEGER NOT NULL DEFAULT 0,
    non_stock_value INTEGER NOT NULL DEFAULT 0,
    position_count INTEGER NOT NULL DEFAULT 0,
    option_count INTEGER NOT NULL DEFAULT 0,
    top10_value INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (period, cik)
);

CREATE TABLE IF NOT EXISTS splits (
    period TEXT NOT NULL,
    cusip TEXT NOT NULL,
    factor REAL NOT NULL,
    PRIMARY KEY (period, cusip)
);
"""


def open_db(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=60)
    conn.executescript(SCHEMA)
    return conn


def connect(path: str | Path) -> sqlite3.Connection:
    """Open an existing database without changing its schema."""
    conn = sqlite3.connect(str(path), timeout=60)
    conn.execute("PRAGMA query_only = ON")
    return conn


def effective_filings(filings: list[dict]) -> set[str]:
    """Return the accessions whose rows make the effective holding for a fund.

    `filings` holds every filing for one fund and one period. A restatement
    replaces all earlier filings, including earlier new-holdings amendments. A
    new-holdings amendment adds to the filing before it. A notice has no rows.
    """
    ordered = sorted(filings, key=lambda f: (f["filed"], f["accession"]))
    restatements = [f for f in ordered if f["amendment_type"] == "RESTATEMENT"]
    if restatements:
        start = restatements[-1]
        chain = [start]
        chain += [f for f in ordered if f["amendment_type"] == "NEW HOLDINGS"
                  and (f["filed"], f["accession"]) > (start["filed"], start["accession"])]
        return {f["accession"] for f in chain}

    bases = [f for f in ordered if not f["amendment_type"]]
    additions = [f for f in ordered if f["amendment_type"] == "NEW HOLDINGS"]
    chain = []
    if bases:
        start = bases[-1]
        chain.append(start)
        additions = [f for f in additions
                     if (f["filed"], f["accession"]) > (start["filed"], start["accession"])]
    chain += additions
    return {f["accession"] for f in chain}


def ingest_period(conn: sqlite3.Connection, zip_path: str | Path, period: str) -> dict:
    """Load one period: filings, effective flags, and detail rows."""
    scale = value_scale(period)
    conn.execute("DELETE FROM positions WHERE period = ?", (period,))
    conn.execute("DELETE FROM filings WHERE period = ?", (period,))

    submissions = {}
    for row in iter_rows(zip_path, "SUBMISSION"):
        if to_iso(row.get("PERIODOFREPORT", "")) != period:
            continue
        accession = row["ACCESSION_NUMBER"]
        form = (row.get("SUBMISSIONTYPE") or "").strip()
        if form not in {"13F-HR", "13F-HR/A", "13F-NT", "13F-NT/A"}:
            continue
        submissions[accession] = {
            "accession": accession,
            "cik": (row.get("CIK") or "").strip().zfill(10),
            "form": form,
            "filed": to_iso(row.get("FILING_DATE", "")),
        }

    covers = {}
    for row in iter_rows(zip_path, "COVERPAGE"):
        accession = row.get("ACCESSION_NUMBER")
        if accession in submissions:
            covers[accession] = row

    filings = []
    for accession, submission in submissions.items():
        cover = covers.get(accession, {})
        is_amendment = (cover.get("ISAMENDMENT") or "").strip().lower() in {"y", "true"}
        amendment_type = (cover.get("AMENDMENTTYPE") or "").strip().upper() or None
        if amendment_type not in {"RESTATEMENT", "NEW HOLDINGS"}:
            amendment_type = None
        filings.append({
            **submission,
            "name": (cover.get("FILINGMANAGER_NAME") or "").strip(),
            "is_amendment": int(is_amendment),
            "amendment_type": amendment_type,
            "report_type": (cover.get("REPORTTYPE") or "").strip(),
            "other_managers": (cover.get("OTHERMANAGERS") or cover.get("OTHERMANAGER") or "").strip(),
        })

    by_cik: dict[str, list[dict]] = {}
    for filing in filings:
        by_cik.setdefault(filing["cik"], []).append(filing)

    effective: set[str] = set()
    for group in by_cik.values():
        effective |= effective_filings(group)

    conn.executemany(
        "INSERT OR REPLACE INTO filings (accession, cik, name, form, period, filed,"
        " is_amendment, amendment_type, report_type, other_managers, effective)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [
            (f["accession"], f["cik"], f["name"], f["form"], period, f["filed"],
             f["is_amendment"], f["amendment_type"], f["report_type"],
             f["other_managers"], int(f["accession"] in effective))
            for f in filings
        ],
    )

    cik_of = {f["accession"]: f["cik"] for f in filings}
    batch = []
    rows = 0
    for row in iter_rows(zip_path, "INFOTABLE"):
        accession = row.get("ACCESSION_NUMBER")
        if accession not in effective:
            continue
        rows += 1
        batch.append((
            period, accession, cik_of[accession],
            (row.get("CUSIP") or "").strip().upper(),
            (row.get("NAMEOFISSUER") or "").strip(),
            (row.get("TITLEOFCLASS") or "").strip(),
            int(row.get("VALUE") or 0) * scale,
            int(row.get("SSHPRNAMT") or 0),
            (row.get("SSHPRNAMTTYPE") or "").strip().upper() or "SH",
            (row.get("PUTCALL") or "").strip(),
            (row.get("INVSTDISCRIND") or "").strip(),
            (row.get("OTHERMANAGER") or "").strip(),
        ))
        if len(batch) >= 50_000:
            conn.executemany(
                "INSERT INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            batch.clear()
    if batch:
        conn.executemany("INSERT INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)

    conn.commit()
    return {"period": period, "filings": len(filings), "effective": len(effective), "rows": rows}


def aggregate_period(conn: sqlite3.Connection, period: str) -> dict:
    """Write one row per cusip and one row per fund for a period."""
    conn.execute(
        "CREATE INDEX IF NOT EXISTS positions_period_cusip ON positions(period, cusip)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS positions_period_cik ON positions(period, cik)")

    conn.execute("DELETE FROM stock_period WHERE period = ?", (period,))
    conn.execute(
        """
        INSERT INTO stock_period (period, cusip, issuer, holders, shares, value)
        SELECT period, cusip, max(issuer), count(DISTINCT cik), sum(shares), sum(value)
        FROM positions
        WHERE period = ? AND put_call = '' AND share_type != 'PRN' AND cusip != ''
        GROUP BY cusip
        """,
        (period,),
    )

    conn.execute("DELETE FROM fund_period WHERE period = ?", (period,))
    conn.execute(
        """
        INSERT INTO fund_period (period, cik, name, filed, form, amendment_type,
            report_type, other_managers, amended, filings, reported_total,
            option_value, non_stock_value, position_count, option_count)
        SELECT p.period, p.cik, max(f.name), max(f.filed), max(f.form),
               max(f.amendment_type), max(f.report_type), max(f.other_managers),
               max(f.is_amendment), count(DISTINCT p.accession),
               sum(p.value),
               sum(CASE WHEN p.put_call != '' THEN p.value ELSE 0 END),
               sum(CASE WHEN p.put_call = '' AND p.share_type = 'PRN' THEN p.value ELSE 0 END),
               count(DISTINCT p.cusip),
               sum(CASE WHEN p.put_call != '' THEN 1 ELSE 0 END)
        FROM positions p JOIN filings f ON f.accession = p.accession
        WHERE p.period = ?
        GROUP BY p.period, p.cik
        """,
        (period,),
    )
    conn.execute(
        """
        UPDATE fund_period SET stock_value = reported_total - option_value - non_stock_value
        WHERE period = ?
        """,
        (period,),
    )
    conn.execute(
        """
        UPDATE fund_period SET combination = CASE WHEN report_type LIKE '%COMBINATION%' THEN 1 ELSE 0 END
        WHERE period = ?
        """,
        (period,),
    )

    # The ten largest share positions by value, per fund.
    top10 = conn.execute(
        """
        SELECT cik, sum(value) FROM (
            SELECT cik, cusip, value,
                   ROW_NUMBER() OVER (PARTITION BY cik ORDER BY value DESC, cusip) AS rn
            FROM (
                SELECT cik, cusip, sum(value) AS value
                FROM positions
                WHERE period = ? AND put_call = '' AND share_type != 'PRN' AND cusip != ''
                GROUP BY cik, cusip
            )
        ) WHERE rn <= 10 GROUP BY cik
        """,
        (period,),
    ).fetchall()
    conn.executemany(
        "UPDATE fund_period SET top10_value = ? WHERE period = ? AND cik = ?",
        [(value, period, cik) for cik, value in top10],
    )

    # A notice has no information table. Keep the fund in the list, with zeros.
    conn.execute(
        """
        INSERT INTO fund_period (period, cik, name, filed, form, amendment_type,
            report_type, other_managers, amended, filings, combination)
        SELECT f.period, f.cik, max(f.name), max(f.filed), max(f.form),
               max(f.amendment_type), max(f.report_type), max(f.other_managers),
               max(f.is_amendment), count(*), 0
        FROM filings f
        WHERE f.period = ? AND f.cik NOT IN (SELECT cik FROM fund_period WHERE period = ?)
        GROUP BY f.period, f.cik
        """,
        (period, period),
    )
    conn.commit()

    stocks = conn.execute(
        "SELECT count(*), sum(holders) FROM stock_period WHERE period = ?", (period,)).fetchone()
    funds = conn.execute(
        "SELECT count(*), sum(reported_total), sum(position_count) FROM fund_period WHERE period = ?",
        (period,)).fetchone()
    return {"period": period, "stocks": stocks[0], "stock_holders": stocks[1],
            "funds": funds[0], "reported_total": funds[1], "positions": funds[2]}


def drop_detail_before(conn: sqlite3.Connection, keep: tuple[str, ...]) -> None:
    """Delete detail rows for periods outside `keep`. Aggregates stay."""
    marks = ",".join("?" for _ in keep)
    conn.execute(f"DELETE FROM positions WHERE period NOT IN ({marks})", keep)
    conn.commit()


SPLIT_FACTORS = (1.5, 2.0, 3.0, 4.0, 5.0, 10.0, 20.0)


def detect_splits(conn: sqlite3.Connection, period: str, prev: str, tolerance: float = 0.05) -> int:
    """Find cusips whose price per share fell by a split factor.

    The test compares the reported value per share for funds that hold the
    cusip in both quarters. A split leaves the value per share near one factor
    below the prior quarter for most holders, so the median ratio finds it.
    Plan section 6.7, rule 5.
    """
    conn.execute("DELETE FROM splits WHERE period = ?", (period,))
    rows = conn.execute(
        """
        WITH pairs AS (
            SELECT n.cusip AS cusip,
                   (CAST(p.value AS REAL) / p.shares) / (CAST(n.value AS REAL) / n.shares) AS ratio
            FROM (
                SELECT cik, cusip, sum(value) AS value, sum(shares) AS shares
                FROM positions
                WHERE period = ? AND put_call = '' AND share_type != 'PRN'
                  AND shares > 0 AND value > 0 AND cusip != ''
                GROUP BY cik, cusip
            ) p
            JOIN (
                SELECT cik, cusip, sum(value) AS value, sum(shares) AS shares
                FROM positions
                WHERE period = ? AND put_call = '' AND share_type != 'PRN'
                  AND shares > 0 AND value > 0 AND cusip != ''
                GROUP BY cik, cusip
            ) n ON n.cusip = p.cusip AND n.cik = p.cik
        ),
        ranked AS (
            SELECT cusip, ratio,
                   ROW_NUMBER() OVER (PARTITION BY cusip ORDER BY ratio) AS rn,
                   COUNT(*) OVER (PARTITION BY cusip) AS n
            FROM pairs
        )
        SELECT cusip, ratio, n FROM ranked WHERE rn = (n + 1) / 2 AND n >= 5
        """,
        (prev, period),
    ).fetchall()

    found = []
    for cusip, ratio, _n in rows:
        for factor in SPLIT_FACTORS:
            if abs(ratio - factor) <= factor * tolerance:
                found.append((period, cusip, factor))
                break
    conn.executemany("INSERT OR REPLACE INTO splits (period, cusip, factor) VALUES (?,?,?)", found)
    conn.commit()
    return len(found)


def load_splits(conn: sqlite3.Connection, period: str) -> dict[str, float]:
    return dict(conn.execute("SELECT cusip, factor FROM splits WHERE period = ?", (period,)))


def status(shares: int, prev_shares: int | None) -> str:
    """Status from the share count only. Plan section 6.7: never from a dollar change."""
    if prev_shares is None:
        return "no_prior"
    if prev_shares == 0:
        return "new"
    if shares > prev_shares:
        return "added"
    if shares < prev_shares:
        return "trimmed"
    return "held"
