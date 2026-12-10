"""Map CUSIPs to tickers with OpenFIGI. Plan section 6.6.

This is the only network step that is not the SEC. It is resumable: every batch
is written to the map file, and a second run skips what is already there.

The matching rule is narrow on purpose. A CUSIP that matches nothing keeps no
ticker, and the site shows the issuer name and the CUSIP instead. A guessed
ticker is worse than no ticker: it puts a fund's position on the wrong page.

Rate limit without a key: 25 requests a minute, 10 CUSIPs a request. The script
paces itself and backs off on 429.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib import error, request

if __package__ in (None, ""):
    # Allow `python3 scripts/map_cusips.py` as well as `python3 -m scripts.map_cusips`.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.cusip_map import normalize, ticker_of

API = "https://api.openfigi.com/v3/mapping"
USER_AGENT = "TickerFile 13F hello@tickerfile.com"
BATCH = 10
SECONDS_BETWEEN = 2.5

# US listing codes. UN is the composite listing, UA to UY are the exchanges.
US_EXCHANGES = {"UN", "UA", "UB", "UC", "UD", "UF", "UG", "UJ", "UL", "UM",
                "UO", "UP", "UQ", "UR", "US", "UT", "UV", "UW", "UY", "UZ"}

# OpenFIGI security types that are a listed company or a listed fund share.
GOOD_TYPES = {
    "Common Stock", "ADR", "REIT", "ETD", "Equity", "Depositary Receipt",
    "Open-End Fund", "Closed-End Fund", "ETF", "ETP", "Mutual Fund", "Preference",
    "Preferred Stock", "Unit", "Warrant", "Right", "Partnership Shares",
    "Limited Partnership", "Income Deposit Security", "Structured Product",
}


def load_map(path: Path) -> dict:
    if path.exists():
        return normalize(json.loads(path.read_text(encoding="utf-8")))
    return {}


def save_map(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(normalize(data), indent=0, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)


def pick(rows: list[dict]) -> dict | None:
    """Choose one listing from the OpenFIGI answer for one CUSIP."""
    best = None
    for row in rows:
        # OpenFIGI writes a share class as BRK/B; the site uses BRK.B.
        ticker = (row.get("ticker") or "").strip().upper().replace("/", ".")
        if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", ticker):
            continue
        # A currency line (IVVGBP) has the same US code as the primary listing
        # (IVV). The primary listing's description is the plain ticker.
        description = (row.get("securityDescription") or "").strip().upper().replace("/", ".")
        if row.get("marketSector") not in {"Equity", None}:
            continue
        if row.get("exchCode") not in US_EXCHANGES:
            continue
        if row.get("securityType") and row["securityType"] not in GOOD_TYPES:
            continue
        score = 0
        if row.get("exchCode") in US_EXCHANGES:
            score += 4
            if description == ticker:
                score += 4
        if row.get("securityType") == "Common Stock":
            score += 2
        if row.get("figi") and row.get("figi") == row.get("compositeFIGI"):
            # The composite US listing, not a currency or foreign line of it.
            score += 3
        if row.get("compositeFIGI") and row.get("shareClassFIGI"):
            score += 1
        if best is None or score > best[0]:
            best = (score, row)
    if best is None or best[0] < 4:
        return None
    row = best[1]
    ticker = (row.get("ticker") or "").strip().upper().replace("/", ".")
    return {
        "ticker": ticker,
        "name": (row.get("name") or "").strip(),
        "shareClassFigi": row.get("shareClassFIGI"),
        "compositeFigi": row.get("compositeFIGI"),
        "exchange": row.get("exchCode"),
        "type": row.get("securityType"),
    }


def sane_ticker(cusip: str, entry) -> bool:
    """Is a stored ticker good enough to keep when OpenFIGI has no answer?"""
    ticker = ticker_of(entry) or ""
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", ticker) or ticker == cusip.upper():
        return False
    exchange = entry.get("exchange")
    return not exchange or exchange in US_EXCHANGES


def call(cusips: list[str]) -> list[dict]:
    body = json.dumps([{"idType": "ID_CUSIP", "idValue": c} for c in cusips]).encode()
    req = request.Request(API, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": USER_AGENT})
    for attempt in range(6):
        try:
            with request.urlopen(req, timeout=60) as response:
                return json.loads(response.read())
        except error.HTTPError as exc:
            if exc.code in {429, 500, 502, 503, 504}:
                time.sleep(10 * (attempt + 1))
                continue
            raise
        except error.URLError:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("OpenFIGI did not answer")


def wanted(db_path: str, period: str) -> list[tuple[str, int]]:
    """CUSIPs of share positions in a period, largest reported value first."""
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """
        SELECT cusip, sum(value) AS value
        FROM positions
        WHERE period = ? AND put_call = '' AND share_type != 'PRN' AND cusip != ''
        GROUP BY cusip ORDER BY value DESC
        """,
        (period,),
    ).fetchall()
    conn.close()
    return [(cusip.upper(), value) for cusip, value in rows]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Map CUSIPs to tickers with OpenFIGI.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--period", required=True)
    parser.add_argument("--map", default="cusip-map.json")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many CUSIPs")
    parser.add_argument("--minutes", type=float, default=0, help="stop after this many minutes")
    parser.add_argument("--retry-null", action="store_true",
                        help="retry CUSIPs that are in the map with no ticker")
    parser.add_argument("--refresh", action="store_true",
                        help="re-map every wanted CUSIP, including ones with a ticker")
    parser.add_argument("--done", default="",
                        help="file of CUSIPs already refreshed; a long refresh resumes from it")
    args = parser.parse_args(argv)

    path = Path(args.map)
    mapping = load_map(path)
    wanted_rows = wanted(args.db, args.period)
    done_path = Path(args.done) if args.done else None
    already: set[str] = set()
    if done_path and done_path.exists():
        already = {str(c).upper() for c in json.loads(done_path.read_text(encoding="utf-8"))}
    if args.refresh:
        pending = [(c, v) for c, v in wanted_rows if c not in already]
    else:
        pending = [(c, v) for c, v in wanted_rows
                   if c not in mapping or (args.retry_null and not ticker_of(mapping[c]))]
    if args.limit:
        pending = pending[: args.limit]
    print(f"{len(mapping):,} mapped, {len(pending):,} to do", flush=True)
    if not pending:
        return 0

    started = time.time()
    done = 0
    kept = 0
    kept_cusips: list[str] = []
    for start in range(0, len(pending), BATCH):
        if args.minutes and (time.time() - started) / 60 >= args.minutes:
            print("time budget reached", flush=True)
            break
        chunk = pending[start:start + BATCH]
        answer = call([c for c, _ in chunk])
        for (cusip, _value), item in zip(chunk, answer):
            entry = pick(item.get("data") or [])
            # A refresh must not lose a ticker to an empty answer: keep the old
            # entry and count it, so a wrong ticker is reported, not hidden.
            if entry is None and sane_ticker(cusip, mapping.get(cusip.upper())):
                entry = mapping[cusip.upper()]
                kept += 1
                if len(kept_cusips) < 100:
                    kept_cusips.append(cusip)
            mapping[cusip.upper()] = entry
            already.add(cusip.upper())
        done += len(chunk)
        if done % 100 == 0 or len(chunk) < BATCH:
            save_map(path, mapping)
            if done_path:
                temp = done_path.with_suffix(".tmp")
                temp.write_text(json.dumps(sorted(already)) + "\n", encoding="utf-8")
                temp.replace(done_path)
            elapsed = (time.time() - started) / 60
            rate = done / elapsed if elapsed else 0
            print(f"  {done:,}/{len(pending):,}  {rate:.0f} a minute  "
                  f"{sum(1 for c, _ in pending[:done] if mapping.get(c)):,} mapped",
                  flush=True)
        time.sleep(SECONDS_BETWEEN)

    save_map(path, mapping)
    if done_path:
        done_path.write_text(json.dumps(sorted(already)) + "\n", encoding="utf-8")
    mapped = sum(1 for c, _ in pending if mapping.get(c))
    print(f"done: {mapped:,} of {len(pending):,} mapped, {len(mapping):,} in the file", flush=True)
    if kept:
        print(f"kept {kept:,} old tickers: the refresh had no answer for them", flush=True)
        print("  " + " ".join(kept_cusips), flush=True)
    if done_path:
        print(f"{len(already):,} CUSIPs recorded in {done_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
